import asyncio

from aiohttp import web

import app as zentrale
from conftest import SCHLUESSEL, Auf


def bau(tmp_path, schluessel=SCHLUESSEL, module=()):
    return zentrale.baue_app({"schluessel": schluessel}, tmp_path, module)


def zaehler(app, status=200):
    laeufe = []

    async def tun(request):
        laeufe.append((await request.json()))
        await asyncio.sleep(0.05)
        return web.json_response({"nr": len(laeufe)}, status=status)

    app.router.add_post("/tun", tun)
    return laeufe


def test_schluessel(tmp_path):
    with Auf(bau(tmp_path)) as a:
        assert a.get("/gesund", schluessel="")[0] == 200
        for falsch in ("", "x" * 32, SCHLUESSEL + "x", "ü" * 30):
            status, d = a.get("/bereiche", schluessel=falsch)
            assert status == 401 and d["fehler"]
        assert a.get("/bereiche") == (200, {"kalender": False, "post": False, "claude": False, "anki": False, "bibliothek": False, "persisch": False, "lexikon": False, "nachschlag": False, "nachrichten": False, "texte": False, "satz": False})
        assert a.get("/gibtsnicht") == (404, {"fehler": "Nicht gefunden."})


def test_kurzer_schluessel_sperrt_alles(tmp_path):
    with Auf(bau(tmp_path, "kurz")) as a:
        status, d = a.get("/bereiche", schluessel="kurz")
        assert status == 409 and d["einrichten"]


def test_fehlendes_modul(tmp_path):
    with Auf(bau(tmp_path, module=("gibt_es_nicht", "kalender"))) as a:
        assert a.get("/bereiche")[1]["claude"] is False


def test_kennung_doppelt_gleichzeitig_und_nach_neustart(tmp_path):
    app = bau(tmp_path)
    laeufe = zaehler(app)
    with Auf(app) as a:
        assert a.post("/tun", {}, kennung=None)[0] == 400

        async def zugleich():
            return await asyncio.gather(*(a.anfrage("POST", "/tun", "doppel-0001", json={}) for _ in range(5)))

        erg = a.lauf(zugleich())
        assert [(s, d) for s, d, _ in erg] == [(200, {"nr": 1})] * 5 and len(laeufe) == 1
        assert a.post("/tun", {}, "doppel-0001") == (200, {"nr": 1})
        assert a.post("/tun", {}, "anders-0001") == (200, {"nr": 2})
    app = bau(tmp_path)
    laeufe = zaehler(app)
    with Auf(app) as a:
        assert a.post("/tun", {}, "doppel-0001") == (200, {"nr": 1}) and not laeufe


def test_kennung_fehlschlag_und_ablauf(tmp_path, monkeypatch):
    app = bau(tmp_path)
    laeufe = zaehler(app, 502)
    with Auf(app) as a:
        a.post("/tun", {}, "fehler-0001")
        a.post("/tun", {}, "fehler-0001")
        assert len(laeufe) == 2
    app = bau(tmp_path)
    laeufe = zaehler(app)
    with Auf(app) as a:
        a.post("/tun", {}, "ablauf-0001")
        jetzt = zentrale.time.time()
        monkeypatch.setattr(zentrale.time, "time", lambda: jetzt + 8 * 24 * 3600)
        a.post("/tun", {}, "ablauf-0001")
        assert len(laeufe) == 2


def test_kaputtes_json_und_absturz(tmp_path, caplog):
    app = bau(tmp_path, module=("kalender",))

    async def bumm(_):
        raise RuntimeError(" ".join(["geheimer", "Mailtext"]))

    app.router.add_get("/bumm", bumm)
    with Auf(app) as a:
        assert a.lauf(a.anfrage("POST", "/kalender", "json-00001", data=b"{"))[0] == 400
        assert a.get("/bumm")[0] == 500
    assert "geheimer Mailtext" not in caplog.text
