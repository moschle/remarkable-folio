import asyncio
import json
import logging
import os
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import aiohttp
from aiohttp import web

from app import MERKEN, Fehler
import caldav

log = logging.getLogger("zentrale.kalender")
BERLIN = ZoneInfo("Europe/Berlin")


def kalender_liste(optionen):
    """[(entity_id, Name)] aus Einträgen wie "calendar.privat=Privat"."""
    erg = []
    for eintrag in optionen.get("kalender") or []:
        eid, _, name = str(eintrag).partition("=")
        if eid.strip():
            erg.append((eid.strip(), name.strip() or eid.split(".")[-1].strip()))
    return erg


def bereit(optionen):
    return bool(kalender_liste(optionen))


async def ha(methode, pfad, frist=15, **kw):
    url = os.environ.get("FOLIO_HA_URL", "http://supervisor/core/api") + pfad
    kopf = {"Authorization": f"Bearer {os.environ.get('SUPERVISOR_TOKEN', '')}"}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=frist)) as s:
        async with s.request(methode, url, headers=kopf, **kw) as r:
            r.raise_for_status()
            return await r.json()


def zeitpunkt(text):
    t = datetime.fromisoformat(text)
    return t.astimezone(BERLIN) if t.tzinfo else t.replace(tzinfo=BERLIN)


def termin(e, name):
    start, ende = e["start"], e.get("end") or e["start"]
    ganz = "date" in start
    if ganz:
        von = date.fromisoformat(start["date"])
        bis = max(von, date.fromisoformat(ende["date"]) - timedelta(days=1))
        von, bis = von.isoformat(), bis.isoformat()
    else:
        von, bis = (zeitpunkt(x["dateTime"]).strftime("%Y-%m-%dT%H:%M") for x in (start, ende))
    return {"titel": (e.get("summary") or "").strip() or "(ohne Titel)", "ort": e.get("location") or "",
            "notiz": e.get("description") or "", "kalender": name, "von": von, "bis": bis, "ganz": ganz}


class Vorrat:
    """Termine von einem Jahr zurück bis einem Jahr voraus, monatsweise gemerkt, für Suche und Monatsansicht.

    Auf einmal gefragt, braucht Home Assistant dafür zu lange und bleibt minutenlang belegt.
    """
    MONATE, PAUSE, NAH, FERN, FRISCH = 12, 2, 6 * 3600, 3 * 86400, 1800

    def __init__(self, kalender, datei):
        self.kalender, self.datei = kalender, datei
        self.alt = asyncio.Event()
        try:
            self.monate = json.loads(datei.read_text())
        except (OSError, ValueError):
            self.monate = {}

    def fenster(self):
        """[(Abstand in Monaten, "2026-12")], das Nächstliegende zuerst."""
        h = datetime.now(BERLIN).date()
        n = h.year * 12 + h.month - 1
        return [(a, f"{(n + a) // 12}-{(n + a) % 12 + 1:02}") for a in sorted(range(-self.MONATE, self.MONATE + 1), key=lambda a: (abs(a), -a))]

    def faellig(self):
        jetzt = time.time()
        for a, m in self.fenster():
            for eid, name in self.kalender:
                am = self.monate.get(f"{eid} {m}", {}).get("am", 0)
                if jetzt - am > (self.NAH if -1 <= a <= 2 else self.FERN):
                    yield eid, name, m

    async def hole(self, eid, name, m, frist=90):
        von = date.fromisoformat(m + "-01")
        bis = (von + timedelta(days=32)).replace(day=1)
        params = {x: datetime.combine(t, datetime.min.time(), BERLIN).isoformat() for x, t in (("start", von), ("end", bis))}
        self.monate[f"{eid} {m}"] = {"am": time.time(), "termine": [termin(e, name) for e in await ha("GET", f"/calendars/{eid}", frist, params=params)]}

    def sichere(self):
        gueltig = {f"{eid} {m}" for _, m in self.fenster() for eid, _ in self.kalender}
        self.monate = {k: v for k, v in self.monate.items() if k in gueltig}
        neu = self.datei.with_suffix(".neu")
        neu.write_text(json.dumps(self.monate, ensure_ascii=False))
        neu.replace(self.datei)

    async def runde(self):
        for n, (eid, name, m) in enumerate(list(self.faellig())):
            if n % 10 == 9:
                self.sichere()
            try:
                await self.hole(eid, name, m)
            except (aiohttp.ClientError, TimeoutError, OSError, ValueError, KeyError) as e:
                log.warning("Kalendervorrat %s %s: %s", name, m, type(e).__name__)
                await asyncio.sleep(self.PAUSE * 10)
            await asyncio.sleep(self.PAUSE)
        self.sichere()

    async def dauerlauf(self):
        while True:
            self.alt.clear()
            try:
                await self.runde()
            except Exception:
                log.exception("Kalendervorrat")
            try:
                await asyncio.wait_for(self.alt.wait(), 1800)
            except TimeoutError:
                pass

    def veraltet(self, eid, von, bis):
        """Neuer Termin: die Monate gleich noch einmal holen."""
        for k, v in self.monate.items():
            if k.startswith(eid + " ") and von[:7] <= k[-7:] <= bis[:7]:
                v["am"] = 0
        self.alt.set()

    def suche(self, worte):
        """Was kommt zuerst, dann Vergangenes, jeweils das Nächstliegende oben."""
        heute, funde = datetime.now(BERLIN).date().isoformat(), {}
        for eid, _ in self.kalender:
            for _, m in self.fenster():
                for t in self.monate.get(f"{eid} {m}", {}).get("termine", ()):
                    if all(w in f"{t['titel']} {t['ort']} {t['notiz']}".casefold() for w in worte):
                        funde.setdefault((t["von"], t["bis"], t["titel"].casefold()), t)
        liste = sorted(funde.values(), key=lambda t: (t["von"][:10], not t["ganz"], t["von"], t["titel"].casefold()))
        kommt = [t for t in liste if t["bis"][:10] >= heute]
        return (kommt + [t for t in reversed(liste) if t["bis"][:10] < heute])[:200]

    async def zeitraum(self, von, bis):
        """Termine längerer Zeiträume aus dem Gemerkten; nur fehlende Monate fragen Home Assistant. -> (Termine, gestörte Kalender)"""
        monate, t = [], von.replace(day=1)
        while t <= bis:
            monate.append(t.isoformat()[:7])
            t = (t + timedelta(days=32)).replace(day=1)
        async def fuelle(eid, name):
            for m in monate:
                if f"{eid} {m}" not in self.monate:
                    try:
                        await self.hole(eid, name, m, 12)
                    except (aiohttp.ClientError, TimeoutError, OSError, ValueError, KeyError) as e:
                        log.warning("Kalender %s %s nicht lesbar: %s", name, m, type(e).__name__)
                        return name

        fehler = [n for n in await asyncio.gather(*(fuelle(*k) for k in self.kalender)) if n]
        da = [self.monate[k] for eid, _ in self.kalender for m in monate if (k := f"{eid} {m}") in self.monate]
        if any(v["am"] and time.time() - v["am"] > self.FRISCH for v in da):     # im Hintergrund erneuern, für das nächste Mal
            for v in da:
                v["am"] = 0
            self.alt.set()
        a, b = von.isoformat(), bis.isoformat()
        return [t for v in da for t in v["termine"] if t["von"][:10] <= b and t["bis"][:10] >= a], fehler

    def fehlt(self):
        """Noch nie gelesene Kalendermonate"""
        return sum(f"{eid} {m}" not in self.monate for eid, _ in self.kalender for _, m in self.fenster())


def tag(text, sonst):
    try:
        return date.fromisoformat(text[:10]) if text else sonst
    except ValueError:
        raise Fehler(400, "Datum ungültig.") from None


def einrichten(app, optionen, daten):
    kalender = kalender_liste(optionen)
    vorrat = Vorrat(kalender, daten / "kalender-vorrat.json")
    lauf = None

    async def start(_):
        nonlocal lauf
        if kalender and optionen.get("kalender_vorrat", True):
            lauf = asyncio.create_task(vorrat.dauerlauf())

    async def ende(_):
        if lauf:
            lauf.cancel()
            await asyncio.gather(lauf, return_exceptions=True)

    async def lesen(request):
        worte = request.query.get("suche", "").casefold().split()
        if worte:
            return web.json_response({"termine": vorrat.suche(worte), "fehlt": vorrat.fehlt()})
        von = tag(request.query.get("von"), datetime.now(BERLIN).date())
        bis = tag(request.query.get("bis"), von + timedelta(days=14))
        if not 0 <= (bis - von).days <= 366:
            raise Fehler(400, "Zeitraum ungültig.")
        params = {"start": datetime.combine(von, datetime.min.time(), BERLIN).isoformat(),
                  "end": datetime.combine(bis + timedelta(days=1), datetime.min.time(), BERLIN).isoformat()}

        async def einer(eid, name):
            return [termin(e, name) for e in await ha("GET", f"/calendars/{eid}", params=params)]

        termine, fehler = {}, []
        if (bis - von).days > 14:      # so viel auf einmal überlastet Home Assistant
            erg, gestoert = await vorrat.zeitraum(von, bis)
            ergebnisse = [[t for t in erg if t["kalender"] == n] if n not in gestoert else TimeoutError() for _, n in kalender]
        else:
            ergebnisse = await asyncio.gather(*(einer(*k) for k in kalender), return_exceptions=True)
        for (_, name), erg in zip(kalender, ergebnisse):
            if isinstance(erg, BaseException):
                log.warning("Kalender %s nicht lesbar: %s", name, type(erg).__name__)
                fehler.append(name)
                continue
            for t in erg:
                schon = termine.setdefault((t["von"], t["bis"], t["titel"].casefold()), t)
                for feld in ("ort", "notiz"):
                    schon[feld] = schon[feld] or t[feld]
        if kalender and len(fehler) == len(kalender):
            # kein leerer Stand, damit der Bote seinen Vorrat behält
            raise Fehler(502, "Kalender sind gerade nicht erreichbar.")
        liste = sorted(termine.values(), key=lambda t: (
            max(t["von"][:10], von.isoformat()), not t["ganz"], t["von"], t["titel"].casefold()))
        return web.json_response({"stand": datetime.now(BERLIN).strftime("%Y-%m-%dT%H:%M"), "termine": liste,
                                  "fehler": fehler, "kalender": [n for _, n in kalender]})

    async def anlegen(request):
        d = await request.json()
        if not isinstance(d, dict):
            raise Fehler(400, "Anfrage ungültig.")
        titel = str(d.get("titel") or "").strip()
        if not titel:
            raise Fehler(400, "Der Titel fehlt.")
        gewaehlt = d.get("kalender")
        eid, name = next((k for k in kalender if gewaehlt in (k[1], k[0])), (None, None))
        if not eid:
            raise Fehler(400, "Unbekannter Kalender.")
        daten_ha = {"entity_id": eid, "summary": titel}
        try:
            if d.get("ganz"):
                von = date.fromisoformat(d["von"][:10])
                bis = date.fromisoformat((d.get("bis") or d["von"])[:10])
                if bis < von:
                    raise Fehler(400, "Das Ende liegt vor dem Beginn.")
                daten_ha |= {"start_date": von.isoformat(), "end_date": (bis + timedelta(days=1)).isoformat()}
            else:
                von, bis = zeitpunkt(d["von"]), zeitpunkt(d["bis"])
                if bis <= von:
                    raise Fehler(400, "Das Ende liegt nicht nach dem Beginn.")
                daten_ha |= {"start_date_time": von.isoformat(), "end_date_time": bis.isoformat()}
        except (KeyError, TypeError, ValueError):
            raise Fehler(400, "Beginn oder Ende ist ungültig.") from None
        try:
            await ha("POST", "/services/calendar/create_event", json=daten_ha)
        except TimeoutError:
            # Home Assistant legt ihn oft trotzdem an: nicht von selbst wiederholen, sonst steht er doppelt da
            log.warning("Termin: keine Antwort")
            r = web.json_response({"fehler": "Unklar, ob angelegt. Bitte im Kalender nachsehen.", "unklar": True}, status=502)
            r[MERKEN] = True
            return r
        except aiohttp.ClientError as e:
            log.warning("Termin nicht angelegt: %s", type(e).__name__)
            raise Fehler(502, "Der Termin konnte nicht angelegt werden.") from None
        vorrat.veraltet(eid, d["von"], d.get("bis") or d["von"])
        return web.json_response({"ok": True})

    def zeiten(d):
        """-> (von, bis, ganz) wie in den Terminen: Tage oder Zeitpunkte"""
        try:
            if d.get("ganz"):
                von, bis = date.fromisoformat(d["von"][:10]), date.fromisoformat((d.get("bis") or d["von"])[:10])
                if bis < von:
                    raise Fehler(400, "Das Ende liegt vor dem Beginn.")
                return von, bis, True
            von, bis = zeitpunkt(d["von"]), zeitpunkt(d["bis"])
            if bis <= von:
                raise Fehler(400, "Das Ende liegt nicht nach dem Beginn.")
            return von, bis, False
        except (KeyError, TypeError, ValueError):
            raise Fehler(400, "Beginn oder Ende ist ungültig.") from None

    async def am_server(request, tun):
        """Ändern und Löschen: den alten Termin beschreibt "alt" oder die Anfrage selbst."""
        d = await request.json()
        alt = d.get("alt") if isinstance(d, dict) and "alt" in d else d
        if not isinstance(alt, dict) or not str(alt.get("titel") or "").strip():
            raise Fehler(400, "Anfrage ungültig.")
        eid, name = next((k for k in kalender if alt.get("kalender") in (k[1], k[0])), (None, None))
        if not eid:
            raise Fehler(400, "Unbekannter Kalender.")
        z = caldav.zugang(optionen)
        if not z:
            raise Fehler(409, "Der Zugang zum Kalenderserver ist nicht eingetragen.", einrichten=True)
        von, bis, ganz = zeiten(alt)
        server = caldav.Kalenderserver(*z)
        for versuch in (name, eid.split(".", 1)[-1]):   # der Kalender heißt am Server wie am Folio oder wie in Home Assistant
            try:
                await tun(server, versuch, str(alt["titel"]), von, ganz, d)
                break
            except Fehler as e:
                if e.status != 422 or "Dieser Kalender" not in str(e) or versuch != name:
                    raise
        try:    # Home Assistant fragt den Server sonst erst nach einer Viertelstunde wieder
            await ha("POST", "/services/homeassistant/update_entity", json={"entity_id": eid}, frist=20)
        except (aiohttp.ClientError, TimeoutError):
            pass
        vorrat.veraltet(eid, alt["von"], alt.get("bis") or alt["von"])
        return eid

    async def loeschen(request):
        async def tun(server, k, titel, von, ganz, _):
            await server.loesche(k, titel, von, ganz)
        await am_server(request, tun)
        return web.json_response({"ok": True})

    async def aendern(request):
        async def tun(server, k, titel, von, ganz, d):
            n = d.get("neu")
            if not isinstance(n, dict) or not str(n.get("titel") or "").strip():
                raise Fehler(400, "Der Titel fehlt.")
            nv, nb, ng = zeiten(n)
            await server.aendere(k, titel, von, ganz, {"titel": str(n["titel"]).strip(), "von": nv, "bis": nb, "ganz": ng,
                                                      "ort": str(n.get("ort") or ""), "notiz": str(n.get("notiz") or "")})
        d = await request.json()
        eid = await am_server(request, tun)
        vorrat.veraltet(eid, d["neu"]["von"], d["neu"].get("bis") or d["neu"]["von"])
        return web.json_response({"ok": True})

    app.on_startup.append(start)
    app.on_cleanup.append(ende)
    app.router.add_get("/kalender", lesen)
    app.router.add_post("/kalender/loeschen", loeschen)
    app.router.add_post("/kalender/aendern", aendern)
    app.router.add_post("/kalender", anlegen)
