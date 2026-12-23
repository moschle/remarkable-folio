import asyncio
from datetime import date, timedelta

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

import app as zentrale
import kalender
from conftest import SCHLUESSEL, Auf

OPT = {"schluessel": SCHLUESSEL, "kalender_vorrat": False, "kalender": ["calendar.privat=Privat", "calendar.uni=Uni"]}


@pytest.fixture
def ha(monkeypatch, tmp_path):
    monkeypatch.setattr(kalender.Vorrat, "PAUSE", 0)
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


def test_monat_aus_dem_vorrat(ha, monkeypatch):
    a, termine, _, aus = ha
    gefragt, echt = [], kalender.ha

    async def zaehle(methode, pfad, *x, **kw):
        gefragt.append((pfad, kw["params"]["start"][:7]))
        return await echt(methode, pfad, *x, **kw)
    monkeypatch.setattr(kalender, "ha", zaehle)
    termine["calendar.privat"] = [{"summary": "Reise", "start": {"date": "2026-12-28"}, "end": {"date": "2027-01-08"}},
                              {"summary": "Alt", "start": {"date": "2026-11-02"}, "end": {"date": "2026-11-03"}}]
    pfad = "/kalender?von=2026-11-30&bis=2027-01-10"
    status, d = a.get(pfad)
    assert status == 200 and [t["titel"] for t in d["termine"]] == ["Reise"] and d["kalender"] == ["Privat", "Uni"]
    assert len(gefragt) == 6 and {m for _, m in gefragt} == {"2026-11", "2026-12", "2027-01"}
    aus.update({"calendar.privat", "calendar.uni"})       # gemerkt: geht auch, wenn Home Assistant gerade nicht antwortet
    assert a.get(pfad)[1]["termine"] == d["termine"] and len(gefragt) == 6
    assert a.get("/kalender?von=2027-03-29&bis=2027-05-09")[0] == 502


def test_suche(monkeypatch, tmp_path):
    tag = lambda n: (date.today() + timedelta(days=n)).isoformat()
    alle = [{"summary": t, "location": o, "start": {"date": tag(n)}, "end": {"date": tag(n + 1)}}
            for t, o, n in (("Zahnarzt", "", -30), ("Zahnarzt", "", -3), ("Kino", "", 1), ("Treffen", "beim Zahnarzt", 5), ("Zahnarzt", "", 90))]
    gefragt = []

    async def ha(methode, pfad, frist=15, params=None, **_):
        gefragt.append((pfad, params["start"][:7]))
        if pfad.endswith("uni"):
            raise TimeoutError
        return [e for e in alle if params["start"][:10] <= e["start"]["date"] < params["end"][:10]]

    monkeypatch.setattr(kalender, "ha", ha)
    v = kalender.Vorrat(kalender.kalender_liste(OPT), tmp_path / "v.json")
    v.PAUSE = 0
    assert v.fehlt() == 50 and v.suche(["zahn"]) == []
    asyncio.run(v.runde())
    assert len(gefragt) == 50 and gefragt[0][1] == tag(0)[:7]
    assert [t["von"] for t in v.suche(["zahn"])] == [tag(n) for n in (5, 90, -3, -30)]
    assert [t["titel"] for t in v.suche(["zahn", "treff"])] == ["Treffen"]
    neu = kalender.Vorrat(v.kalender, tmp_path / "v.json")      # übersteht einen Neustart, holt nur Fehlendes nach
    assert neu.fehlt() == 25 and len(neu.suche(["zahn"])) == 4 and {e for e, _, _ in neu.faellig()} == {"calendar.uni"}
    neu.veraltet("calendar.privat", tag(0), tag(0))
    assert ("calendar.privat", "Privat", tag(0)[:7]) in set(neu.faellig())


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
