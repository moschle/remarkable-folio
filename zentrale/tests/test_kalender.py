import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

import app as zentrale
from conftest import SCHLUESSEL, Auf

OPT = {"schluessel": SCHLUESSEL, "kalender": ["calendar.privat=Privat", "calendar.uni=Uni"]}


@pytest.fixture
def ha(monkeypatch, tmp_path):
    termine, angelegt, aus = {}, [], set()

    async def lesen(r):
        eid = r.match_info["eid"]
        assert r.headers["Authorization"] == "Bearer token" and r.query["start"].endswith("+01:00")
        if eid in aus:
            return web.Response(status=500)
        return web.json_response(termine.get(eid, []))

    async def anlegen(r):
        angelegt.append(await r.json())
        return web.json_response([])

    falsch = web.Application()
    falsch.router.add_get("/calendars/{eid}", lesen)
    falsch.router.add_post("/services/calendar/create_event", anlegen)
    with Auf(zentrale.baue_app(OPT, tmp_path, ("kalender",))) as a:
        server = TestServer(falsch)
        a.lauf(server.start_server())
        monkeypatch.setenv("FOLIO_HA_URL", str(server.make_url("")).rstrip("/"))
        monkeypatch.setenv("SUPERVISOR_TOKEN", "token")
        yield a, termine, angelegt, aus
        a.lauf(server.close())


def test_lesen(ha):
    a, termine, _, aus = ha
    zahnarzt = {"summary": "Zahnarzt", "start": {"dateTime": "2026-12-23T08:00:00Z"},
                "end": {"dateTime": "2026-12-23T09:00:00Z"}}
    termine["calendar.privat"] = [zahnarzt, {"summary": "Urlaub", "start": {"date": "2026-12-20"},
                                         "end": {"date": "2026-12-25"}},
                              {"start": {"date": "2026-12-23"}, "end": {"date": "2026-12-24"}}]
    termine["calendar.uni"] = [zahnarzt | {"location": "Praxis"}]
    status, d = a.get("/kalender?von=2026-12-23&bis=2026-12-24")
    assert status == 200 and d["fehler"] == [] and d["kalender"] == ["Privat", "Uni"]
    assert [(t["titel"], t["von"], t["bis"], t["ganz"]) for t in d["termine"]] == [
        ("Urlaub", "2026-12-20", "2026-12-24", True),
        ("(ohne Titel)", "2026-12-23", "2026-12-23", True),
        ("Zahnarzt", "2026-12-23T09:00", "2026-12-23T10:00", False)]
    assert d["termine"][2]["ort"] == "Praxis" and d["termine"][2]["kalender"] == "Privat"
    aus.add("calendar.uni")
    status, d = a.get("/kalender?von=2026-12-23&bis=2026-12-24")
    assert status == 200 and d["fehler"] == ["Uni"] and d["termine"]
    aus.update({"calendar.privat"})
    assert a.get("/kalender?von=2026-12-23")[0] == 502
    assert a.get("/kalender?von=morgen")[0] == 400
    assert a.get("/kalender?von=2026-12-23&bis=2026-12-01")[0] == 400


def test_anlegen(ha):
    a, _, angelegt, _ = ha
    ganz = {"titel": "Frei", "von": "2026-12-30", "bis": "2026-12-31", "ganz": True, "kalender": "Uni"}
    assert a.post("/kalender", ganz, "kalender-1") == (200, {"ok": True})
    assert a.post("/kalender", ganz, "kalender-1") == (200, {"ok": True})
    assert angelegt == [{"entity_id": "calendar.uni", "summary": "Frei",
                         "start_date": "2026-12-30", "end_date": "2027-01-01"}]
    zeit = {"titel": "Essen", "von": "2026-12-23T19:00", "bis": "2026-12-23T21:00", "ganz": False, "kalender": "Privat"}
    assert a.post("/kalender", zeit, "kalender-2")[0] == 200
    assert angelegt[1]["start_date_time"] == "2026-12-23T19:00:00+01:00"
    for nr, (aenderung, status) in enumerate([({"kalender": "Fremd"}, 400),
                                              ({"titel": " "}, 400), ({"bis": "2026-12-23T19:00"}, 400),
                                              ({"von": None}, 400)]):
        assert a.post("/kalender", zeit | aenderung, f"kalender-x{nr}")[0] == status
    assert len(angelegt) == 2
