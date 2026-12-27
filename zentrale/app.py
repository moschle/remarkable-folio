import asyncio
import hashlib
import hmac
import importlib
import json
import logging
import os
import ssl
import sqlite3
import sys
import time
import traceback
from pathlib import Path

from aiohttp import web

if __name__ == "__main__":
    sys.modules["app"] = sys.modules["__main__"]

log = logging.getLogger("zentrale")
MODULE = ("kalender", "post", "claude_", "anki_", "bibliothek", "persisch", "lexikon", "nachschlag", "nachrichten", "texte", "satz")
MERKDAUER = 7 * 24 * 3600
MERKEN = web.ResponseKey("merken", bool)


class Fehler(Exception):
    def __init__(self, status, satz, **mehr):
        super().__init__(satz)
        self.status, self.inhalt = status, {"fehler": satz, **mehr}


def spur(e):
    """Ohne Meldungstext: der könnte Mailinhalte oder Zugangsdaten enthalten."""
    return f"{type(e).__name__}\n{''.join(traceback.format_tb(e.__traceback__))}"


@web.middleware
async def fehler_als_json(request, handler):
    try:
        return await handler(request)
    except Fehler as e:
        return web.json_response(e.inhalt, status=e.status)
    except web.HTTPException as e:
        if e.status < 400:
            raise
        satz = {404: "Nicht gefunden.", 405: "Methode nicht erlaubt.", 413: "Anfrage zu groß."}
        return web.json_response({"fehler": satz.get(e.status, "Anfrage ungültig.")}, status=e.status)
    except json.JSONDecodeError:
        return web.json_response({"fehler": "Kein gültiges JSON."}, status=400)
    except Exception as e:
        log.error("%s %s: %s", request.method, request.path, spur(e))
        return web.json_response({"fehler": "Interner Fehler der Zentrale."}, status=500)


def schluesselpruefung(schluessel):
    soll = hashlib.sha256(f"Bearer {schluessel}".encode()).digest()

    @web.middleware
    async def pruefen(request, handler):
        if request.method in ("GET", "HEAD") and request.path == "/gesund":
            return await handler(request)
        if len(schluessel) < 24:
            raise Fehler(409, "Schlüssel der Zentrale fehlt oder ist zu kurz.", einrichten=True)
        ist = request.headers.get("Authorization", "").encode("utf-8", "surrogateescape")
        if not hmac.compare_digest(hashlib.sha256(ist).digest(), soll):
            raise Fehler(401, "Schlüssel fehlt oder ist falsch.")
        return await handler(request)

    return pruefen


class Merker:
    """Erfolgreiche POST-Antworten je X-Kennung. Fehlschläge dürfen wiederholt werden,
    außer die Antwort trägt [MERKEN] (Ausgang unklar)."""

    def __init__(self, datei):
        self.db = sqlite3.connect(datei)
        self.db.execute("CREATE TABLE IF NOT EXISTS k(kennung TEXT PRIMARY KEY, zeit REAL,"
                        " status INTEGER, typ TEXT, inhalt BLOB)")
        self.db.commit()
        self.laufend = {}

    async def __call__(self, request, handler):
        kennung = request.headers.get("X-Kennung", "").strip()
        if not 8 <= len(kennung) <= 100:
            raise Fehler(400, "Kopf X-Kennung fehlt.")
        k = f"{request.path} {kennung}"
        await request.read()  # danach bis zum Start des Tasks kein await
        alt = self.db.execute("SELECT status, typ, inhalt FROM k WHERE kennung=? AND zeit>?",
                              (k, time.time() - MERKDAUER)).fetchone()
        if not alt:
            if k not in self.laufend:
                # eigener Task: ein Verbindungsabbruch beendet die Ausführung nicht
                self.laufend[k] = asyncio.create_task(self.ausfuehren(k, request, handler))
            alt = await asyncio.shield(self.laufend[k])
        status, typ, inhalt = alt
        return web.Response(status=status, body=inhalt, headers={"Content-Type": typ})

    async def ausfuehren(self, k, request, handler):
        try:
            antwort = await fehler_als_json(request, handler)
            erg = (antwort.status, antwort.headers.get("Content-Type", "application/json"),
                   bytes(antwort.body or b""))
            if antwort.status < 300 or antwort.get(MERKEN):
                with self.db:
                    self.db.execute("DELETE FROM k WHERE zeit<?", (time.time() - MERKDAUER,))
                    self.db.execute("INSERT OR REPLACE INTO k VALUES(?,?,?,?,?)", (k, time.time(), *erg))
            return erg
        finally:
            self.laufend.pop(k, None)


def optionen_lesen():
    return json.loads(Path(os.environ.get("FOLIO_OPTIONEN", "/data/options.json")).read_text("utf-8"))


def baue_app(optionen, daten: Path, module=MODULE):
    daten.mkdir(parents=True, exist_ok=True)
    merker = Merker(daten / "kennungen.db")

    @web.middleware
    async def einmal(request, handler):
        return await merker(request, handler) if request.method == "POST" else await handler(request)

    app = web.Application(
        client_max_size=64 * 1024 * 1024,
        middlewares=[fehler_als_json, schluesselpruefung(str(optionen.get("schluessel") or "")), einmal])
    geladen = {}
    for name in module:
        try:
            m = importlib.import_module(name)
            m.einrichten(app, optionen, daten)
            geladen[name.rstrip("_")] = m
        except Exception as e:
            log.error("Modul %s nicht geladen: %s", name, spur(e))

    async def gesund(_):
        return web.Response(text="ok")

    async def bereiche(_):
        erg = {}
        for name in MODULE:
            m = geladen.get(name.rstrip("_"))
            try:
                erg[name.rstrip("_")] = bool(m and m.bereit(optionen))
            except Exception as e:
                log.error("Modul %s: %s", name, spur(e))
                erg[name.rstrip("_")] = False
        return web.json_response(erg)

    app.router.add_get("/gesund", gesund)
    app.router.add_get("/bereiche", bereiche)
    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    schluesselpaar = Path(__file__).with_name("tls.pem")
    tls = None
    if schluesselpaar.exists():
        tls = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        tls.load_cert_chain(schluesselpaar)
    web.run_app(baue_app(optionen_lesen(), Path(os.environ.get("FOLIO_DATEN", "/data"))),
                port=8788, access_log=None, ssl_context=tls)
