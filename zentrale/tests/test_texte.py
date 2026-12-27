import base64
import time

from rmscene import simple_text_document, write_blocks

import app as zentrale
from conftest import SCHLUESSEL, Auf
from texte import Texte, dateiname

def seite(text):
    import io
    import uuid
    f = io.BytesIO()
    write_blocks(f, list(simple_text_document(text, uuid.uuid4())))
    return f.getvalue()


A, B = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"


def test_fassungen_bleiben(tmp_path):
    uhr = [0]

    def jetzt():
        uhr[0] += 1
        return time.gmtime(uhr[0])

    t = Texte(tmp_path / "schreiben", jetzt)
    eins, zwei = seite("Kapitel\nErster Satz."), seite("Zweite Seite.")
    assert t.lege(A, "Roman", [eins, zwei]) == {"ok": True, "datei": "Roman.md"}
    assert (tmp_path / "schreiben/Roman.md").read_text("utf-8") == "Kapitel\nErster Satz.\nZweite Seite.\n"
    assert t.lege(A, "Roman", [eins, zwei]) == {"ok": True, "datei": "Roman.md", "gleich": True}
    assert not (tmp_path / "schreiben/.verlauf").exists()

    t.lege(A, "Roman", [seite("Kapitel\nNeuer Satz."), zwei])
    alt = list((tmp_path / "schreiben/.verlauf" / A).iterdir())
    assert len(alt) == 1 and alt[0].read_text("utf-8").startswith("Kapitel\nErster Satz.")

    # umbenannt: neue Datei, die alte liegt im Verlauf, nichts ist weg
    assert t.lege(A, "Roman: zweite/Fassung", [eins])["datei"] == "Roman zweite Fassung.md"
    assert not (tmp_path / "schreiben/Roman.md").exists()
    assert len(list((tmp_path / "schreiben/.verlauf" / A).iterdir())) == 2

    # ein anderes Notizbuch mit demselben Namen überschreibt nicht
    assert t.lege(B, "Roman: zweite/Fassung", [zwei])["datei"] == "Roman zweite Fassung (2222).md"
    assert (tmp_path / "schreiben/Roman zweite Fassung.md").read_text("utf-8") == "Kapitel\nErster Satz.\n"
    # eine fremde Datei gleichen Namens auch nicht
    (tmp_path / "schreiben/Fremd.md").write_text("von Hand")
    assert t.lege(B, "Fremd", [zwei])["datei"] == "Fremd (2222).md"
    assert (tmp_path / "schreiben/Fremd.md").read_text() == "von Hand"


def test_nichts_zu_sichern(tmp_path):
    t = Texte(tmp_path / "schreiben")
    assert t.lege(A, "Leer", [seite(" ")]) == {"ok": True, "leer": True}
    assert not (tmp_path / "schreiben").exists()
    assert dateiname(" .. ") == "Ohne Titel" and dateiname("a\x00b/c") == "a b c"


def test_route(tmp_path, monkeypatch):
    monkeypatch.setenv("FOLIO_SHARE", str(tmp_path / "share"))
    rm = base64.b64encode(seite("Hallo")).decode()
    with Auf(zentrale.baue_app({"schluessel": SCHLUESSEL}, tmp_path / "daten", ("texte",))) as a:
        assert a.post("/texte", {"id": A, "name": "Brief", "seiten": [{"id": "x", "rm": rm}]}) == (200, {"ok": True, "datei": "Brief.md"})
        assert (tmp_path / "share/schreiben/Brief.md").read_text("utf-8") == "Hallo\n"
        for falsch in ({"id": "../x", "name": "a", "seiten": []}, {"id": A, "name": "a", "seiten": [{"rm": "?"}]}, [1]):
            assert a.post("/texte", falsch, kennung="k" + str(hash(str(falsch))))[0] == 400
        kaputt = base64.b64encode(b"kein rm").decode()
        assert a.post("/texte", {"id": A, "name": "Brief", "seiten": [{"rm": kaputt}]}, kennung="kaputt-000000001")[0] == 422
        assert (tmp_path / "share/schreiben/Brief.md").read_text("utf-8") == "Hallo\n"
