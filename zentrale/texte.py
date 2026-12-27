"""Texte aus dem Ordner "Schreiben" des reMarkable als Markdown auf dem Heimserver, mit Verlauf. Der Bote schickt jedes
geänderte Notizbuch; hier entsteht /share/schreiben/<Name>.md, und jede frühere Fassung bleibt in .verlauf liegen.
Gelöscht wird nie etwas. Der Weg geht nur in diese Richtung: was hier jemand ändert, kommt nicht aufs Gerät."""
import asyncio
import base64
import binascii
import hashlib
import json
import os
import re
import time
from pathlib import Path

from aiohttp import web

from app import Fehler
import rmtext

STAND = ".stand.json"
VERLAUF = ".verlauf"
UUID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def bereit(_):
    return True


def dateiname(name: str) -> str:
    n = re.sub(r'[/\\:*?"<>|\x00-\x1f]', " ", name)
    n = re.sub(r"\s+", " ", n).strip(" .")[:120]
    return n or "Ohne Titel"


def summe(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class Texte:
    def __init__(self, ordner: Path, uhr=time.localtime):
        self.ordner, self.uhr = ordner, uhr

    def stand(self):
        try:
            return json.loads((self.ordner / STAND).read_text("utf-8"))
        except (OSError, ValueError):
            return {}

    def schreibe(self, pfad: Path, inhalt: str):
        pfad.parent.mkdir(parents=True, exist_ok=True)
        neu = pfad.with_name("." + pfad.name + ".teil")
        with open(neu, "w", encoding="utf-8") as f:
            f.write(inhalt)
            f.flush()
            os.fsync(f.fileno())
        os.replace(neu, pfad)

    def frei(self, name: str, kennung: str, stand) -> str:
        """Dateiname für dieses Notizbuch; tragen zwei denselben Namen, bekommt das spätere ein Stück seiner Kennung."""
        vergeben = {e["datei"].lower() for k, e in stand.items() if k != kennung}
        datei = dateiname(name) + ".md"
        if datei.lower() in vergeben or (self.ordner / datei).exists() and stand.get(kennung, {}).get("datei") != datei:
            datei = f"{dateiname(name)} ({kennung[:4]}).md"
        return datei

    def ablegen(self, pfad: Path, kennung: str):
        """Die Fassung, die gleich ersetzt wird, in den Verlauf."""
        if not pfad.is_file():
            return
        ziel = self.ordner / VERLAUF / kennung
        ziel.mkdir(parents=True, exist_ok=True)
        marke, n = time.strftime("%Y-%m-%d_%H%M%S", self.uhr()), 0
        while (ziel / f"{marke}{'-' + str(n) if n else ''} {pfad.name}").exists():
            n += 1
        os.replace(pfad, ziel / f"{marke}{'-' + str(n) if n else ''} {pfad.name}")

    def lege(self, kennung: str, name: str, seiten: list[bytes]):
        teile = [rmtext.lies(s) for s in seiten]
        text = "\n".join(t for t in teile if t is not None)
        if not text.strip():
            return {"ok": True, "leer": True}  # nur Handschrift oder nichts: es gibt keinen Text zu sichern
        if not text.endswith("\n"):
            text += "\n"
        stand = self.stand()
        alt = stand.get(kennung)
        datei = self.frei(name, kennung, stand)
        if alt and alt["datei"] == datei and alt["summe"] == summe(text) and (self.ordner / datei).is_file():
            return {"ok": True, "datei": datei, "gleich": True}
        if alt:  # auch nach dem Umbenennen: die alte Datei wandert in den Verlauf
            self.ablegen(self.ordner / alt["datei"], kennung)
        self.ablegen(self.ordner / datei, kennung)
        self.schreibe(self.ordner / datei, text)
        stand[kennung] = {"datei": datei, "summe": summe(text)}
        self.schreibe(self.ordner / STAND, json.dumps(stand, ensure_ascii=False, indent=1))
        return {"ok": True, "datei": datei}


def einrichten(app, optionen, daten: Path):
    t = Texte(Path(os.environ.get("FOLIO_SHARE", "/share")) / "schreiben")
    schloss = asyncio.Lock()

    async def lege(request):
        d = await request.json()
        if not isinstance(d, dict) or not UUID.fullmatch(str(d.get("id"))) or not isinstance(d.get("name"), str) \
                or not isinstance(d.get("seiten"), list):
            raise Fehler(400, "Anfrage ungültig.")
        try:
            seiten = [base64.b64decode(s["rm"], validate=True) for s in d["seiten"]]
        except (TypeError, KeyError, binascii.Error):
            raise Fehler(400, "Anfrage ungültig.")
        async with schloss:
            try:
                return web.json_response(await asyncio.to_thread(t.lege, d["id"], d["name"], seiten))
            except (ValueError, EOFError, AssertionError):
                raise Fehler(422, "Diese Seiten lassen sich nicht lesen.")

    app.router.add_post("/texte", lege)
