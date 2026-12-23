"""PDFs vom Gerät für Claude: Text je Seite, Markierungen und eine Seite als Bild samt Handschrift."""
import json
import os
import re
import threading
from io import BytesIO
from pathlib import Path

import pypdfium2
from pypdf import PdfReader, PdfWriter
from rmscene import scene_items as si

import rm
import tinte

PDFIUM = threading.Lock()    # die Bibliothek verträgt nur einen Faden zugleich
KANTE = 1568                 # längere Bilder verkleinert die API ohnehin
BEHALTEN = 10
STAND = re.compile(r"[0-9a-f-]{36}_[0-9a-f]{1,16}-[0-9a-f]{1,16}")
HANDSCHRIFT = "[Auf dieser Seite steht Handschrift, lesbar mit seite_ansehen.]"
OHNE_TEXT = "[Ohne Textebene, vermutlich ein Scan. Lesbar mit seite_ansehen.]"


class Ablage:
    """Die zuletzt gefragten PDFs, damit das Gerät jedes nur einmal schickt."""

    def __init__(self, ordner: Path):
        self.ordner = ordner

    def pfad(self, stand) -> Path:
        if not STAND.fullmatch(str(stand or "")):
            raise ValueError("Stand ungültig")
        return self.ordner / f"{stand}.pdf"

    def da(self, stand):
        try:
            os.utime(self.pfad(stand))
            return True
        except FileNotFoundError:
            return False

    def lege(self, stand, roh: bytes):
        ziel = self.pfad(stand)
        if b"%PDF-" not in roh[:1024]:
            raise ValueError("kein PDF")
        self.ordner.mkdir(parents=True, exist_ok=True)
        for alt in self.ordner.glob(f"{stand.split('_')[0]}_*"):        # frühere Fassung desselben Dokuments
            alt.unlink(missing_ok=True)
        neu = ziel.with_suffix(".neu")
        neu.write_bytes(roh)
        os.replace(neu, ziel)
        for p in sorted(self.ordner.glob("*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True)[BEHALTEN:]:
            p.unlink(missing_ok=True)
            p.with_suffix(".json").unlink(missing_ok=True)

    def texte(self, stand) -> list[str]:
        """Text je PDF-Seite, nur beim ersten Mal ausgelesen."""
        datei = self.pfad(stand).with_suffix(".json")
        try:
            return json.loads(datei.read_text("utf-8"))
        except (FileNotFoundError, ValueError):
            pass
        with PDFIUM:
            dok = pypdfium2.PdfDocument(self.pfad(stand))
            try:
                texte = []
                for n in range(len(dok)):
                    seite = dok[n]
                    ebene = seite.get_textpage()
                    # Trennstriche am Zeilenende liefert pdfium als U+FFFE
                    t = re.sub(r"[\ufffe\u0002]\s*", "", ebene.get_text_range().replace("\r\n", "\n"))
                    texte.append(t.strip())
                    ebene.close()
                    seite.close()
            finally:
                dok.close()
        datei.write_text(json.dumps(texte, ensure_ascii=False), "utf-8")
        return texte


def zusatz(roh) -> str:
    """Markierungen, Getipptes und ein Hinweis auf Handschrift aus einer .rm-Seite."""
    if not roh:
        return ""
    try:
        baum = tinte.lies(roh)
    except Exception:
        return HANDSCHRIFT       # altes Format: ansehen geht dann auch nicht, aber verschwiegen wird es nicht
    if not baum:
        return ""
    aus, hand = [], False
    marken = []
    for t in tinte._teile(baum.root):
        if isinstance(t, si.GlyphRange):
            if t.text.strip() and t.rectangles:
                marken.append((min(r.y for r in t.rectangles), min(r.x for r in t.rectangles), " ".join(t.text.split())))
        elif t.points and t.tool not in tinte.WEG:
            hand = True
    aus += [f"[Vom Nutzer markiert: {t}]" for *_, t in sorted(marken)]
    if text := rm.text(roh).strip():
        aus.append(f"[Vom Nutzer dazugeschrieben: {text}]")
    if hand:
        aus.append(HANDSCHRIFT)
    return "\n".join(aus)


def seiten(texte, blaetter):
    """-> [(Kennung, Text, PDF-Seite oder None, .rm)] in der Reihenfolge des Geräts."""
    da = [b for b in blaetter if not b.get("weg")]
    if not any(b["pdf"] >= 0 for b in da):            # E-Book: das Gerät nennt keine PDF-Seiten
        da = [{"pdf": n, "rm": None} for n in range(len(texte))]
    aus = []
    for i, b in enumerate(da):
        n = b["pdf"] if 0 <= b["pdf"] < len(texte) else None
        text = "" if n is None else texte[n] or OHNE_TEXT
        aus.append((f"s{i}", "\n".join(filter(None, (text, zusatz(b.get("rm"))))), n, b.get("rm")))
    return aus


def bild(pdf: Path | None, n, roh) -> bytes:
    """Eine Seite mit allem, was darauf geschrieben ist, als JPEG."""
    w = PdfWriter()
    if pdf is not None and n is not None:
        leser = PdfReader(pdf)
        if leser.is_encrypted:
            leser.decrypt("")
        blatt = w.add_page(leser.pages[n])
    else:
        blatt = w.add_blank_page(tinte.BLATT[0] * tinte.PUNKT, tinte.BLATT[1] * tinte.PUNKT)
    baum = tinte.lies(roh)
    befehle, umriss = tinte.zeichnung(baum) if baum else ("", None)
    if befehle:
        tinte._lege_auf(w, blatt, befehle, umriss)
    puffer = BytesIO()
    w.write(puffer)
    with PDFIUM:
        dok = pypdfium2.PdfDocument(puffer.getvalue())
        try:
            seite = dok[0]
            b = seite.render(scale=min(KANTE / max(seite.get_size()), 4)).to_pil().convert("RGB")
            seite.close()
        finally:
            dok.close()
    aus = BytesIO()
    b.save(aus, "JPEG", quality=82)
    return aus.getvalue()
