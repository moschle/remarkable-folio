"""Anki-Kartenseiten, die reiner Text nicht wiedergibt (Bilder, Formeln, Tabellen, verdeckte Bildteile), als graues Bild.

Das Aussehen der Vorlage bleibt weg, wie bei den Textkarten: eine Schrift, schwarz auf weiß. Ins Netz geht nichts,
Bilder kommen nur aus dem Medienordner der Sammlung.
"""
import base64
import hashlib
import html as h
import logging
import os
import re
from io import BytesIO
from pathlib import Path
from urllib.parse import unquote

from bs4 import BeautifulSoup
from pdfseiten import PDFIUM
from PIL import Image

log = logging.getLogger("zentrale.karten")
BREIT, HOCH = 1200, 3000          # Spalte der Karte auf dem Gerät; höher wird keine Seite
BILD = 1160, 560                  # so groß darf ein einzelnes Bild werden
FASSUNG = b"1"                    # erhöhen, wenn sich das Aussehen ändert
FORMEL = re.compile(r"\\\((.+?)\\\)|\\\[(.+?)\\\]|\[\$\](.+?)\[/\$\]|\[\$\$\](.+?)\[/\$\$\]", re.S)
NOETIG = re.compile(r"<img\b|<table\b|image-occlusion-container", re.I)
STUMM = ["script", "style", "button", "canvas", "iframe", "audio", "video", "svg", "input", "rp"]
STIL = """@page { size: %dpx %dpx; margin: 0 }
body { margin: 0; padding: 4px 0; font: 36px/1.25 'EB Garamond', Vazirmatn, 'Noto Serif', serif; text-align: center; color: #000 }
p, div { margin: 0 } h1, h2, h3, h4, h5, h6 { font-size: 44px; font-weight: normal; margin: 0 }
img { max-width: 100%% } img.bild { display: inline-block; margin: 8px 0 }
table { margin: 8px auto; border-collapse: collapse } td, th { border: 2px solid #555; padding: 6px 18px; vertical-align: top }
th { font-weight: normal; font-style: italic } ul, ol { display: inline-block; text-align: left; margin: 0 }
.luecke { font-weight: bold } hr { width: 120px; border: 0; border-top: 2px solid #555 } pre { white-space: pre-wrap }
""" % (BREIT, HOCH)


def noetig(seite: str) -> bool:
    return bool(NOETIG.search(seite) or FORMEL.search(seite))


def _daten(art, roh):
    return f"data:{art};base64," + base64.b64encode(roh).decode()


def _datei(medien, name):
    """Nur Dateien, die wirklich im Medienordner liegen."""
    p = (medien / unquote(name or "")).resolve()
    return p if p.parent == medien.resolve() and p.is_file() else None


def _raster(pfad):
    with Image.open(pfad) as b:
        b.draft("L", (BILD[0] * 2, BILD[1] * 2))
        b.thumbnail(BILD, Image.LANCZOS)
        if b.mode != "L":
            klar = b.convert("RGBA")
            grund = Image.new("RGBA", klar.size, "white")
            b = Image.alpha_composite(grund, klar)
        return b.convert("L")


def _bild(tag, medien):
    p = _datei(medien, tag.get("src"))
    wort = tag.get("alt") or "Bild fehlt"
    if not p:
        tag.replace_with(f"[{wort}]")
        return None
    try:
        if p.suffix.lower() == ".svg":
            tag["src"] = _daten("image/svg+xml", p.read_bytes())
            tag["style"] = f"max-height:{BILD[1]}px"
            tag["class"] = "bild"
            return None
        b = _raster(p)
    except Exception as e:
        log.warning("Ein Kartenbild ist nicht lesbar: %s", type(e).__name__)
        tag.replace_with(f"[{wort}]")
        return None
    aus = BytesIO()
    b.save(aus, "PNG")
    tag["src"], tag["class"] = _daten("image/png", aus.getvalue()), "bild"
    tag["style"] = f"width:{b.width}px;height:{b.height}px"
    return b.size


def _formel(m):
    tex = h.unescape(re.sub(r"<[^>]+>", " ", next(g for g in m.groups() if g)))
    abgesetzt = bool(m[2] or m[4])
    try:
        import ziamath
        f = ziamath.Latex(tex.strip(), size=38, inline=not abgesetzt)
        bild = f'<img src="{_daten("image/svg+xml", f.svg().encode())}" style="vertical-align:{f.getyofst():.1f}px">'
    except Exception:  # unbekannter Befehl: der Quelltext ist besser als nichts
        return h.escape(m[0])
    return f'<div style="margin:10px 0">{bild}</div>' if abgesetzt else bild


def _verdeckt(suppe, medien):
    """Anki deckt Bildteile mit einem Skript ab; hier liegen dieselben Formen als Zeichnung über dem Bild."""
    kasten = suppe.find(id="image-occlusion-container")
    if not kasten:
        return
    formen, rueck = [], bool(suppe.find(id="toggle"))
    for d in suppe.select("[data-shape]"):
        klasse = d.get("class") or []
        dran = "cloze" in klasse
        if "cloze-inactive" in klasse and str(d.get("data-occludeinactive")) != "1":
            continue
        zahl = lambda n, d=d: float(d.get("data-" + n) or 0)
        frei = "cloze-highlight" in klasse
        art = 'fill="none" stroke="#000" stroke-width="5"' if frei else f'fill="{"#ddd" if dran else "#fff"}" stroke="#000" stroke-width="3"'
        formen.append((d.get("data-shape"), zahl, d.get("data-points") or "", art, dran and not rueck))
    bild = kasten.find("img")
    groesse = _bild(bild, medien) if bild else None
    if not groesse:
        return
    b, hh = groesse
    teile = []
    for form, zahl, punkte, art, dran in formen:
        x, y = zahl("left") * b, zahl("top") * hh
        if form == "rect":
            w, k = zahl("width") * b, zahl("height") * hh
            teile.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{k:.1f}" {art}/>')
            if dran:
                teile.append(f'<text x="{x + w / 2:.1f}" y="{y + k / 2 + 11:.1f}" font-size="32" text-anchor="middle">?</text>')
        elif form == "ellipse":
            rx, ry = zahl("rx") * b, zahl("ry") * hh
            teile.append(f'<ellipse cx="{x + rx:.1f}" cy="{y + ry:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" {art}/>')
        elif form == "polygon":
            p = [float(z) for z in re.findall(r"-?\d*\.?\d+", punkte)]
            teile.append('<polygon points="' + " ".join(f"{u * b:.1f},{v * hh:.1f}" for u, v in zip(p[::2], p[1::2])) + f'" {art}/>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{b}" height="{hh}" viewBox="0 0 {b} {hh}">'
           f'<image xlink:href="{bild["src"]}" width="{b}" height="{hh}"/>{"".join(teile)}</svg>')
    neu = suppe.new_tag("img", src=_daten("image/svg+xml", svg.encode()), style=f"width:{b}px;height:{hh}px")
    neu["data-fertig"] = "1"
    for d in suppe.select("[data-shape], #toggle"):
        d.decompose()
    kasten.replace_with(neu)


def aufbereitet(seite: str, medien: Path) -> str:
    suppe = BeautifulSoup(seite, "html.parser")
    _verdeckt(suppe, medien)
    for t in suppe(STUMM):
        t.decompose()
    for t in suppe.find_all(True):
        if t.name == "img":
            if t.get("data-fertig"):
                continue
            t.attrs = {k: v for k, v in t.attrs.items() if k in ("src", "alt")}
            _bild(t, medien)
            continue
        luecke = "cloze" in (t.get("class") or [])
        t.attrs = {k: v for k, v in t.attrs.items() if k in ("colspan", "rowspan", "dir", "start", "type")}
        if luecke:
            t["class"] = "luecke"
        if t.name in ("a", "link", "meta", "base", "object", "embed"):
            t.unwrap()
    return FORMEL.sub(_formel, str(suppe))


def _drucken(koerper: str) -> Image.Image:
    import pypdfium2
    from weasyprint import HTML
    from weasyprint.urls import URLFetcher
    pdf = HTML(string=f'<!DOCTYPE html><meta charset="utf-8"><style>{STIL}</style><body dir="auto">{koerper}',
               url_fetcher=URLFetcher(allowed_protocols=("data",))).write_pdf()
    with PDFIUM:
        dok = pypdfium2.PdfDocument(pdf)
        try:
            bild = dok[0].render(scale=96 / 72, grayscale=True).to_pil().convert("L")
        finally:
            dok.close()
    return bild


def zeichne(seite: str, medien: Path, ablage: Path):
    """-> {"bild","b","h"}; einmal gezeichnete Seiten kommen aus der Ablage. None, wenn nichts zu sehen wäre."""
    koerper = aufbereitet(seite, medien)
    datei = ablage / hashlib.sha256(FASSUNG + koerper.encode()).hexdigest()[:32]
    try:
        roh = datei.read_bytes()
        os.utime(datei)
    except FileNotFoundError:
        bild = _drucken(koerper)
        rahmen = bild.point(lambda v: 255 - v).getbbox()
        if not rahmen:
            return None
        bild = bild.crop((0, max(0, rahmen[1] - 4), bild.width, min(bild.height, rahmen[3] + 4)))
        aus = BytesIO()
        bild.point(lambda v: round(v / 17) * 17).save(aus, "PNG", optimize=True)   # das Display hat 16 Stufen
        if len(aus.getvalue()) > 90_000:                                          # Foto
            aus = BytesIO()
            bild.save(aus, "JPEG", quality=78)
        roh = aus.getvalue()
        ablage.mkdir(parents=True, exist_ok=True)
        neu = datei.with_suffix(".neu")
        neu.write_bytes(roh)
        os.replace(neu, datei)
    with Image.open(BytesIO(roh)) as b:
        return {"bild": _daten("image/png" if roh[:4] == b"\x89PNG" else "image/jpeg", roh), "b": b.width, "h": b.height}


def aufraeumen(ablage: Path, hoechstens=200 << 20):
    """Am längsten nicht gezeigte Bilder weg, wenn die Ablage zu groß wird."""
    dateien = sorted(((p.stat().st_mtime, p.stat().st_size, p) for p in ablage.glob("*") if p.is_file()), reverse=True)
    summe = 0
    for _, groesse, p in dateien:
        summe += groesse
        if summe > hoechstens:
            p.unlink(missing_ok=True)
