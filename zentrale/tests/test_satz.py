import base64
from datetime import date
from io import BytesIO
from pathlib import Path

import pypdf
import pytest

import app as zentrale
import satz
from conftest import SCHLUESSEL, Auf
from rmtext import lies

RM = Path(__file__).parent / "rm"


def test_lies():
    assert lies((RM / "Bold_Heading_Bullet_Normal.rm").read_bytes()) == "## A\n# new line\n- B is a letter of the alphabet\nC"
    assert lies((RM / "Normal_A_stroke_2_layers_v3.3.2.rm").read_bytes()).split("\n")[2:4] == ["Normal **bold** *italic*", "**Bold** *italic* normal"]


def html(text, stil="aufsatz", **kw):
    return satz.seite("Probe", text, stil, **kw)


def test_absaetze():
    aus = html("Eins\nZwei\n1918. Das Jahr\n- a\n- b\n  - c\nDrei\u2028Vier\n> Zitat\n> weiter")[0]
    assert "<p>Eins</p>\n<p>Zwei</p>\n<p>1918. Das Jahr</p>" in aus and "<ol" not in aus
    assert aus.count("<ul>") == 2 and '<p class="vers">Drei<br />\nVier</p>' in aus
    assert "<p>Zitat</p>\n<p>weiter</p>" in aus


def test_fussnoten():
    aus, hinweis = html("Eins[^1] zwei[^b] eins[^1].\n[^b]: Note *b*\n[^1]: Note a")
    assert '<span class="fn">Note a</span>' in aus and '<span class="fn">Note <em>b</em></span>' in aus
    assert '<sup class="wieder">1</sup>' in aus and not hinweis
    # nichts geht verloren
    aus, hinweis = html("Eins[^x].\n[^y]: Allein")
    assert "[^x]" in aus and "[^y]: Allein" in aus and hinweis == "Fußnote ohne Gegenstück: x, y"


def test_kopf_und_sprache():
    aus = html("---\ntitle: \"Titel\"\ntags:\n- a\nlang: en\n---\nHe said \"yes\" <b>")[0]
    assert '<h1 class="titel">Titel</h1>' in aus and 'lang="en"' in aus and "“yes” &lt;b&gt;" in aus and "tags" not in aus
    assert "„ja“" in html('Er sagte "ja" und das ist nicht viel.')[0]
    assert '<h1 class="titel">Anfang</h1>' in html("# Anfang\nText")[0]
    # Kein Kopf: ein Strich am Anfang und ein Doppelpunkt im Text bleiben stehen
    assert "Anfang: so" in html("---\nAnfang: so")[0]
    with pytest.raises(zentrale.Fehler):
        html("\n \n")


def test_brief():
    aus = html("An: Verlag, Weg 1, 10115 Berlin\nBetreff: Kapitel\n\nGuten Tag,\nText\nMit freundlichen Grüßen\nM.", "brief",
               absender="M. B., Weg 2", heute=date(2026, 3, 4))[0]
    assert "Verlag<br>Weg 1<br>10115 Berlin" in aus and "M. B. · Weg 2" in aus and "4. März 2026" in aus
    assert '<p class="betreff">Kapitel</p>' in aus and '<p class="gruss">Mit freundlichen Grüßen</p>' in aus


def test_persisch():
    aus = html("بنی‌آدم اعضای یکدیگرند\nText")[0]
    assert '<p dir="rtl">بنی' in aus and "<p>Text</p>" in aus


@pytest.mark.parametrize("stil", satz.STILE)
def test_pdf(stil):
    roh, _ = satz.pdf("Probe", "# Über\nText[^1] und mehr\n[^1]: Anmerkung\n| a | b |\n|---|---|\n| 1 | 2 |", stil)
    d = pypdf.PdfReader(BytesIO(roh))
    t = d.pages[0].extract_text()
    assert len(d.pages) == 1 and all(x in t for x in ("Über", "mehr", "Anmerkung")) and d.metadata.title == "Probe"
    b = d.pages[0].mediabox
    assert (round(b.width), round(b.height)) == ((447, 596) if stil == "korrektur" else (595, 842))


def test_normseite():
    zeile = "x" * 59
    d = pypdf.PdfReader(BytesIO(satz.pdf("P", "\\\n".join([zeile + "y"] * 31), "normseite")[0]))
    assert [s.extract_text().count("xy") for s in d.pages] == [30, 1]


def test_weg(tmp_path):
    with Auf(zentrale.baue_app({"schluessel": SCHLUESSEL}, tmp_path, module=("satz",))) as a:
        rm = base64.b64encode((RM / "Bold_Heading_Bullet_Normal.rm").read_bytes()).decode()
        s, o = a.post("/satz", {"name": "Probe", "stil": "aufsatz", "seiten": [{"id": "a", "rm": rm}]})
        assert s == 200 and base64.b64decode(o["pdf"]).startswith(b"%PDF") and o["stil"] == "Aufsatz"
        assert a.post("/satz", {"name": "Probe", "stil": "x", "seiten": [{"rm": rm}]}, kennung="kennung-x1")[0] == 400
        assert a.post("/satz", {"name": "Probe", "stil": "brief", "seiten": [{"rm": "AAAA"}]}, kennung="kennung-x2")[0] == 422
        assert a.post("/satz", {"name": "Probe", "stil": "brief", "seiten": []}, kennung="kennung-x3")[0] == 422
