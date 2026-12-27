from datetime import date, datetime, timezone

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

import app as zentrale
import caldav
import kalender
from conftest import SCHLUESSEL, Auf

OPT = {"schluessel": SCHLUESSEL, "kalender_vorrat": False, "kalender": ["calendar.privat=Privat"]}
EINER = """BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:eins\r\nSUMMARY:Zahnarzt\\, Kontrolle\r\nDTSTART;TZID=Europe/Berlin:20261228T093000\r\n\
DTEND;TZID=Europe/Berlin:20261228T100000\r\nATTENDEE;CN="A: B":mailto:a@example.org\r\nSEQUENCE:2\r\nBEGIN:VALARM\r\nACTION:DISPLAY\r\n\
DESCRIPTION:Erinnerung\r\nTRIGGER:-PT15M\r\nEND:VALARM\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"""
SERIE = "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:zwei\r\nSUMMARY:Chor\r\nDTSTART:20261228T180000Z\r\nDTEND:20261228T190000Z\r\nRRULE:FREQ=WEEKLY\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
GANZ = "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nUID:drei\r\nSUMMARY:Urlaub\r\nDTSTART;VALUE=DATE:20261229\r\nDTEND;VALUE=DATE:20261231\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"


def test_lesen_und_setzen():
    z, (erster,) = caldav.termine(EINER.replace("Kontrolle", "Kon\r\n trolle"))
    ev = erster[0]
    assert caldav.passt(ev, "zahnarzt, kontrolle", datetime(2026, 12, 28, 9, 30, tzinfo=caldav.BERLIN), False)
    assert not caldav.passt(ev, "Zahnarzt, Kontrolle", datetime(2026, 12, 28, 9, 0, tzinfo=caldav.BERLIN), False)
    neu = caldav.setze(ev, {"titel": "Zahnärztin; neu", "von": datetime(2026, 12, 29, 14, 0, tzinfo=caldav.BERLIN),
                            "bis": datetime(2026, 12, 29, 15, 0, tzinfo=caldav.BERLIN), "ganz": False, "ort": "Berlin", "notiz": "a\nb"},
                       datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc))
    assert "SUMMARY:Zahnärztin\\; neu" in neu and "DTSTART:20261229T130000Z" in neu and "DTEND:20261229T140000Z" in neu
    assert "SEQUENCE:3" in neu and "LOCATION:Berlin" in neu and "DESCRIPTION:a\\nb" in neu
    assert 'ATTENDEE;CN="A: B":mailto:a@example.org' in neu and "UID:eins" in neu
    assert neu[neu.index("BEGIN:VALARM"):neu.index("END:VALARM")].count("DESCRIPTION:Erinnerung") == 1
    assert sum(1 for s in neu if s.startswith("DTSTART")) == 1
    lang = caldav.falte("DESCRIPTION:" + "ä" * 100)
    assert all(len(t.encode()) <= 75 for t in lang.split("\r\n")) and "".join(lang.split("\r\n ")) == "DESCRIPTION:" + "ä" * 100


@pytest.fixture
def lage(monkeypatch, tmp_path):
    dateien = {"/dav/privat/eins.ics": ["e1", EINER], "/dav/privat/zwei.ics": ["e2", SERIE], "/dav/privat/drei.ics": ["e3", GANZ]}
    gesehen = []

    async def dav(r):
        gesehen.append((r.method, r.path))
        if r.headers.get("Authorization") != "Basic bmFtZTpwcm9iZQ==":  # name:probe
            return web.Response(status=401)
        if r.method == "PROPFIND" and r.headers.get("Depth") == "0":   # wie iCloud: erst der Benutzer, dann der Ort der Kalender
            if r.path == "/anfang/":
                return web.Response(status=207, content_type="application/xml", text='<d:multistatus xmlns:d="DAV:"><d:response><d:href>/anfang/</d:href>'
                                    '<d:propstat><d:prop><d:current-user-principal><d:href>/ich/</d:href></d:current-user-principal></d:prop></d:propstat></d:response></d:multistatus>')
            if r.path == "/ich/":
                return web.Response(status=207, content_type="application/xml", text='<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:response><d:href>/ich/</d:href>'
                                    '<d:propstat><d:prop><c:calendar-home-set><d:href>/dav</d:href></c:calendar-home-set></d:prop></d:propstat></d:response></d:multistatus>')
            return web.Response(status=207, content_type="application/xml", text='<d:multistatus xmlns:d="DAV:"><d:response><d:href>/dav/</d:href><d:propstat><d:prop/></d:propstat></d:response></d:multistatus>')
        if r.method == "PROPFIND":
            return web.Response(status=207, content_type="application/xml", text='<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
                                '<d:response><d:href>/dav/</d:href><d:propstat><d:prop><d:resourcetype><d:collection/></d:resourcetype></d:prop></d:propstat></d:response>'
                                '<d:response><d:href>/dav/privat/</d:href><d:propstat><d:prop><d:displayname>Privat</d:displayname><d:resourcetype><d:collection/><c:calendar/></d:resourcetype></d:prop></d:propstat></d:response>'
                                '<d:response><d:href>/dav/fremd/</d:href><d:propstat><d:prop><d:displayname>Fremd</d:displayname><d:resourcetype><d:collection/><c:calendar/></d:resourcetype></d:prop></d:propstat></d:response>'
                                '</d:multistatus>')
        if r.method == "REPORT":
            teile = "".join(f'<d:response><d:href>{p}</d:href><d:propstat><d:prop><d:getetag>{e}</d:getetag><c:calendar-data>{t}</c:calendar-data></d:prop></d:propstat></d:response>'
                            for p, (e, t) in dateien.items() if p.startswith(r.path))
            return web.Response(status=207, content_type="application/xml", text=f'<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">{teile}</d:multistatus>')
        if r.path not in dateien or r.headers.get("If-Match") != dateien[r.path][0]:
            return web.Response(status=412)
        if r.method == "DELETE":
            del dateien[r.path]
            return web.Response(status=204)
        dateien[r.path] = ["neu", (await r.read()).decode()]
        return web.Response(status=204)

    falsch = web.Application()

    async def ha(r):
        gesehen.append(("HA", (await r.json())["entity_id"]))
        return web.json_response([])
    falsch.router.add_post("/services/homeassistant/update_entity", ha)
    falsch.router.add_route("*", "/{rest:.*}", dav)
    with Auf(zentrale.baue_app(OPT, tmp_path, ("kalender",))) as a:
        server = TestServer(falsch)
        a.lauf(server.start_server())
        monkeypatch.setenv("FOLIO_HA_URL", str(server.make_url("")).rstrip("/"))
        zugang = [(str(server.make_url("/dav/")), "name", "probe")]
        monkeypatch.setattr(caldav, "zugang", lambda _: zugang[0])
        yield a, dateien, gesehen, zugang
        a.lauf(server.close())


def test_loeschen(lage):
    a, dateien, gesehen, zugang = lage
    t = {"kalender": "Privat", "titel": "Zahnarzt, Kontrolle", "von": "2026-12-28T09:30", "bis": "2026-12-28T10:00", "ganz": False}
    assert a.post("/kalender/loeschen", t | {"kalender": "Fremd"}, kennung="k1-0000000000000")[0] == 400
    assert a.post("/kalender/loeschen", t | {"titel": "Chor", "von": "2026-12-28T19:00", "bis": "2026-12-28T20:00"}, kennung="k2-0000000000000") == \
        (422, {"fehler": "Serientermine lassen sich hier nicht ändern oder löschen."})
    assert a.post("/kalender/loeschen", t | {"von": "2026-12-28T09:00"}, kennung="k3-0000000000000")[0] == 404
    assert len(dateien) == 3 and not any(p.startswith("/dav/fremd") for _, p in gesehen)
    assert a.post("/kalender/loeschen", t, kennung="k4-0000000000000") == (200, {"ok": True})
    assert sorted(dateien) == ["/dav/privat/drei.ics", "/dav/privat/zwei.ics"] and gesehen[-1] == ("HA", "calendar.privat")
    zugang[0] = None
    assert a.post("/kalender/loeschen", t, kennung="k5-0000000000000")[1].get("einrichten") is True


def test_aendern(lage):
    a, dateien, gesehen, zugang = lage
    zugang[0] = (zugang[0][0].replace("/dav/", "/anfang/"), *zugang[0][1:])   # der Server nennt den Ort der Kalender selbst
    alt = {"kalender": "Privat", "titel": "Urlaub", "von": "2026-12-29", "bis": "2026-12-30", "ganz": True}
    neu = {"titel": "Urlaub am Meer", "von": "2026-12-30", "bis": "2027-01-02", "ganz": True, "ort": "Rügen"}
    assert a.post("/kalender/aendern", {"alt": alt, "neu": neu | {"bis": "2026-12-01"}}, kennung="a1-0000000000000")[0] == 400
    assert a.post("/kalender/aendern", {"alt": alt, "neu": neu}, kennung="a2-0000000000000") == (200, {"ok": True})
    etag, ics = dateien["/dav/privat/drei.ics"]
    assert etag == "neu" and "SUMMARY:Urlaub am Meer\r\n" in ics and "DTSTART;VALUE=DATE:20261230\r\n" in ics
    assert "DTEND;VALUE=DATE:20270103\r\n" in ics and "LOCATION:Rügen\r\n" in ics and "UID:drei\r\n" in ics and ics.count("DTSTART") == 1
    # inzwischen woanders geändert: der Server lehnt ab, nichts wird überschrieben
    dateien["/dav/privat/eins.ics"][0] = "anders"
    t = {"kalender": "Privat", "titel": "Zahnarzt, Kontrolle", "von": "2026-12-28T09:30", "bis": "2026-12-28T10:00"}
    assert a.post("/kalender/loeschen", t, kennung="a3-0000000000000")[0] == 200   # der ETag stammt aus derselben Abfrage
    assert "/dav/privat/eins.ics" not in dateien
