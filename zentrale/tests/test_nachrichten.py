import asyncio
import io

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from PIL import Image

import app as zentrale
from conftest import SCHLUESSEL, Auf

RAUM = "!abc:beispiel.local"


@pytest.fixture
def gw(tmp_path):
    ruf = {"gesendet": {}, "gelesen": [], "status": 200, "version": 7}

    @web.middleware
    async def wache(request, handler):
        if request.headers.get("Authorization") != "Bearer geheim":
            return web.json_response({"error": "no access"}, status=401)
        if ruf["status"] != 200:
            return web.json_response({"error": "x"}, status=ruf["status"])
        return await handler(request)

    async def rooms(_):
        return web.json_response({"version": 7, "rooms": [
            {"id": RAUM, "name": "نرگس", "service": "telegram", "preview": "سلام", "ts": 1798012800000, "unread": 2},
            {"id": "!b:beispiel.local", "name": "", "service": "telegram", "preview": "🖼 photo", "ts": 0, "unread": 0, "archived": True}]})

    async def messages(r):
        assert r.match_info["room"] == RAUM
        ruf["vor"] = r.query.get("before")
        return web.json_response({"before": "t2", "messages": [
            {"id": "$1", "ts": 1798012800000, "from": "Narges", "own": False, "kind": "text", "body": "سلام خوبی؟"},
            {"id": "$2", "ts": 1798012860000, "from": "me", "own": True, "kind": "voice", "body": "Voice message.m4a", "media": "$2", "length_ms": 65000},
            {"id": "$3", "ts": 1798012870000, "from": "Narges", "own": False, "kind": "image", "body": "IMG_1.jpg", "media": "$3"}]})

    async def send(r):
        d = await r.json()
        ruf["gesendet"][d["txn"]] = d["body"]
        return web.json_response({"id": "$neu"})

    async def read(r):
        ruf["gelesen"].append((await r.json())["event"])
        return web.json_response({"ok": True})

    async def media(r):
        b = io.BytesIO()
        Image.new("RGBA", (3000, 1500), (255, 0, 0, 128)).save(b, "PNG")
        return web.Response(body=b.getvalue() if r.match_info["event"] == "$3" else b"kaputt", content_type="image/png")

    async def wait(r):
        ruf["wait"] = dict(r.query)
        return web.json_response({"version": ruf["version"], "changed": False})

    g = web.Application(middlewares=[wache])
    g.router.add_get("/v1/rooms", rooms)
    g.router.add_get("/v1/rooms/{room}/messages", messages)
    g.router.add_post("/v1/rooms/{room}/send", send)
    g.router.add_post("/v1/rooms/{room}/read", read)
    g.router.add_get("/v1/media/{room}/{event}", media)
    g.router.add_get("/v1/wait", wait)

    def baue(**mehr):
        o = {"schluessel": SCHLUESSEL, "nachrichten_schluessel": "geheim", **mehr}
        a = Auf(None)
        a.schleife = asyncio.new_event_loop()
        srv = TestServer(g)
        a.lauf(srv.start_server())
        o.setdefault("nachrichten_adresse", str(srv.make_url("/")))
        a.app = zentrale.baue_app(o, tmp_path, ("nachrichten",))
        a.client = a.lauf(a._start())
        a.gw = srv
        return a

    ruf["baue"] = baue
    return ruf


def test_liste_und_verlauf(gw):
    a = gw["baue"]()
    s, o = a.get("/nachrichten")
    assert s == 200 and o["version"] == 7
    assert o["chats"][0]["name"] == "نرگس" and o["chats"][0]["neu"] == 2 and len(o["chats"][0]["zeit"]) == 16
    assert o["chats"][1]["name"] == "Ohne Namen" and o["chats"][1]["zeile"] == "Bild" and o["chats"][1]["archiv"]
    s, o = a.get(f"/nachrichten/chat?id=%21abc%3Abeispiel.local&vor=t1")
    assert s == 200 and o["vor"] == "t2" and gw["vor"] == "t1"
    text, sprache, bild = o["nachrichten"]
    assert text["rtl"] and text["von"] == "Narges" and not text["ich"]
    assert sprache["ich"] and sprache["von"] == "" and sprache["art"] == "sprache" and sprache["dauer"] == "1:05" and sprache["text"] == ""
    assert bild["art"] == "bild" and bild["text"] == ""
    assert a.get("/nachrichten/chat?id=../geheim")[0] == 400


def test_senden_lesen_bild(gw):
    a = gw["baue"]()
    persisch = "می‌خوام فردا ببینمت"
    d = {"id": RAUM, "text": persisch}
    assert a.post("/nachrichten/senden", d, kennung="kennung-1234")[1]["id"] == "$neu"
    assert gw["gesendet"] == {"kennung-1234": persisch}  # Halbabstand bleibt
    assert a.post("/nachrichten/senden", {"id": RAUM, "text": "  "}, kennung="kennung-1235")[0] == 400
    assert a.post("/nachrichten/gelesen", {"id": RAUM, "nachricht": "$1"}, kennung="kennung-1236")[0] == 200 and gw["gelesen"] == ["$1"]
    s, roh = a.get("/nachrichten/bild?id=%21abc%3Abeispiel.local&nachricht=%243")
    b = Image.open(io.BytesIO(roh))
    assert s == 200 and b.size == (1000, 500) and b.mode == "L"
    assert a.get("/nachrichten/bild?id=%21abc%3Abeispiel.local&nachricht=%244")[0] == 422


def test_warten_und_fehler(gw):
    a = gw["baue"]()
    assert a.get("/nachrichten/warten?seit=7")[1] == {"version": 7, "neues": False}
    gw["version"] = 1  # Neustart des Servers
    assert a.get("/nachrichten/warten?seit=7")[1] == {"version": 1, "neues": True}
    gw["status"] = 500
    assert a.get("/nachrichten")[0] == 502
    assert a.post("/nachrichten/senden", {"id": RAUM, "text": "x"}, kennung="kennung-2222")[0] == 502
    gw["status"] = 200
    assert a.post("/nachrichten/senden", {"id": RAUM, "text": "x"}, kennung="kennung-2222")[0] == 200


@pytest.mark.parametrize("mehr, einrichten", [({"nachrichten_schluessel": "falsch"}, None), ({"nachrichten_adresse": ""}, True)])
def test_nicht_eingerichtet(gw, mehr, einrichten):
    s, o = gw["baue"](**mehr).get("/nachrichten")
    assert s == 409 and o.get("einrichten") == einrichten
