from io import BytesIO

import pytest
from pypdf import PdfReader
from reportlab.pdfgen import canvas
from rmscene import scene_items as si

import tinte


class Baum:
    def __init__(self, *teile, text=None):
        self.root = si.Group(node_id=None)
        self.root.children = type("K", (), {"values": lambda _: teile})()
        self.root_text = text


def linie(*orte, stift=si.Pen.FINELINER_2, farbe=si.PenColor.BLACK):
    return si.Line(farbe, stift, [si.Point(x, y, 0, 0, 16, 200) for x, y in orte], 1, 0)


@pytest.fixture
def pdf():
    f = BytesIO()
    c = canvas.Canvas(f, (400, 600))
    for t in ("Eins", "Zwei", "Drei"):
        c.drawString(50, 500, t)
        c.showPage()
    c.save()
    return f.getvalue()


@pytest.fixture
def lies(monkeypatch):
    baeume = {}
    monkeypatch.setattr(tinte, "lies", lambda roh: baeume[roh] if roh else None)
    monkeypatch.setattr(tinte, "hat_text", lambda b: bool(b.root_text))
    return baeume


def texte(daten):
    return [s.extract_text().strip() for s in PdfReader(BytesIO(daten)).pages]


def test_ohne_zeichnung_unveraendert(pdf, lies):
    lies[b"leer"] = Baum(linie((0, 0), stift=si.Pen.ERASER))
    assert tinte.mit_tinte(pdf, [(0, b"leer"), (1, None), (2, None)]) == pdf


def test_zeichnung_reihenfolge_und_eingefuegte_seite(pdf, lies):
    lies[b"a"] = Baum(linie((0, 100), (50, 120)), si.GlyphRange(None, 4, "Eins", si.PenColor.YELLOW, [si.Rectangle(-400, 300, 80, 40)]))
    lies[b"b"] = Baum(linie((0, 100), (10, 100)))
    aus = tinte.mit_tinte(pdf, [(2, None), (None, b"b"), (0, b"a")])      # Seite 2 am Gerät gelöscht
    assert texte(aus) == ["Drei", "", "Eins"]
    s = PdfReader(BytesIO(aus)).pages
    assert [float(x) for x in s[2].mediabox] == [0, 0, 400, 600] and "/FolioTinte" in s[2]["/Resources"]["/XObject"]
    form = s[2]["/Resources"]["/XObject"]["/FolioTinte"].get_data().decode()
    assert "0.0 100.0 m 50.0 120.0 l" in form and "-400.0 300.0 80.0 40.0 re f" in form and "/FolioM gs" in form
    assert "/FolioTinte" not in s[0]["/Resources"].get("/XObject", {})


def test_notiz_neben_der_seite_vergroessert_das_blatt(pdf, lies):
    lies[b"a"] = Baum(linie((800, 2000), (900, 2100)))
    s = PdfReader(BytesIO(tinte.mit_tinte(pdf, [(0, b"a"), (1, None), (2, None)]))).pages[0]
    l, u, r, o = (float(x) for x in s.mediabox)
    assert (l, o) == (0, 600) and r == pytest.approx(200 + 900 * tinte.PUNKT + 12, abs=.1) and u < -60


def test_gedrehte_seite():
    from pypdf import PageObject
    p = PageObject.create_blank_page(None, 400, 600)
    punkt = lambda m, x, y: (round(m[0] * x + m[2] * y + m[4]), round(m[1] * x + m[3] * y + m[5]))
    assert punkt(tinte._lage(p), 0, 0) == (200, 600)
    assert punkt(tinte._lage(p.rotate(90)), 0, 0) == (0, 300)              # oben ist jetzt der linke Rand


def test_echte_datei(pdf):
    from pathlib import Path
    roh = (Path(__file__).parent / "rm" / "Normal_A_stroke_2_layers_v3.3.2.rm").read_bytes()
    aus = tinte.mit_tinte(pdf, [(0, roh), (1, None), (2, None)])
    assert texte(aus) == ["Eins", "Zwei", "Drei"] and "/FolioTinte" in PdfReader(BytesIO(aus)).pages[0]["/Resources"]["/XObject"]


def test_zweites_mal_beschrieben(pdf, lies):
    lies[b"a"], lies[b"b"] = Baum(linie((1, 1), (2, 2))), Baum(linie((7, 7), (8, 8)))
    rest = [(1, None), (2, None)]
    zwei = tinte.mit_tinte(tinte.mit_tinte(pdf, [(0, b"a"), *rest]), [(0, b"b"), *rest])
    xo = PdfReader(BytesIO(zwei)).pages[0]["/Resources"]["/XObject"]
    assert "1.0 1.0 m" in xo["/FolioTinte"].get_data().decode() and "7.0 7.0 m" in xo["/FolioTinte2"].get_data().decode()


def test_liste_passt_nicht_zum_pdf(pdf, lies):
    lies[b"a"] = Baum(linie((1, 1), (2, 2)))
    for blaetter in ([(0, b"a"), (1, None)], [(0, b"a"), (1, None), (7, None)]):
        with pytest.raises(ValueError):
            tinte.mit_tinte(pdf, blaetter, weg=set())
    assert len(PdfReader(BytesIO(tinte.mit_tinte(pdf, [(0, b"a"), (1, None)], weg={2}))).pages) == 2


def test_nur_tinte(lies):
    lies[b"a"], lies[b"t"] = Baum(linie((1, 1), (2, 2))), Baum()
    assert len(PdfReader(BytesIO(tinte.nur_tinte([b"t", b"a"]))).pages) == 1
    assert tinte.nur_tinte([b"t"]) is None


def test_altes_format():
    kopf = b"reMarkable .lines file, version=5".ljust(43)
    assert tinte.lies(kopf + bytes([1, 0, 0, 0, 0, 0, 0, 0])) is None
    with pytest.raises(tinte.AltesFormat):
        tinte.lies(kopf + bytes([1, 0, 0, 0, 1, 0, 0, 0, 9]))


def test_notizbuch_mit_handschrift(pdf, lies, monkeypatch):
    import post
    lies[b"t"], lies[b"a"] = Baum(text=True), Baum(linie((1, 1), (2, 2)))
    monkeypatch.setattr(post, "lies", tinte.lies)
    monkeypatch.setattr(post, "hat_text", tinte.hat_text)
    monkeypatch.setattr(post, "baue", lambda name, seiten, art: pdf)
    assert texte(post.notizbuch("N", [b"t", b"a"], "pdf")) == ["Eins", "Zwei", "Drei", ""]
    assert len(texte(post.notizbuch("N", [b"a"], "pdf"))) == 1
    with pytest.raises(post.Unlesbar):
        post.notizbuch("N", [b"t", b"a"], "docx")


def test_antwort_auf_eigene_mail():
    import email
    import post
    m = email.message_from_string("From: Ich <ich@x.de>\nTo: b@y.de\n\n")
    assert [a for _, a in post.antwortziele(m, {"adresse": "ICH@x.de"})] == ["b@y.de"]
    assert [a for _, a in post.antwortziele(m, {"adresse": "b@y.de"})] == ["ich@x.de"]
