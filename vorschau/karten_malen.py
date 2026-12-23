#!/usr/bin/env python3
"""Zeichnet die Probekarten der Attrappe mit zentrale/karten.py nach vorschau/karten."""
import base64, sys, tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "zentrale"))
import karten
from PIL import Image, ImageDraw

VERDECKT = ('<div id="image-occlusion-container"><img src="skizze.png"></div>'
            '<div class="cloze{}" data-shape="rect" data-left=".12" data-top=".2" data-width=".45" data-height=".6"></div>'
            '<div class="cloze-inactive" data-occludeinactive="1" data-shape="ellipse" data-left=".6" data-top=".25" data-rx=".18" data-ry=".2"></div>')
SEITEN = {
    "frage": r"Die Ableitung von \(f(x)=\frac{x^2}{\sqrt{2\pi}}\) ist gesucht. Dazu das Bild:<br><img src='skizze.png'>",
    "loesung": r"\[f'(x)=\frac{2x}{\sqrt{2\pi}}\]<table><tr><th>Sg.</th><th>Pl.</th></tr><tr><td>Haus</td><td>Häuser</td></tr><tr><td>کتاب</td><td>کتاب‌ها</td></tr><tr><td>Baum</td><td>Bäume</td></tr><tr><td>Hand</td><td>Hände</td></tr><tr><td>Buch</td><td>Bücher</td></tr></table>",
    "verdeckt": VERDECKT.format(""),
    "offen": VERDECKT.format("-highlight"),
}

with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    b = Image.new("RGB", (1600, 1000), "white")
    d = ImageDraw.Draw(b)
    d.ellipse((200, 200, 900, 800), fill="#8888cc")
    d.rectangle((1000, 300, 1500, 600), fill="#cc6666")
    b.save(t / "skizze.png")
    (HIER / "karten").mkdir(exist_ok=True)
    for name, seite in SEITEN.items():
        e = karten.zeichne(seite, t, t / "ablage")
        (HIER / "karten" / f"{name}.png").write_bytes(base64.b64decode(e["bild"].split(",")[1]))
        print(name, e["b"], e["h"])
