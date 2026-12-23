import asyncio
import html
import json
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo

from aiohttp import web
from anki._backend import RustBackend
from anki.collection import Collection
from anki.decks import DeckCollapseScope, DeckId
from anki.errors import NetworkError, NotFoundError, SyncError, SyncErrorKind
from anki.sync_pb2 import SyncCollectionResponse

import karten as bilder
from app import Fehler
from rm import rtl

log = logging.getLogger("zentrale.anki")
BERLIN = ZoneInfo("Europe/Berlin")
ANTWORT = re.compile(r"<hr[^>]*\bid=[\"']?answer\b[^>]*>", re.I)
TIPPEN = re.compile(r"\[\[type:(?:[a-z]+:)*(.+?)\]\]")
TON = re.compile(r"\[(?:anki:play:[^\]]*|sound:[^\]]*)\]")
WEG = re.compile(r"\[(?:/?latex|/?\$\$?)\]|\\[()\[\]]")
TAKT = 3600  # Sekunden zwischen zwei Abgleichen, 0 schaltet ab
RUHE = 300
ARCHIV = {"archiv", "archive"}  # so benannte Stapel samt allem darunter bleiben ausgeblendet
# Wörter aus dem Nachschlagen: Stapel (entsteht bei Bedarf) und Notiztypen in der Reihenfolge der Wahl
ZIEL_FA = "Persisch", ("Einfach (beide Richtungen)", "Einfach (und die umgekehrte Richtung)", "Basic (and reversed card)", "Einfach", "Basic")
ZIEL = "Nachgeschlagen", ("Einfach", "Basic")
ZEICHENZEIT = 9  # Sekunden, die eine Abfrage höchstens mit Zeichnen verbringt; der Rest kommt beim nächsten Holen
MENGE = 3_000_000  # Zeichen an Bildern je Abfrage
GROSS = 40  # so kurze erste Zeilen gelten als Hauptwort


ANKI = web.AppKey("anki_wort", object)
# Auszeichnung läuft als Sonderzeichen durch das Zerlegen in Zeilen
AN = {"b": "\ue001", "i": "\ue002", "u": "\ue003"}
AUS = {"b": "\ue011", "i": "\ue012", "u": "\ue013"}
MARKEN = re.compile("[\ue001-\ue013]")


class Text(HTMLParser):
    BLOCK = {"address", "article", "blockquote", "br", "dd", "div", "dl", "dt", "h1", "h2", "h3", "h4", "h5", "h6",
             "hr", "li", "ol", "p", "pre", "section", "table", "tr", "ul"}
    STUMM = {"style", "script", "svg", "rp", "button"}
    FETT = {"b": "b", "strong": "b", "i": "i", "em": "i", "u": "u"}

    def __init__(self):
        super().__init__()
        self.teile, self.stumm, self.luecken = [], 0, []

    def handle_starttag(self, tag, attrs):
        if tag in self.STUMM:
            self.stumm += 1
        elif tag in self.BLOCK:
            self.teile.append("\n– " if tag == "li" else "\n")
        elif tag in ("td", "th"):
            self.teile.append("  ")
        elif tag == "rt":
            self.teile.append(" (")
        elif tag == "img":
            self.teile.append(f" {dict(attrs).get('alt') or '[Bild]'} ")
        elif tag in self.FETT:
            self.teile.append(AN[self.FETT[tag]])
        elif tag == "span":
            self.luecken.append("cloze" in (dict(attrs).get("class") or "").split())
            if self.luecken[-1]:
                self.teile.append(AN["b"])

    def handle_startendtag(self, tag, attrs):
        if tag not in self.STUMM:
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag in self.STUMM:
            self.stumm = max(self.stumm - 1, 0)
        elif tag in self.BLOCK - {"br", "hr"}:
            self.teile.append("\n")
        elif tag == "rt":
            self.teile.append(")")
        elif tag in self.FETT:
            self.teile.append(AUS[self.FETT[tag]])
        elif tag == "span" and self.luecken and self.luecken.pop():
            self.teile.append(AUS["b"])

    def handle_data(self, data):
        if not self.stumm:
            self.teile.append(re.sub(r"\s+", " ", data))


def zeilen(roh_html: str) -> list[str]:
    p = Text()
    p.feed(WEG.sub("", TON.sub("", roh_html)))
    p.close()
    roh = (re.sub(r"\s+", " ", z).strip() for z in "".join(p.teile).split("\n"))
    aus, davor = [], ""
    for z in roh:
        if MARKEN.sub("", z).strip() not in ("", "–"):
            aus.append(davor + z)
            davor = ""
        else:  # leere Zeile: nur ihre Auszeichnung gilt weiter
            davor += "".join(MARKEN.findall(z))
    return aus or (["♪"] if TON.search(roh_html) else [])  # nur Ton: das Folio kann ihn nicht spielen, aber zeigen


def ohne_marken(t):
    return re.sub(r" +", " ", MARKEN.sub("", t)).strip()


def als_zeilen(texte):
    aus, offen = [], []
    for i, t in enumerate(texte):
        teile, roh = [f"<{x}>" for x in offen], ohne_marken(t)
        ausgezeichnet = bool(offen)
        for stueck in re.split("([\ue001-\ue013])", t):
            if x := next((k for k, v in AN.items() if v == stueck), None):
                offen.append(x)
                teile.append(f"<{x}>")
                ausgezeichnet = True
            elif x := next((k for k, v in AUS.items() if v == stueck), None):
                if x in offen:  # sauber schachteln, auch wenn die Karte es nicht tut
                    n = len(offen) - 1 - offen[::-1].index(x)
                    teile += [f"</{y}>" for y in offen[n:][::-1]] + [f"<{y}>" for y in offen[n + 1:]]
                    del offen[n]
            else:
                teile.append(html.escape(stueck, quote=False))
        teile += [f"</{x}>" for x in offen[::-1]]
        z = {"text": roh, "rtl": rtl(roh), "gross": i == 0 and len(roh) <= GROSS}
        if ausgezeichnet:
            z["reich"] = re.sub(r"<(\w)></\1>", "", "".join(teile)).strip()
        aus.append(z)
    return aus


def gemalt(seite, col, ablage):
    """Eine Kartenseite als Bild samt ihrem Text, None wenn Text genügt oder das Zeichnen scheitert."""
    if not bilder.noetig(seite):
        return None
    try:
        b = bilder.zeichne(seite, Path(col.media.dir()), ablage)
    except Exception as e:
        log.warning("Kartenseite nicht gezeichnet: %s", type(e).__name__)
        return None
    text = " ".join(map(ohne_marken, zeilen(seite)))
    return b and [{"text": text, "rtl": rtl(text), "gross": False, **b}]


def seiten(karte, col=None, ablage=None):
    """-> Vorder- und Rückseite, dazu ob die Rückseite die Frage schon enthält.

    Als Text kommt die Rückseite ohne wiederholte Frage. Ein Bild lässt sich nicht so kürzen (Lücken, verdeckte Bildteile).
    """
    felder = dict(karte.note().items())
    vorn = TIPPEN.sub("", karte.question())
    hinten = TIPPEN.sub(lambda m: felder.get(m[1], ""), karte.answer())
    frage, ganz = zeilen(vorn), zeilen(hinten)
    teile = ANTWORT.split(hinten)
    if len(teile) > 1:
        rest = teile[-1]
        antwort = zeilen(rest)
    else:
        rest = hinten
        antwort = ganz[len(frage):] if ganz[:len(frage)] == frage else ganz
    f = als_zeilen(frage or ["(ohne Text)"])
    a = als_zeilen(antwort or ganz or ["(ohne Text)"])
    statt = False
    if col:
        f = gemalt(vorn, col, ablage) or f
        if bild := gemalt(rest, col, ablage):
            a, statt = bild, len(teile) < 2
    return f, a, statt


def zeitpunkt(wert) -> int:
    """Millisekunden, höchstens jetzt. Ohne Sekundenangabe gilt das Ende der Minute."""
    jetzt = int(time.time() * 1000)
    if not wert:
        return jetzt
    try:
        t = datetime.fromisoformat(str(wert))
    except ValueError:
        raise Fehler(400, "Die Zeitangabe ist ungültig.") from None
    ms = int((t if t.tzinfo else t.replace(tzinfo=BERLIN)).timestamp() * 1000)
    if re.fullmatch(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d", str(wert)):
        ms += 59_999
    return min(ms, jetzt)


def ohne_vokale(wort: str) -> str:
    """Ohne Vokalzeichen, persische Buchstabenformen."""
    return re.sub("[\u064b-\u0652\u0670\u0640]", "", wort).translate(str.maketrans("يكأآ", "یکاا")).strip()


def nur_buchstaben(feld: str) -> str:
    """Zum Vergleich mit dem Stapel: پیش‌تر und پیشتر sind dasselbe Wort."""
    return "".join(z for z in ohne_vokale(re.sub("<[^>]+>", "", feld)) if z.isalpha())


class Anki:
    """Alle Methoden laufen auf dem einen Anki-Thread."""

    def __init__(self, optionen, ordner: Path):
        self.optionen, self.ordner = optionen, ordner
        self.col = self.anmeldung = None
        self.medienlauf = False

    def oeffnen(self):
        if not self.col:
            self.ordner.mkdir(parents=True, exist_ok=True)
            self.col = Collection(str(self.ordner / "collection.anki2"), backend=RustBackend(langs=["de"]))
        return self.col

    def schliessen(self):
        if self.col:
            col, self.col = self.col, None
            col.close()

    def stand(self):
        try:
            return json.loads((self.ordner / "stand.json").read_text())["stand"]
        except (OSError, ValueError, KeyError):
            return None

    def stapel(self):
        col, aus = self.oeffnen(), []

        def sammeln(knoten, ebene):
            for k in knoten.children:
                if not k.total_including_children or k.name.strip().lower() in ARCHIV:
                    continue
                kinder = any(c.total_including_children and c.name.strip().lower() not in ARCHIV for c in k.children)
                aus.append({"id": k.deck_id, "name": col.decks.name(k.deck_id), "kurz": k.name, "ebene": ebene,
                            "kinder": kinder, "zu": kinder and k.collapsed, "neu": k.new_count,
                            "lernen": k.learn_count, "wiederholen": k.review_count})
                sammeln(k, ebene + 1)

        sammeln(col.sched.deck_due_tree(), 0)
        return {"stapel": aus, "stand": self.stand()}

    def klappen(self, stapel: int, zu: bool):
        col = self.oeffnen()
        if not col.decks.get(stapel, default=False):
            raise Fehler(404, "Diesen Stapel gibt es nicht.")
        col.decks.set_collapsed(DeckId(stapel), zu, DeckCollapseScope.REVIEWER)

    def karten(self, stapel: int):
        col = self.oeffnen()
        if not col.decks.get(stapel, default=False):
            raise Fehler(404, "Diesen Stapel gibt es nicht.")
        self.planer()
        if col.decks.get_current_id() != stapel:
            col.decks.set_current(stapel)
        q = col.sched.get_queued_cards(fetch_limit=100)
        karten, ablage, bis, menge = [], self.ordner / "bilder", time.monotonic() + ZEICHENZEIT, 0
        for k in q.cards:
            if karten and (time.monotonic() > bis or menge > MENGE):
                break
            try:
                frage, antwort, statt = seiten(col.get_card(k.card.id), col, ablage)
            except Exception as e:
                log.warning("Karte %s nicht darstellbar: %s", k.card.id, type(e).__name__)
                continue
            stufen = [re.sub("[\u2068\u2069]", "", s).replace("\xa0", " ")
                      for s in col.sched.describe_next_states(k.states)]
            menge += sum(len(z.get("bild", "")) for z in frage + antwort)
            karten.append({"id": k.card.id, "frage": frage, "antwort": antwort, "stufen": stufen} | ({"statt": True} if statt else {}))
        return {"stapel": stapel, "karten": karten, "rest": q.new_count + q.learning_count + q.review_count}

    def planer(self):
        if not self.col.v3_scheduler():
            raise Fehler(409, "Die Sammlung nutzt einen alten Planer. Bitte in Anki am Computer umstellen.")

    def faellig(self, karte) -> bool:
        if karte.queue == 0:
            return True
        if karte.queue == 1:  # Lernschritte dürfen wie in Anki etwas vorgezogen werden
            return karte.due <= time.time() + self.col.get_preferences().scheduling.learn_ahead_secs
        return karte.queue in (2, 3) and karte.due <= self.col.sched.today

    def antworten(self, kennung: int, note: int, zeit: int):
        """True, wenn gewertet; verspätete oder doppelte Antworten zählen nicht."""
        col = self.oeffnen()
        self.planer()
        try:
            karte = col.get_card(kennung)
        except NotFoundError:
            return False
        letzte = col.db.scalar("select max(id) from revlog where cid = ?", kennung) or 0
        if letzte >= zeit or not self.faellig(karte):
            return False

        # Anki wertet nur die vorderste Karte einer aufgebauten Reihe und vergisst sonst alle Rücknahmen.
        # Einstellungen unverändert zu speichern verwirft die Reihe vorher.
        col.set_preferences(col.get_preferences())
        karte.start_timer()
        a = col.sched.build_answer(card=karte, states=col._backend.get_scheduling_states(kennung), rating=note - 1)
        a.answered_at_millis = zeit
        col.sched.answer_card(a)
        return True

    def weglegen(self, kennung: int, aussetzen: bool):
        """Aussetzen, bis man es in Anki aufhebt, oder bis morgen zurückstellen."""
        col = self.oeffnen()
        try:
            col.get_card(kennung)
        except NotFoundError:
            return
        if aussetzen:
            col.sched.suspend_cards([kennung])
        else:
            col.sched.bury_cards([kennung])

    def medien(self) -> bool:
        """Bilder der Karten im Hintergrund holen; True, solange es läuft. Fehler stehen nur im Protokoll."""
        col = self.oeffnen()
        try:
            stand = col.media_sync_status()
            if stand.active:
                return True
            if not self.medienlauf:
                col.sync_media(self.anmelden())
                self.medienlauf = True
                return True
        except Exception as e:
            log.warning("Medienabgleich: %s", type(e).__name__)
        if self.medienlauf:
            self.medienlauf = False
            log.info("Medien abgeglichen")
            bilder.aufraeumen(self.ordner / "bilder")
        return False

    def zurueck(self):
        col = self.oeffnen()
        # Über der Antwort können Stapelwechsel liegen; die gehen mit zurück
        while name := col.undo_status().undo:
            col.undo()
            if name in (col.tr.actions_answer_card(), col.tr.studying_suspend(), col.tr.studying_bury()):
                return
        raise Fehler(409, "Es gibt nichts zurückzunehmen.")

    def wort_dazu(self, wort, bedeutung, satz, werk) -> bool:
        """Eine Karte aus dem Nachschlagen; False, wenn es das Wort schon gibt."""
        col = self.oeffnen()
        name, typen = ZIEL_FA if rtl(wort) else ZIEL
        typ = next((t for t in map(col.models.by_name, typen) if t), None)
        if not typ:
            raise Fehler(409, "In Anki fehlt der Notiztyp „Einfach“ (Basic).")
        such = nur_buchstaben(wort).casefold()
        if any(nur_buchstaben(f.split("\x1f")[0]).casefold() == such for f in col.db.list("select flds from notes")):
            return False
        quelle = f"{satz} ({werk})" if satz and werk else satz
        notiz = col.new_note(typ)
        wort, bedeutung, quelle = (html.escape(t, quote=False) for t in (wort, bedeutung, quelle))
        notiz.fields[0], notiz.fields[1] = wort, bedeutung + (f"<br><br>{quelle}" if quelle and not rtl(wort) else "")
        notiz.tags = ["nachgeschlagen"]
        col.add_note(notiz, col.decks.id(name))
        col.db.execute("update col set mod = mod")  # Zurücknehmen darf die Karte nicht treffen
        return True

    def anmelden(self):
        if not self.anmeldung:
            self.anmeldung = self.col.sync_login(str(self.optionen["anki_benutzer"]).strip(),
                                                 str(self.optionen["anki_passwort"]),
                                                 self.optionen.get("anki_adresse") or None)
            self.anmeldung.io_timeout_secs = 60
        return self.anmeldung

    def abgleichen(self):
        col = self.oeffnen()
        try:
            try:
                erg = col.sync_collection(self.anmelden(), False)
            except SyncError as e:
                if e.kind != SyncErrorKind.AUTH or not self.anmeldung:
                    raise
                self.anmeldung = None  # Sitzung abgelaufen
                erg = col.sync_collection(self.anmelden(), False)
            if erg.HasField("new_endpoint"):
                self.anmeldung.endpoint = erg.new_endpoint
            R = SyncCollectionResponse
            if erg.required in (R.FULL_SYNC, R.FULL_DOWNLOAD, R.FULL_UPLOAD):
                if erg.required == R.FULL_UPLOAD:
                    raise Fehler(409, "AnkiWeb ist leer. Bitte zuerst vom Computer aus hochladen.")
                if not col.is_empty() or col.note_count():
                    raise Fehler(409, "AnkiWeb verlangt einen vollen Abgleich. Hier wird nichts überschrieben.")
                self.herunterladen()
        except SyncError as e:
            if e.kind == SyncErrorKind.AUTH:
                raise Fehler(409, "AnkiWeb nimmt die Anmeldung nicht an.", einrichten=True) from None
            log.error("Abgleich gescheitert: %s", type(e).__name__)
            raise Fehler(502, "Der Abgleich mit AnkiWeb ist gescheitert.") from None
        except NetworkError:
            raise Fehler(502, "AnkiWeb ist nicht erreichbar.") from None
        stand = datetime.now(BERLIN).strftime("%Y-%m-%dT%H:%M")
        neu = self.ordner / "stand.neu"
        neu.write_text(json.dumps({"stand": stand}))
        os.replace(neu, self.ordner / "stand.json")
        return stand

    def herunterladen(self):
        self.col.close_for_full_sync()
        try:
            self.col.full_upload_or_download(auth=self.anmeldung, server_usn=None, upload=False)
        except BaseException:
            self.col = None  # wird beim nächsten Zugriff neu geöffnet
            raise
        self.col.reopen(after_full_sync=True)


def bereit(optionen):
    return all(str(optionen.get(k) or "").strip() for k in ("anki_benutzer", "anki_passwort"))


def ganze_zahl(wert, satz):
    try:
        return int(wert)
    except (TypeError, ValueError):
        raise Fehler(400, satz) from None


def einrichten(app, optionen, daten: Path):
    anki = Anki(optionen, daten / "anki")
    faden = ThreadPoolExecutor(1, thread_name_prefix="anki")
    wecker, lauf = asyncio.Event(), None

    async def tu(f, *a):
        if not bereit(optionen):
            raise Fehler(409, "Anki ist nicht eingerichtet.", einrichten=True)
        return await asyncio.get_running_loop().run_in_executor(faden, f, *a)

    async def stapel(_):
        return web.json_response(await tu(anki.stapel))

    async def klappen(request):
        d = await request.json()
        if not isinstance(d, dict) or not isinstance(d.get("zu"), bool):
            raise Fehler(400, "Anfrage ungültig.")
        await tu(anki.klappen, ganze_zahl(d.get("stapel"), "Der Stapel fehlt."), d["zu"])
        return web.json_response({"ok": True})

    async def karten(request):
        return web.json_response(await tu(anki.karten, ganze_zahl(request.query.get("stapel"), "Der Stapel fehlt.")))

    async def antwort(request):
        d = await request.json()
        if not isinstance(d, dict):
            raise Fehler(400, "Anfrage ungültig.")
        note = ganze_zahl(d.get("note"), "Die Note fehlt.")
        if note not in (1, 2, 3, 4):
            raise Fehler(400, "Die Note muss 1 bis 4 sein.")
        gewertet = await tu(anki.antworten, ganze_zahl(d.get("karte"), "Die Karte fehlt."), note,
                            zeitpunkt(d.get("zeit")))
        wecker.set()
        return web.json_response({"ok": True, "gewertet": gewertet})

    async def weglegen(request):
        d = await request.json()
        if not isinstance(d, dict) or d.get("art") not in ("aussetzen", "zurueckstellen"):
            raise Fehler(400, "Anfrage ungültig.")
        await tu(anki.weglegen, ganze_zahl(d.get("karte"), "Die Karte fehlt."), d["art"] == "aussetzen")
        wecker.set()
        return web.json_response({"ok": True})

    async def zurueck(_):
        await tu(anki.zurueck)
        wecker.set()
        return web.json_response({"ok": True})

    async def abgleich(_):
        return web.json_response({"ok": True, "stand": await tu(anki.abgleichen)})

    async def wort_dazu(*a):
        neu = await tu(anki.wort_dazu, *a)
        if neu:
            wecker.set()
        return neu

    async def dauerlauf():
        """Gleicht stündlich ab und 5 Minuten nach der letzten Antwort (vorher bliebe kein Zurücknehmen)."""
        while True:
            try:
                await tu(anki.abgleichen)
                for _ in range(720):
                    if not await tu(anki.medien):
                        break
                    await asyncio.sleep(5)
            except Fehler as e:
                log.warning("Abgleich: %s", e)
            except Exception as e:
                log.error("Abgleich gescheitert: %s", type(e).__name__)
            try:
                await asyncio.wait_for(wecker.wait(), TAKT)
            except TimeoutError:
                continue
            while wecker.is_set():
                wecker.clear()
                await asyncio.sleep(RUHE)

    async def start(_):
        nonlocal lauf
        if bereit(optionen) and TAKT:
            lauf = asyncio.create_task(dauerlauf())

    async def ende(_):
        if lauf:
            lauf.cancel()
        if anki.col:
            anki.col.abort_sync()
        await asyncio.get_running_loop().run_in_executor(faden, anki.schliessen)
        faden.shutdown()

    app[ANKI] = wort_dazu
    app.on_startup.append(start)
    app.on_cleanup.append(ende)
    app.router.add_get("/anki", stapel)
    app.router.add_get("/anki/karten", karten)
    app.router.add_post("/anki/klappen", klappen)
    app.router.add_post("/anki/antwort", antwort)
    app.router.add_post("/anki/weglegen", weglegen)
    app.router.add_post("/anki/zurueck", zurueck)
    app.router.add_post("/anki/abgleich", abgleich)
