"""Termine ändern und löschen, direkt am Kalenderserver (CalDAV). Home Assistant kann bei diesen Kalendern nur anlegen.
Der Termin wird über Kalendername, Titel und Beginn gefunden. Serientermine bleiben unberührt: wer einen davon ändert
oder löscht, träfe leicht die ganze Reihe."""
import base64
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

import aiohttp

from app import Fehler

BERLIN = ZoneInfo("Europe/Berlin")
D, C = "{DAV:}", "{urn:ietf:params:xml:ns:caldav}"
SERIE = ("RRULE", "RDATE", "RECURRENCE-ID", "EXDATE")


def zugang(optionen):
    a, n, p = (str(optionen.get(f"kalender_caldav_{x}") or "").strip() for x in ("adresse", "name", "passwort"))
    return (a if a.endswith("/") else a + "/", n, p) if a.startswith("https://") and n and p else None


# ---- iCalendar, nur so viel wie nötig

def zeilen(ics: str) -> list[str]:
    """Entfaltet: Fortsetzungszeilen beginnen mit Leerzeichen oder Tabulator."""
    aus = []
    for z in ics.replace("\r\n", "\n").split("\n"):
        if z[:1] in (" ", "\t") and aus:
            aus[-1] += z[1:]
        elif z:
            aus.append(z)
    return aus


def falte(z: str) -> str:
    roh, teile = z.encode(), []
    while len(roh) > 75:
        n = 75 if not teile else 74
        while roh[n] & 0xC0 == 0x80:   # nie mitten in einem Zeichen
            n -= 1
        teile.append(roh[:n])
        roh = roh[n:]
    teile.append(roh)
    return "\r\n ".join(t.decode() for t in teile)


def name_von(z: str) -> str:
    return re.split(r"[;:]", z, maxsplit=1)[0].upper()


def wert(z: str) -> str:
    """Wert hinter dem ersten Doppelpunkt außerhalb von Anführungszeichen."""
    drin = False
    for i, c in enumerate(z):
        if c == '"':
            drin = not drin
        elif c == ":" and not drin:
            return z[i + 1:]
    return ""


def klar(t: str) -> str:
    return re.sub(r"\\([nN,;\\])", lambda m: "\n" if m[1] in "nN" else m[1], t)


def maske(t: str) -> str:
    return t.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\n").replace("\n", "\\n")


def beginn(z: str):
    """DTSTART-Zeile -> (Tag oder Zeitpunkt in Berlin, ganztägig)"""
    w, kopf = wert(z).strip(), z.split(":", 1)[0].upper()
    if "VALUE=DATE" in kopf and "DATE-TIME" not in kopf or re.fullmatch(r"\d{8}", w):
        return datetime.strptime(w[:8], "%Y%m%d").date(), True
    t = datetime.strptime(w[:15], "%Y%m%dT%H%M%S")
    if w.endswith("Z"):
        return t.replace(tzinfo=timezone.utc).astimezone(BERLIN), False
    zone = re.search(r'TZID="?([^":;]+)', z.split(":", 1)[0], re.I)
    try:
        return t.replace(tzinfo=ZoneInfo(zone[1]) if zone else BERLIN).astimezone(BERLIN), False
    except (KeyError, ValueError):
        return t.replace(tzinfo=BERLIN), False


def termine(ics: str):
    """[(Zeilen des VEVENT, erste Zeile, Zeile nach der letzten)] im entfalteten Text"""
    z, aus, an = zeilen(ics), [], None
    for i, s in enumerate(z):
        if s.upper() == "BEGIN:VEVENT":
            an = i
        elif s.upper() == "END:VEVENT" and an is not None:
            aus.append((z[an:i + 1], an, i + 1))
            an = None
    return z, aus


def passt(ev, titel, von, ganz):
    felder = {name_von(s): s for s in ev}
    if "DTSTART" not in felder or klar(wert(felder.get("SUMMARY", ""))).strip().casefold() != titel.strip().casefold():
        return False
    try:
        b, g = beginn(felder["DTSTART"])
    except ValueError:
        return False
    return g == ganz and b == von


def utc(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def setze(ev, neu, jetzt):
    """VEVENT-Zeilen mit neuem Titel, Zeiten, Ort, Notiz; alles andere (Teilnehmer, Erinnerungen) bleibt."""
    weg = {"SUMMARY", "DTSTART", "DTEND", "DURATION", "LOCATION", "DESCRIPTION", "LAST-MODIFIED", "DTSTAMP", "SEQUENCE"}
    folge = next((int(wert(s)) for s in ev if name_von(s) == "SEQUENCE" and wert(s).strip().isdigit()), 0)
    tiefe, kern, rest = 0, [], []
    for s in ev[1:-1]:      # Erinnerungen (VALARM) haben eigene DESCRIPTION-Zeilen: nur die oberste Ebene anfassen
        if s.upper().startswith("BEGIN:"):
            tiefe += 1
        (rest if tiefe else kern).append(s)
        if s.upper().startswith("END:"):
            tiefe -= 1
    kern = [s for s in kern if name_von(s) not in weg]
    if neu["ganz"]:
        zeit = [f"DTSTART;VALUE=DATE:{neu['von']:%Y%m%d}", f"DTEND;VALUE=DATE:{neu['bis'] + timedelta(days=1):%Y%m%d}"]
    else:
        zeit = [f"DTSTART:{utc(neu['von'])}", f"DTEND:{utc(neu['bis'])}"]
    dazu = [f"SUMMARY:{maske(neu['titel'])}", *zeit, f"DTSTAMP:{utc(jetzt)}", f"LAST-MODIFIED:{utc(jetzt)}", f"SEQUENCE:{folge + 1}"]
    for feld, k in (("LOCATION", "ort"), ("DESCRIPTION", "notiz")):
        if neu.get(k):
            dazu.append(f"{feld}:{maske(neu[k])}")
    return [ev[0], *kern, *dazu, *rest, ev[-1]]


# ---- Server

class Kalenderserver:
    def __init__(self, adresse, name, passwort, uhr=lambda: datetime.now(timezone.utc)):
        self.adresse, self.uhr, self.zuhause = adresse, uhr, None
        self.kopf = {"Authorization": "Basic " + base64.b64encode(f"{name}:{passwort}".encode()).decode()}

    async def frage(self, methode, url, erlaubt=(200, 201, 204, 207), **kw):
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25), headers=self.kopf) as s:
                async with s.request(methode, url, allow_redirects=False, **kw) as r:
                    text = await r.text()
                    if r.status in (401, 403):
                        raise Fehler(409, "Der Kalenderserver nimmt die Anmeldung nicht an.", einrichten=True)
                    if r.status == 412:
                        raise Fehler(409, "Der Termin wurde inzwischen woanders geändert. Bitte neu laden.")
                    if r.status not in erlaubt:
                        raise Fehler(502, "Der Kalenderserver antwortet unerwartet.")
                    return text
        except (aiohttp.ClientError, TimeoutError):
            raise Fehler(502, "Der Kalenderserver ist nicht erreichbar.") from None

    async def verweis(self, url, feld, ns=D):
        """Ein href aus den Eigenschaften einer Adresse, etwa der eigene Benutzer oder der Ort seiner Kalender."""
        kurz = "d" if ns == D else "c"
        frage = f'<d:propfind xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:prop><{kurz}:{feld}/></d:prop></d:propfind>'
        text = await self.frage("PROPFIND", url, erlaubt=(200, 207, 404, 405), data=frage, headers={"Depth": "0", "Content-Type": "application/xml"})
        try:
            href = ET.fromstring(text).findtext(f".//{ns}{feld}/{D}href")
        except ET.ParseError:
            return None
        return urljoin(url, href.strip()) if href and href.strip() else None

    async def heim(self):
        """Wo die Kalender liegen. Viele Server (iCloud) nennen das erst über den Benutzer; sonst gilt die Adresse selbst."""
        if self.zuhause is None:
            ich = await self.verweis(self.adresse, "current-user-principal")
            ort = await self.verweis(ich, "calendar-home-set", C) if ich else None
            self.zuhause = ort if ort and ort.startswith("https://") or ort and ort.startswith(self.adresse.split("/", 3)[0]) else self.adresse
            if not self.zuhause.endswith("/"):
                self.zuhause += "/"
        return self.zuhause

    async def sammlung(self, name):
        """Adresse des Kalenders mit diesem Namen (wie er am Folio heißt oder in Home Assistant: calendar.<name>)."""
        frage = '<d:propfind xmlns:d="DAV:"><d:prop><d:displayname/><d:resourcetype/></d:prop></d:propfind>'
        heim = await self.heim()
        text = await self.frage("PROPFIND", heim, data=frage, headers={"Depth": "1", "Content-Type": "application/xml"})
        gleich = lambda t: re.sub(r"[^a-z0-9äöüß]", "", (t or "").casefold())
        treffer = []
        try:
            wurzel = ET.fromstring(text)
        except ET.ParseError:
            raise Fehler(502, "Der Kalenderserver antwortet unerwartet.") from None
        for r in wurzel.iter(D + "response"):
            if r.find(f".//{D}resourcetype/{C}calendar") is None:
                continue
            href = r.findtext(D + "href") or ""
            anzeige = r.findtext(f".//{D}displayname") or ""
            if gleich(name) in (gleich(anzeige), gleich(href.rstrip("/").rsplit("/", 1)[-1])):
                treffer.append(urljoin(heim, href))
        if len(treffer) != 1:
            raise Fehler(422, "Dieser Kalender ist am Kalenderserver nicht eindeutig zu finden.")
        return treffer[0]

    async def finde(self, kalender, titel, von, ganz):
        """-> (Adresse, ETag, entfaltete Zeilen, erste, letzte+1 des VEVENT). Genau ein Termin muss passen."""
        url = await self.sammlung(kalender)
        a = datetime.combine(von, datetime.min.time(), BERLIN) if ganz else von
        fenster = (utc(a - timedelta(days=1)), utc(a + timedelta(days=2)))
        frage = ('<c:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:prop><d:getetag/><c:calendar-data/></d:prop>'
                 '<c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT">'
                 f'<c:time-range start="{fenster[0]}" end="{fenster[1]}"/></c:comp-filter></c:comp-filter></c:filter></c:calendar-query>')
        text = await self.frage("REPORT", url, data=frage, headers={"Depth": "1", "Content-Type": "application/xml"})
        treffer, serie = [], False
        try:
            wurzel = ET.fromstring(text)
        except ET.ParseError:
            raise Fehler(502, "Der Kalenderserver antwortet unerwartet.") from None
        for r in wurzel.iter(D + "response"):
            ics = r.findtext(f".//{C}calendar-data") or ""
            z, liste = termine(ics)
            for ev, i, j in liste:
                if not passt(ev, titel, von, ganz):
                    continue
                if len(liste) > 1 or any(name_von(s) in SERIE for s in ev):
                    serie = True
                    continue
                treffer.append((urljoin(url, r.findtext(D + "href") or ""), r.findtext(f".//{D}getetag") or "", z, i, j))
        if not treffer and serie:
            raise Fehler(422, "Serientermine lassen sich hier nicht ändern oder löschen.")
        if len(treffer) != 1:
            raise Fehler(404 if not treffer else 422, "Der Termin ist am Kalenderserver nicht eindeutig zu finden." if treffer
                         else "Der Termin ist am Kalenderserver nicht zu finden.")
        return treffer[0]

    async def loesche(self, kalender, titel, von, ganz):
        url, etag, *_ = await self.finde(kalender, titel, von, ganz)
        await self.frage("DELETE", url, erlaubt=(200, 204, 404), headers={"If-Match": etag} if etag else {})

    async def aendere(self, kalender, titel, von, ganz, neu):
        url, etag, z, i, j = await self.finde(kalender, titel, von, ganz)
        z[i:j] = setze(z[i:j], neu, self.uhr())
        ics = "\r\n".join(falte(s) for s in z) + "\r\n"
        kopf = {"Content-Type": "text/calendar; charset=utf-8"} | ({"If-Match": etag} if etag else {})
        await self.frage("PUT", url, data=ics.encode(), headers=kopf)
