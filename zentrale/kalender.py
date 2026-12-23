import asyncio
import logging
import os
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import aiohttp
from aiohttp import web

from app import MERKEN, Fehler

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


async def ha(methode, pfad, **kw):
    url = os.environ.get("FOLIO_HA_URL", "http://supervisor/core/api") + pfad
    kopf = {"Authorization": f"Bearer {os.environ.get('SUPERVISOR_TOKEN', '')}"}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as s:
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


def tag(text, sonst):
    try:
        return date.fromisoformat(text[:10]) if text else sonst
    except ValueError:
        raise Fehler(400, "Datum ungültig.") from None


def einrichten(app, optionen, daten):
    kalender = kalender_liste(optionen)

    async def lesen(request):
        von = tag(request.query.get("von"), datetime.now(BERLIN).date())
        bis = tag(request.query.get("bis"), von + timedelta(days=14))
        if not 0 <= (bis - von).days <= 800:
            raise Fehler(400, "Zeitraum ungültig.")
        params = {"start": datetime.combine(von, datetime.min.time(), BERLIN).isoformat(),
                  "end": datetime.combine(bis + timedelta(days=1), datetime.min.time(), BERLIN).isoformat()}

        async def einer(eid, name):
            return [termin(e, name) for e in await ha("GET", f"/calendars/{eid}", params=params)]

        ergebnisse = await asyncio.gather(*(einer(*k) for k in kalender), return_exceptions=True)
        termine, fehler = {}, []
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
        return web.json_response({"ok": True})

    app.router.add_get("/kalender", lesen)
    app.router.add_post("/kalender", anlegen)
