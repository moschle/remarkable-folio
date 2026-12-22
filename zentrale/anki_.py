import asyncio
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

from app import Fehler
from rm import rtl

log = logging.getLogger("zentrale.anki")
BERLIN = ZoneInfo("Europe/Berlin")
ANTWORT = re.compile(r"<hr[^>]*\bid=[\"']?answer\b[^>]*>", re.I)
TIPPEN = re.compile(r"\[\[type:(?:[a-z]+:)*(.+?)\]\]")
WEG = re.compile(r"\[(?:anki:play:[^\]]*|sound:[^\]]*|/?latex|/?\$\$?)\]|\\[()\[\]]")
TAKT = 3600  # Sekunden zwischen zwei Abgleichen, 0 schaltet ab
RUHE = 300
ARCHIV = {"archiv", "archive"}  # so benannte Stapel samt allem darunter bleiben ausgeblendet
GROSS = 40  # so kurze erste Zeilen gelten als Hauptwort


class Text(HTMLParser):
    BLOCK = {"address", "article", "blockquote", "br", "dd", "div", "dl", "dt", "h1", "h2", "h3", "h4", "h5", "h6",
             "hr", "li", "ol", "p", "pre", "section", "table", "tr", "ul"}
    STUMM = {"style", "script", "svg", "rp", "button"}

    def __init__(self):
        super().__init__()
        self.teile, self.stumm = [], 0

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

    def handle_data(self, data):
        if not self.stumm:
            self.teile.append(re.sub(r"\s+", " ", data))


def zeilen(html: str) -> list[str]:
    p = Text()
    p.feed(WEG.sub("", html))
    p.close()
    roh = (re.sub(r"\s+", " ", z).strip() for z in "".join(p.teile).split("\n"))
    return [z for z in roh if z and z != "–"]


def als_zeilen(texte):
    return [{"text": t, "rtl": rtl(t), "gross": i == 0 and len(t) <= GROSS} for i, t in enumerate(texte)]


def seiten(karte):
    """Vorder- und Rückseite, die Rückseite ohne wiederholte Frage."""
    felder = dict(karte.note().items())
    frage = zeilen(TIPPEN.sub("", karte.question()))
    html = TIPPEN.sub(lambda m: felder.get(m[1], ""), karte.answer())
    ganz = zeilen(html)
    if len(teile := ANTWORT.split(html)) > 1:
        antwort = zeilen(teile[-1])
    else:
        antwort = ganz[len(frage):] if ganz[:len(frage)] == frage else ganz
    return als_zeilen(frage or ["(ohne Text)"]), als_zeilen(antwort or ganz or ["(ohne Text)"])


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


class Anki:
    """Alle Methoden laufen auf dem einen Anki-Thread."""

    def __init__(self, optionen, ordner: Path):
        self.optionen, self.ordner = optionen, ordner
        self.col = self.anmeldung = None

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
        karten = []
        for k in q.cards:
            try:
                frage, antwort = seiten(col.get_card(k.card.id))
            except Exception as e:
                log.warning("Karte %s nicht darstellbar: %s", k.card.id, type(e).__name__)
                continue
            stufen = [re.sub("[\u2068\u2069]", "", s).replace("\xa0", " ")
                      for s in col.sched.describe_next_states(k.states)]
            karten.append({"id": k.card.id, "frage": frage, "antwort": antwort, "stufen": stufen})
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

    def zurueck(self):
        col = self.oeffnen()
        # Über der Antwort können Stapelwechsel liegen; die gehen mit zurück
        while name := col.undo_status().undo:
            col.undo()
            if name == col.tr.actions_answer_card():
                return
        raise Fehler(409, "Es gibt nichts zurückzunehmen.")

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

    async def zurueck(_):
        await tu(anki.zurueck)
        wecker.set()
        return web.json_response({"ok": True})

    async def abgleich(_):
        return web.json_response({"ok": True, "stand": await tu(anki.abgleichen)})

    async def dauerlauf():
        """Gleicht stündlich ab und 5 Minuten nach der letzten Antwort (vorher bliebe kein Zurücknehmen)."""
        while True:
            try:
                await tu(anki.abgleichen)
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

    app.on_startup.append(start)
    app.on_cleanup.append(ende)
    app.router.add_get("/anki", stapel)
    app.router.add_get("/anki/karten", karten)
    app.router.add_post("/anki/klappen", klappen)
    app.router.add_post("/anki/antwort", antwort)
    app.router.add_post("/anki/zurueck", zurueck)
    app.router.add_post("/anki/abgleich", abgleich)
