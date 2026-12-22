"""Fachtexte als Liste zum Laden bei Bedarf. Die Dateien sind die unveränderten Originale; der Mac ergänzt sie."""
import asyncio
import hashlib
import json
import os
import re
from pathlib import Path

from aiohttp import web

from app import Fehler
from fachtexte import Fachtexte

LADBAR = {".pdf", ".epub"}
LISTE = ".liste.json"
STAENDE = ("läuft", "offen", "gelesen", "")


def bereit(_):
    return True


def kennung(pfad: str) -> str:
    return hashlib.sha256(pfad.encode()).hexdigest()[:16]


class Bibliothek:
    def __init__(self, ordner: Path):
        self.ordner = ordner

    def dateien(self):
        """{Kennung: Pfad}; Verweise nach außen und Verwaltung bleiben weg (Regeln wie bei der Suche)."""
        return {kennung(str(p.relative_to(self.ordner))): p
                for p, _ in Fachtexte.dateien(self.ordner, LADBAR)}

    def angaben(self):
        try:
            return json.loads((self.ordner / LISTE).read_text("utf-8"))
        except (OSError, ValueError):
            return []

    def liste(self):
        bekannt = {a["datei"]: (nr, a) for nr, a in enumerate(self.angaben())}
        erg = []
        for k, p in self.dateien().items():
            datei = str(p.relative_to(self.ordner))
            nr, a = bekannt.get(datei, (-1, {}))  # selbst Abgelegtes zuerst
            stand = a.get("stand", "")
            erg.append(((STAENDE.index(stand) if stand in ("läuft", "gelesen") else 1, nr, datei.lower()), {
                "id": k, "datei": datei, "titel": a.get("titel") or p.stem, "gruppe": a.get("gruppe", ""), "stand": stand,
                "art": p.suffix[1:].lower(), "groesse": p.stat().st_size}))
        return [e for _, e in sorted(erg, key=lambda x: x[0])]

    def lege(self, name, daten: bytes):
        if not re.fullmatch(r"[^/\\\x00-\x1f.][^/\\\x00-\x1f]{0,200}", name) or Path(name).suffix.lower() not in LADBAR:
            raise Fehler(400, "Der Dateiname ist ungültig.")
        if not daten.startswith((b"%PDF", b"PK")):
            raise Fehler(422, "Das ist weder PDF noch EPUB.")
        self.schreibe(name, daten)

    def schreibe(self, name, daten: bytes):
        self.ordner.mkdir(parents=True, exist_ok=True)
        neu = self.ordner / (hashlib.sha256(name.encode()).hexdigest()[:16] + ".teil")
        neu.write_bytes(daten)
        os.replace(neu, self.ordner / name)


def einrichten(app, optionen, daten: Path):
    b = Bibliothek(Path(os.environ.get("FOLIO_SHARE", "/share")) / "fachtexte")

    async def liste(_):
        return web.json_response({"texte": await asyncio.to_thread(b.liste)})

    async def datei(request):
        p = (await asyncio.to_thread(b.dateien)).get(request.query.get("id"))
        if not p:
            raise Fehler(404, "Diesen Text gibt es nicht mehr.")
        return web.FileResponse(p, headers={"Content-Type": "application/octet-stream"})

    async def lege(request):
        await asyncio.to_thread(b.lege, request.query.get("name", ""), await request.read())
        return web.json_response({"ok": True})

    async def angaben(request):
        d = await request.json()
        felder = ("datei", "titel", "gruppe", "stand")
        if not isinstance(d, list) or not all(isinstance(e, dict) and isinstance(e.get("datei"), str) for e in d):
            raise Fehler(400, "Anfrage ungültig.")
        roh = json.dumps([{f: str(e.get(f) or "") for f in felder} for e in d], ensure_ascii=False)
        await asyncio.to_thread(b.schreibe, LISTE, roh.encode())
        return web.json_response({"ok": True})

    app.router.add_get("/fachtexte", liste)
    app.router.add_get("/fachtexte/datei", datei)
    app.router.add_put("/fachtexte/datei", lege)
    app.router.add_put("/fachtexte/liste", angaben)
