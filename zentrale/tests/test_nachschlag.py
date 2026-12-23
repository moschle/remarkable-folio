"""Nachschlagen: Wort aus dem PDF-Text, Satz, Sprache, eigene Wörterbücher, Karte in Anki."""
from pathlib import Path

import nachschlag as n
import pytest

UM = "This is one of the central con-\ntentions of the book. The claim that\nthe state was weak has been contested by many authors. It is not"


def test_wort_und_satz():
    assert n.wort_aus(" „ﬁnden“, ") == "finden"
    assert n.ganzes("con", UM) == "contentions" == n.ganzes("tentions", UM)
    assert n.ganzes("claim", UM) == "claim"
    assert n.ganzes("contes", UM) == "contested"        # halb erfasstes Wort in schiefen Scans
    assert n.ganzes("fehlend", UM) == "fehlend"
    assert n.satz_um("weak", UM) == "The claim that the state was weak has been contested by many authors."
    assert n.satz_um("fehlt", UM) == ""


@pytest.mark.parametrize("text,soll", [(UM, "en"), ("Die Gabe ist nicht nur ein Geschenk", "de"), ("c'est un des enjeux de la guerre", "fr"), ("Habermas", "")])
def test_sprache(text, soll):
    assert n.sprache("Habermas", text) == soll


BUCH = Path(n.__file__).with_name("fremdwoerter.db")      # entsteht beim Bauen, siehe Dockerfile
mit_buch = pytest.mark.skipif(not BUCH.exists(), reason="fremdwoerter.db fehlt")


@mit_buch
def test_fremd():
    w = n.Nachschlag(BUCH, None)
    assert w.fremd("contentions", ["en"])["wort"] == "contention"
    assert w.fremd("went", ["en"])["wort"] == "go"
    assert w.fremd("l’enjeu", ["fr"])["wort"] == "enjeu"
    assert w.fremd("xyzzyq", ["en", "fr", "la"]) is None


@mit_buch
def test_karte(tmp_path):
    import app as zentrale
    from conftest import SCHLUESSEL, Auf
    from test_anki import karte, sammlung
    col = sammlung(tmp_path / "anki")
    karte(col, "خِدمَت", "Dienst", "Persisch")
    karte(col, "Frage", "Antwort", "Wissen")
    col.close()
    opt = {"schluessel": SCHLUESSEL, "anki_benutzer": "m", "anki_passwort": "p"}
    with Auf(zentrale.baue_app(opt, tmp_path, module=("anki_", "persisch", "lexikon", "nachschlag"))) as a:
        nr = iter(range(10))
        tu = lambda **d: a.post("/wort/karte", d, kennung=f"kennung-karte-{next(nr)}")
        en = dict(wort="contention", bedeutung="These <strittig>", satz="The contention is weak.", werk="Mbembe")
        assert tu(**en)[1] == {"ok": True, "neu": True}
        assert tu(**en)[1] == {"ok": True, "neu": False}
        assert tu(wort="خدمت", bedeutung="Dienst")[1]["neu"] is False
        assert tu(wort="کِتاب", bedeutung="Buch", satz="weg")[1]["neu"] is True
        assert tu(wort="", bedeutung="x")[0] == 400
        assert a.post("/wort", {"wort": "contentions", "umfeld": UM}, kennung="kennung-wort-1")[1]["wort"] == "contention"
    col = sammlung(tmp_path / "anki")
    nach = {col.get_note(i).fields[0]: col.get_note(i) for i in col.find_notes("tag:nachgeschlagen")}
    assert "Mbembe" in nach["contention"].joined_fields() and "&lt;strittig&gt;" in nach["contention"].joined_fields()
    assert "weg" not in nach["کِتاب"].fields[1]
    assert col.decks.name(nach["contention"].cards()[0].did) == "Nachgeschlagen"
    assert col.decks.name(nach["کِتاب"].cards()[0].did) == "Persisch"
    col.close()


def test_fehlende_trennstriche():
    um = ("eine kollektive Heuchelei hereinfällt, die sich darauf versteht, die\nProbleme falsch darzustellen, um besser die abscheulichen Lö\n"
          "sungen zu rechtfertigen, die man für sie zur Anwendung bringt.\nDas heißt mit anderen Worten, dass die soge\nnannte Zivilisation und\nder Rest")
    for w in ("Lö-", "sungen"):
        u = n.trennstriche(w, um)
        assert n.ganzes(w, u) == "Lösungen" and "abscheulichen Lösungen zu" in n.satz_um("Lösungen", u) and "die Probleme" in n.verbinde(u)
    assert n.ganzes("soge-", n.trennstriche("soge-", um)) == "sogenannte"
    assert "und der Rest" in n.verbinde(n.trennstriche("Heuchelei", um))
