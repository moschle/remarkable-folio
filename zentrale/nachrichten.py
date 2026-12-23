"""Nachrichten (Telegram): Vermittler zum Server mp02-gateway (github.com/moschle/kuckuck, server/mp02-gateway)."""
import asyncio
import io
import logging
import re
from datetime import datetime
from urllib.parse import quote
from zoneinfo import ZoneInfo

import aiohttp
from aiohttp import web
from PIL import Image, ImageOps

from app import Fehler
from rm import rtl

log = logging.getLogger("zentrale.nachrichten")
BERLIN = ZoneInfo("Europe/Berlin")
WARTEN = 18  # Sekunden; der Bote gibt eine Abfrage nach 25 auf
JE = 30
ARTEN = {"voice": "sprache", "audio": "ton", "image": "bild", "video": "video", "file": "datei", "locked": "gesperrt"}
VORSCHAU = {"🎤 voice message": "Sprachnachricht", "🖼 photo": "Bild", "🎞 video": "Video", "🔒 (not readable yet)": "Noch nicht lesbar"}
DATEINAME = re.compile(r"^[^\s/]+\.\w{2,5}$|^(image|photo|video)$", re.I)


def werte(optionen):
    return (str(optionen.get("nachrichten_adresse") or "").strip().rstrip("/"),
            str(optionen.get("nachrichten_schluessel") or "").strip())


def bereit(optionen):
    adresse, schluessel = werte(optionen)
    return adresse.startswith(("https://", "http://")) and bool(schluessel)


def zeit(ms):
    return datetime.fromtimestamp(ms / 1000, BERLIN).strftime("%Y-%m-%dT%H:%M") if ms else ""


def chat(r):
    v = str(r.get("preview") or "")
    v = " ".join(VORSCHAU.get(v, v.removeprefix("📎 ")).split())[:160]
    return {"id": r["id"], "name": r.get("name") or "Ohne Namen", "dienst": r.get("service") or "", "zeile": v,
            "zeit": zeit(r.get("ts")), "neu": int(r.get("unread") or 0), "archiv": bool(r.get("archived"))}


def nachricht(m):
    art = ARTEN.get(m.get("kind"), "text")
    text = str(m.get("body") or "").strip()
    if art in ("bild", "video", "sprache") and (art == "sprache" or DATEINAME.match(text)):
        text = ""  # nur der Dateiname, keine Bildunterschrift
    o = {"id": m["id"], "zeit": zeit(m.get("ts")), "von": "" if m.get("own") else str(m.get("from") or ""), "ich": bool(m.get("own")),
         "art": art, "text": text, "rtl": rtl(text)}
    if m.get("length_ms"):
        s = round(m["length_ms"] / 1000)
        o["dauer"] = f"{s // 60}:{s % 60:02d}"
    return o


def verkleinert(daten):
    """Graustufen in Bildschirmgröße; das Original braucht das Gerät nicht."""
    with Image.open(io.BytesIO(daten)) as b:
        b.draft("L", (1200, 1200))
        b = ImageOps.exif_transpose(b)
        if b.mode in ("RGBA", "LA", "P"):
            b = b.convert("RGBA")
            grund = Image.new("RGBA", b.size, "white")
            b = Image.alpha_composite(grund, b)
        b = b.convert("L")
        b.thumbnail((1000, 1000))
        aus = io.BytesIO()
        b.save(aus, "JPEG", quality=80)
        return aus.getvalue()


class Server:
    def __init__(self, optionen):
        self.adresse, self.schluessel = werte(optionen)

    async def rufe(self, methode, pfad, frist=20, roh=False, **kw):
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=frist)) as s:
                async with s.request(methode, f"{self.adresse}/v1/{pfad}", allow_redirects=False,
                                     headers={"Authorization": f"Bearer {self.schluessel}"}, **kw) as r:
                    if r.status in (401, 403):
                        raise Fehler(409, "Der Schlüssel für die Nachrichten wird nicht angenommen.")
                    if r.status == 404:
                        raise Fehler(404, "Diesen Chat gibt es nicht mehr.")
                    if r.status == 429:
                        raise Fehler(429, "Der Nachrichten-Server ist gerade gesperrt. Später noch einmal versuchen.")
                    if r.status != 200:
                        raise Fehler(502, "Der Nachrichten-Server antwortet gerade nicht.")
                    if roh:
                        teile, n = [], 0
                        async for t in r.content.iter_chunked(65536):
                            n += len(t)
                            if n > 25 << 20:
                                raise Fehler(413, "Das Bild ist zu groß.")
                            teile.append(t)
                        return b"".join(teile)
                    return await r.json()
        except (TimeoutError, aiohttp.ClientError, ValueError) as e:
            log.warning("Nachrichten-Server: %s", type(e).__name__)
            raise Fehler(502, "Der Nachrichten-Server ist gerade nicht erreichbar.") from None


def einrichten(app, optionen, daten):
    server = Server(optionen)

    def pruefen():
        if not bereit(optionen):
            raise Fehler(409, "Nachrichten sind nicht eingerichtet.", einrichten=True)

    def raum(wert):
        if not isinstance(wert, str) or not re.fullmatch(r"![^\s/?#]{1,250}", wert):
            raise Fehler(400, "Diesen Chat gibt es nicht.")
        return quote(wert, safe="")

    def ereignis(wert):
        if not isinstance(wert, str) or not re.fullmatch(r"\$[^\s/?#]{1,250}", wert):
            raise Fehler(400, "Diese Nachricht gibt es nicht.")
        return wert

    async def koerper(request):
        pruefen()
        d = await request.json()
        if not isinstance(d, dict):
            raise Fehler(400, "Anfrage ungültig.")
        return d

    async def liste(_):
        pruefen()
        d = await server.rufe("GET", "rooms")
        return web.json_response({"version": d.get("version", 0), "chats": [chat(r) for r in d.get("rooms") or []]})

    async def verlauf(request):
        pruefen()
        r = raum(request.query.get("id"))
        werte = {"limit": str(JE)}
        if vor := request.query.get("vor"):
            werte["before"] = vor
        d = await server.rufe("GET", f"rooms/{r}/messages", params=werte)
        return web.json_response({"nachrichten": [nachricht(m) for m in d.get("messages") or []], "vor": d.get("before") or ""})

    async def warten(request):
        pruefen()
        seit = request.query.get("seit", "0")
        if not re.fullmatch(r"\d{1,18}", seit):
            raise Fehler(400, "Anfrage ungültig.")
        d = await server.rufe("GET", "wait", frist=WARTEN + 4, params={"since": seit, "s": str(WARTEN)})
        # Nach einem Neustart zählt der Server wieder von vorn
        return web.json_response({"version": d.get("version", 0), "neues": d.get("version", 0) != int(seit)})

    async def bild(request):
        pruefen()
        r, e = raum(request.query.get("id")), ereignis(request.query.get("nachricht"))
        roh = await server.rufe("GET", f"media/{r}/{quote(e, safe='')}", roh=True)
        try:
            return web.Response(body=await asyncio.to_thread(verkleinert, roh), content_type="image/jpeg")
        except Exception as x:
            log.warning("Bild: %s", type(x).__name__)
            raise Fehler(422, "Dieses Bild lässt sich nicht zeigen.") from None

    async def senden(request):
        d = await koerper(request)
        r, text = raum(d.get("id")), str(d.get("text") or "").strip()
        if not text:
            raise Fehler(400, "Die Nachricht ist leer.")
        if len(text) > 4000:
            raise Fehler(413, "Die Nachricht ist zu lang.")
        # Dieselbe Kennung geht beim Server nur einmal hinaus, auch wenn die Antwort unterwegs verloren ging
        txn = re.sub(r"[^\w-]", "", request.headers.get("X-Kennung", ""))
        a = await server.rufe("POST", f"rooms/{r}/send", frist=40, json={"body": text, "txn": txn})
        return web.json_response({"ok": True, "id": a.get("id")})

    async def gelesen(request):
        d = await koerper(request)
        await server.rufe("POST", f"rooms/{raum(d.get('id'))}/read", json={"event": ereignis(d.get("nachricht"))})
        return web.json_response({"ok": True})

    app.router.add_get("/nachrichten", liste)
    app.router.add_get("/nachrichten/chat", verlauf)
    app.router.add_get("/nachrichten/warten", warten)
    app.router.add_get("/nachrichten/bild", bild)
    app.router.add_post("/nachrichten/senden", senden)
    app.router.add_post("/nachrichten/gelesen", gelesen)
