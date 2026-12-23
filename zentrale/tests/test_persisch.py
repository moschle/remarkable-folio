import pytest

import app as zentrale
import persisch as P
from conftest import SCHLUESSEL, Auf
from pathlib import Path

BUCH = P.Woerterbuch(Path(P.__file__).with_name("woerterbuch.json.gz"))


def test_laut():
    assert P.laut("ġarâr") == P.laut("gharar") == P.laut("qarār")
    assert P.laut("xaste") == P.laut("khaste") and P.laut("khoob") == P.laut("xub")
    assert P.eben("می‌خوام") == P.eben("ميخوام")


def test_suche():
    t = BUCH.suche("خسته")
    assert t[0]["id"] == "fa:خسته" and "xaste" in t[0]["zusatz"] and "tired" in t[0]["zusatz"]
    assert any(x["id"] == "fa:خسته" for x in BUCH.suche("khaste"))
    assert BUCH.suche("müde")[0]["id"] == "fade:müde" and "خسته" in BUCH.suche("müde")[0]["zusatz"]
    assert BUCH.suche("میرم")[0]["id"] == "fa:رفتن"  # gebeugte Form
    assert BUCH.suche("qqqq") == []


def test_artikel():
    a = BUCH.artikel("fa", "رفتن")
    assert a["kapitel"][0]["absaetze"][0] == {"art": "p", "text": "raftan  ·  Verb", "rtl": False}
    assert any(x["rtl"] and x["art"] == "zitat" for x in a["kapitel"][0]["absaetze"]) and "CC BY-SA" in a["zitat"]
    assert any(x["text"] == "خسته" for x in BUCH.artikel("fade", "müde")["kapitel"][0]["absaetze"])
    with pytest.raises(zentrale.Fehler):
        BUCH.artikel("fa", "gibtesnicht")


@pytest.fixture
def auf(tmp_path, monkeypatch):
    fragen = []

    async def frage(self, system, text):
        fragen.append(text)
        return "دلم برات تنگ شده" if system is P.SCHRIFT else "هدیه (hediye) Geschenk\nبرات هدیه گرفتم.\nIch habe dir ein Geschenk besorgt."

    async def hole(self, url, frist=15, **werte):
        raise zentrale.Fehler(502, "aus")

    import lexikon
    monkeypatch.setattr(P.Persisch, "frage", frage)
    monkeypatch.setattr(lexikon.Lexikon, "hole", hole)
    with Auf(zentrale.baue_app({"schluessel": SCHLUESSEL}, tmp_path, ("persisch", "lexikon"))) as a:
        a.fragen = fragen
        yield a


def test_wandeln(auf):
    s, o = auf.post("/persisch", {"text": " delam barat tang shode\n"})
    assert s == 200 and o["text"] == " دلم برات تنگ شده\n"
    assert auf.post("/persisch", {"text": "سلام"}, kennung="kennung-2")[1]["text"] == "سلام" and len(auf.fragen) == 1
    assert auf.post("/persisch", {"text": " "}, kennung="kennung-3")[0] == 400
    assert auf.post("/persisch", {"text": "a" * 5000}, kennung="kennung-4")[0] == 413


def test_lexikon(auf):
    s, o = auf.get("/lexikon?q=خسته")
    assert o["treffer"][0]["quelle"] == "Wiktionary, Persisch" and o["fehler"] == [] and not any(t["id"].startswith("fac") for t in o["treffer"])
    o = auf.get("/lexikon?q=Geschenk")[1]
    assert o["treffer"][-1] == {"id": "fac:Geschenk", "titel": "Geschenk", "zusatz": "", "quelle": "Claude, Persisch"}
    for _ in range(2):
        a = auf.get("/lexikon/artikel?id=fac:Geschenk")[1]
        assert a["quelle"] == "Claude, Persisch" and a["kapitel"][0]["absaetze"][0]["rtl"]
    assert len(auf.fragen) == 1  # bleibt gespeichert
    assert auf.get("/lexikon/artikel?id=fa:خسته")[1]["titel"] == "خسته"
    assert {t["id"] for t in auf.get("/lexikon")[1]["treffer"]} == {"fac:Geschenk", "fa:خسته"}


def test_ohne_schluessel(tmp_path):
    with Auf(zentrale.baue_app({"schluessel": SCHLUESSEL}, tmp_path, ("persisch",))) as a:
        s, o = a.post("/persisch", {"text": "salam"})
        assert s == 409 and o["einrichten"]
