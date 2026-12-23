import base64
from io import BytesIO

from PIL import Image

import karten


def bild(e):
    return Image.open(BytesIO(base64.b64decode(e["bild"].split(",")[1]))).convert("L")


def test_noetig():
    assert not karten.noetig("<b>Haus</b><br>خانه, 5 $ und 6 $")
    assert all(map(karten.noetig, ('<img src="a.png">', r"\(x^2\)", "<table><tr><td>1</td></tr></table>")))


def test_nur_eigene_dateien(tmp_path):
    medien = tmp_path / "medien"
    medien.mkdir()
    Image.new("RGB", (300, 200), "black").save(medien / "a b.png")
    Image.new("RGB", (300, 200), "black").save(tmp_path / "geheim.png")
    schwarz = lambda s: sum(bild(karten.zeichne(s, medien, tmp_path / "ablage")).histogram()[:40])
    assert schwarz('<img src="a%20b.png">') > 50_000
    for fremd in ("../geheim.png", str(tmp_path / "geheim.png"), "file://" + str(tmp_path / "geheim.png"), "https://example.org/x.png"):
        assert schwarz(f'<img src="{fremd}">') < 20_000
    assert schwarz(f'<table><tr><td style="background:url(file://{tmp_path}/geheim.png);width:300px;height:200px">x</td></tr></table>') < 20_000


def test_formel_und_ablage(tmp_path):
    e = karten.zeichne(r"\(\frac{a}{b}\) und \(\unsinn\)", tmp_path, tmp_path / "ablage")
    assert e["b"] == 1200 and e["h"] > 30
    assert len(list((tmp_path / "ablage").iterdir())) == 1
    assert karten.zeichne(r"\(\frac{a}{b}\) und \(\unsinn\)", tmp_path, tmp_path / "ablage") == e
    karten.aufraeumen(tmp_path / "ablage", 0)
    assert not list((tmp_path / "ablage").iterdir())
