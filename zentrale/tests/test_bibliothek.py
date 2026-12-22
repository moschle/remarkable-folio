import app as zentrale
from conftest import SCHLUESSEL, Auf


def test_bibliothek(tmp_path, monkeypatch):
    monkeypatch.setenv("FOLIO_SHARE", str(tmp_path / "share"))
    geheim = tmp_path / "share/verwaltung-eingang"
    geheim.mkdir(parents=True)
    (geheim / "bescheid.pdf").write_bytes(b"%PDF geheim")
    with Auf(zentrale.baue_app({"schluessel": SCHLUESSEL}, tmp_path / "d", module=("bibliothek",))) as a:
        def lege(pfad, **kw):
            return a.lauf(a.anfrage("PUT", pfad, **kw))[0]
        assert a.get("/fachtexte") == (200, {"texte": []})
        assert lege("/fachtexte/datei?name=B%C3%BCrgel%202001.pdf", data=b"%PDF-eins") == 200
        assert lege("/fachtexte/datei?name=Alt.pdf", data=b"%PDF-zwei") == 200
        assert lege("/fachtexte/datei?name=Neu.epub", data=b"PK-drei") == 200
        assert lege("/fachtexte/datei?name=..%2Fx.pdf", data=b"%PDF") == 400
        assert lege("/fachtexte/datei?name=x.html", data=b"<html>") == 400
        assert lege("/fachtexte/datei?name=x.pdf", data=b"<html>") == 422
        (tmp_path / "share/fachtexte/link.pdf").symlink_to(geheim / "bescheid.pdf")
        assert lege("/fachtexte/liste", json=[
            {"datei": "Alt.pdf", "titel": "Alt", "gruppe": "Lyrik", "stand": "gelesen"},
            {"datei": "Bürgel 2001.pdf", "titel": "Bürgel 2001 Iqbal", "gruppe": "Nation", "stand": "läuft"},
            {"datei": "fehlt.pdf"}]) == 200
        assert lege("/fachtexte/liste", json={"a": 1}) == 400
        t = a.get("/fachtexte")[1]["texte"]
        assert [x["titel"] for x in t] == ["Bürgel 2001 Iqbal", "Neu", "Alt"] and t[0]["stand"] == "läuft"
        assert a.get(f"/fachtexte/datei?id={t[0]['id']}") == (200, b"%PDF-eins")
        assert a.get("/fachtexte/datei?id=weg")[0] == 404
