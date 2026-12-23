import asyncio
import base64
import json
import sqlite3
from datetime import datetime
from io import BytesIO

import pytest
from aiohttp import web
from reportlab.pdfgen import canvas
from rmscene import simple_text_document, write_blocks

import app as zentrale
import claude_
import rm
from conftest import SCHLUESSEL, Auf
from fachtexte import Fachtexte, MemPalace

TEXT = "Der erste Satz ist gut. Der zweite Satz ist falsch.\nEnde ist falsch."


def seite(text):
    f = BytesIO()
    write_blocks(f, simple_text_document(text))
    return base64.b64encode(f.getvalue()).decode()


DOK = {"id": "d1", "name": "Aufsatz", "seiten": [{"id": "s1", "rm": seite(TEXT)}, {"id": "s2", "rm": seite("Zwei.")}]}


def denken(s="sig"):
    return {"type": "thinking", "thinking": "", "signature": s}


def sagt(t):
    return {"type": "text", "text": t}


def ruft(name, kennung="toolu_1", **eingabe):
    return {"type": "tool_use", "id": kennung, "name": name, "input": eingabe}


class Attrappe:
    """Messages-API als SSE; antworten = Liste aus (stop_reason, [Blöcke]), Statuszahl oder "haengt"/"reisst"."""

    def __init__(self):
        self.antworten, self.anfragen, self.koepfe = [], [], []

    async def handler(self, request):
        self.anfragen.append(await request.json())
        self.koepfe.append(request.headers)
        a = self.antworten.pop(0)
        if isinstance(a, int):
            return web.json_response({"type": "error", "error": {"type": "x", "message": "nein"}}, status=a,
                                     headers={"x-should-retry": "false"})
        r = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        await r.prepare(request)

        async def ev(typ, **d):
            await r.write(f"event: {typ}\ndata: {json.dumps({'type': typ, **d})}\n\n".encode())

        grund, bloecke = a if isinstance(a, tuple) else (a, [sagt("halb")])
        usage = {"input_tokens": 10, "output_tokens": 1, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
        await ev("message_start", message={"id": "msg_1", "type": "message", "role": "assistant", "content": [],
                                           "model": "claude-opus-5-6", "stop_reason": None, "stop_sequence": None,
                                           "usage": usage})
        for i, b in enumerate(bloecke):
            leer = {"text": {"text": ""}, "thinking": {"signature": ""}, "tool_use": {"input": {}}}.get(b["type"], {})
            await ev("content_block_start", index=i, content_block={**b, **leer})
            if b["type"] == "text":
                for teil in (b["text"][:3], b["text"][3:]):
                    await ev("content_block_delta", index=i, delta={"type": "text_delta", "text": teil})
            elif b["type"] == "thinking":
                await ev("content_block_delta", index=i, delta={"type": "signature_delta", "signature": b["signature"]})
            elif b["type"] == "tool_use":
                await ev("content_block_delta", index=i,
                         delta={"type": "input_json_delta", "partial_json": json.dumps(b["input"])})
            if grund == "haengt":
                await asyncio.sleep(30)
            if grund == "reisst":
                request.transport.close()
                return r
            await ev("content_block_stop", index=i)
        await ev("message_delta", delta={"stop_reason": grund, "stop_sequence": None}, usage={"output_tokens": 9})
        await ev("message_stop")
        return r


class Umgebung:
    def __init__(self, tmp_path):
        self.tmp, self.api, self.nr = tmp_path, Attrappe(), 0

    def baue(self, **mehr):
        opt = {"schluessel": SCHLUESSEL, "claude_schluessel": "sk-test", "claude_von": 0, "claude_bis": 24,
               "claude_adresse": self.adresse, **mehr}
        return Auf(zentrale.baue_app(opt, self.tmp / "daten", module=("claude_", "lexikon")))


@pytest.fixture
def u(tmp_path, monkeypatch):
    """Attrappe läuft in eigenem Thread, weil Auf die Schleife nur stoßweise laufen lässt."""
    import threading
    monkeypatch.setenv("FOLIO_SHARE", str(tmp_path / "share"))
    for v in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.delenv(v, raising=False)
    umg = Umgebung(tmp_path)
    schleife = asyncio.new_event_loop()

    async def start():
        a = web.Application()
        a.router.add_post("/v1/messages", umg.api.handler)
        umg.laeufer = web.AppRunner(a, shutdown_timeout=0.1)
        await umg.laeufer.setup()
        ort = web.TCPSite(umg.laeufer, "127.0.0.1", 0)
        await ort.start()
        umg.adresse = f"http://127.0.0.1:{ort._server.sockets[0].getsockname()[1]}"

    schleife.run_until_complete(start())
    t = threading.Thread(target=schleife.run_forever, daemon=True)
    t.start()
    yield umg
    asyncio.run_coroutine_threadsafe(umg.laeufer.cleanup(), schleife).result(5)
    schleife.call_soon_threadsafe(schleife.stop)
    t.join(5)


class Gespraech:
    def __init__(self, a):
        self.a, self.nr = a, 0

    def post(self, pfad, **d):
        self.nr += 1
        return self.a.post(pfad, d, kennung=f"kennung-{id(self)}-{self.nr}")

    def frage(self, text="Frage?", dokument=None, warten=True):
        s, d = self.post("/claude/frage", text=text, dokument=dokument)
        assert s == 202, d
        return self.fertig() if warten else None

    def fertig(self):
        async def w():
            for _ in range(400):
                _, d, _ = await self.a.anfrage("GET", "/claude")
                if not d["denkt"]:
                    return d
                await asyncio.sleep(0.02)
            raise AssertionError("denkt noch")
        return self.a.lauf(w())


def test_antwort_und_anfrageform(u):
    u.api.antworten = [("end_turn", [denken("s1"), sagt("**Knapp** gesagt.")]), ("end_turn", [denken("s2"), sagt("Ja.")])]
    with u.baue() as a:
        g = Gespraech(a)
        d = g.frage("Stimmt das?", DOK)
        assert d["verlauf"] == [{"wer": "ich", "text": "Stimmt das?", "rtl": False},
                                {"wer": "claude", "text": "Knapp gesagt.", "rtl": False}]
        g.frage("Und jetzt?", DOK)
    eins, zwei = u.api.anfragen
    assert eins["model"] == "claude-opus-5-6" and eins["thinking"] == {"type": "adaptive"} and eins["stream"]
    assert eins["fallbacks"] == "default" and eins["output_config"] == {"effort": "medium"}
    assert "server-side-fallback-2026-07-01" in u.api.koepfe[0]["anthropic-beta"]
    assert u.api.koepfe[0]["Authorization"] == "Bearer sk-test"
    assert [t["name"] for t in eins["tools"]] == ["aenderung_vorschlagen", "seiten_lesen", "seite_ansehen", "dokument_suchen"]
    assert TEXT in eins["messages"][0]["content"][0]["text"]
    # Nur angehängt, Denkblock unverändert, unveränderte Seiten nicht noch einmal
    assert zwei["messages"][:1] == eins["messages"] and zwei["system"] == eins["system"]
    assert zwei["messages"][1]["content"] == [denken("s1"), sagt("**Knapp** gesagt.")]
    assert "Unverändert." in zwei["messages"][2]["content"][0]["text"] and TEXT not in zwei["messages"][2]["content"][0]["text"]


def test_langes_dokument_seiten_auf_abruf(u):
    lang = {"id": "d2", "name": "Buch", "seiten": [{"id": f"s{n}", "rm": seite(f"Kapitel {n}. " + f"Wort{n} " * 1500)}
                                                   for n in range(1, 6)]}
    u.api.antworten = [("tool_use", [ruft("seiten_lesen", "t1", seiten="2-3, 99"), ruft("seiten_lesen", "t2", seiten="99")]),
                       ("end_turn", [sagt("Gelesen.")]), ("end_turn", [sagt("Ja.")])]
    with u.baue() as a:
        g = Gespraech(a)
        g.frage("Was steht in Kapitel 2?", lang)
        g.frage("Und?", lang)
    eins, zwei, drei = u.api.anfragen
    t = eins["messages"][0]["content"][0]["text"]
    assert "Kapitel 5." in t and len(t) < 2000
    gut, schlecht = zwei["messages"][-1]["content"]
    assert gut["content"].count("Wort2") == 1500 and "Wort3" in gut["content"] and "Wort4" not in gut["content"]
    assert schlecht["is_error"] and "1 bis 5" in schlecht["content"]
    assert "Unverändert." in drei["messages"][-1]["content"][0]["text"]


def test_nach_langer_pause_gekuerzt(u):
    u.api.antworten = [("end_turn", [denken(), sagt("Erste Antwort.")]), ("end_turn", [sagt("Zweite.")]), ("end_turn", [sagt("x")])]
    gross = {"id": "d3", "name": "Text", "seiten": [{"id": "s1", "rm": seite("Wort " * 5500)}]}
    with u.baue() as a:
        g = Gespraech(a)
        g.frage("Eins", gross)
        g.frage("Zwei", gross)
        assert len(u.api.anfragen[1]["messages"]) == 3
    datei = u.tmp / "daten/claude.json"
    z = json.loads(datei.read_text())
    datei.write_text(json.dumps(z | {"zuletzt": z["zuletzt"] - 4000}))
    with u.baue() as a:
        d = Gespraech(a).frage("Drei", gross)
    m = u.api.anfragen[2]["messages"]
    t = m[0]["content"][0]["text"]
    assert len(m) == 1 and "Du: Erste Antwort." in t and "Nutzer: Zwei" in t and t.count("Wort ") > 5000
    assert len(d["verlauf"]) == 6  # für den Nutzer bleibt alles stehen


def test_vorschlag_annehmen_und_ablehnen(u):
    u.api.antworten = [
        ("tool_use", [denken(), ruft("aenderung_vorschlagen", "t1", alt="ist falsch", neu="stimmt nicht"),
                      ruft("aenderung_vorschlagen", "t2", alt="gibt es nicht", neu="x")]),
        ("tool_use", [ruft("aenderung_vorschlagen", "t3", alt="zweite Satz ist falsch", neu="zweite Satz stimmt nicht"),
                      ruft("aenderung_vorschlagen", "t4", alt="Zwei.", neu="Zwo.")]),
        ("end_turn", [sagt("Zwei Vorschläge.")]), ("end_turn", [sagt("Gut.")])]
    with u.baue() as a:
        g = Gespraech(a)
        d = g.frage("Korrigiere", DOK)
        erg = u.api.anfragen[1]["messages"][-1]["content"]
        assert [e["tool_use_id"] for e in erg] == ["t1", "t2"] and all(e["is_error"] for e in erg)
        assert "2-mal" in erg[0]["content"]
        x, y = [e["aenderung"] for e in d["verlauf"] if "aenderung" in e]
        assert x["stand"] == "offen" and x["seite"] == "s1" and y["seite"] == "s2"
        assert g.post("/claude/uebernehmen", aenderung=x["id"], seite={"id": "s1", "rm": seite("anders")})[0] == 409
        assert g.post("/claude/uebernehmen", aenderung=x["id"], seite={"id": "s1", "rm": "%%"})[0] == 400
        # Probe: die neue Seite kommt, der Vorschlag bleibt offen, bis das Gerät geschrieben hat
        s, r = g.post("/claude/uebernehmen", aenderung=x["id"], seite=DOK["seiten"][0], probe=True)
        assert s == 200 and [e["aenderung"]["stand"] for e in g.a.get("/claude")[1]["verlauf"] if "aenderung" in e][0] == "offen"
        assert g.post("/claude/uebernommen", aenderung=x["id"])[0] == 200
        assert [e["aenderung"]["stand"] for e in g.a.get("/claude")[1]["verlauf"] if "aenderung" in e][0] == "ja"
        assert rm.text(base64.b64decode(r["rm"])) == TEXT.replace("zweite Satz ist falsch", "zweite Satz stimmt nicht")
        assert g.post("/claude/ablehnen", aenderung=y["id"])[0] == 200
        assert g.post("/claude/uebernehmen", aenderung=y["id"], seite=DOK["seiten"][1])[0] == 409
        assert g.post("/claude/ablehnen", aenderung="weg")[0] == 404
        g.frage("Weiter", {**DOK, "seiten": [{"id": "s1", "rm": r["rm"]}, DOK["seiten"][1]]})
        t = u.api.anfragen[-1]["messages"][-1]["content"][0]["text"]
        assert "angenommen" in t and "abgelehnt" in t and "stimmt nicht" in t and 'nr="2"' not in t


@pytest.mark.parametrize("grund,satz", [
    (("refusal", [sagt("Teil")]), "Sicherheitsprüfung"), (401, "Schlüssel"), (429, "ausgelastet"), (400, "abgelehnt"),
    (529, "Fehler"), (("max_tokens", [denken()]), "zu lang"), ("reisst", "erreichbar|abgebrochen")])
def test_abbrueche_kommen_nicht_in_den_verlauf(u, grund, satz):
    import re
    u.api.antworten = [grund, ("end_turn", [sagt("Nun ja.")])]
    with u.baue() as a:
        g = Gespraech(a)
        d = g.frage("Eins", DOK)
        assert re.search(satz, d["verlauf"][-1]["text"]) and len(d["verlauf"]) == 2
        g.frage("Zwei", DOK)
        m = u.api.anfragen[-1]["messages"]
        assert len(m) == 1 and TEXT in m[0]["content"][0]["text"]


def test_verweigerung_fuehrt_kein_werkzeug_aus(u):
    u.api.antworten = [("refusal", [ruft("aenderung_vorschlagen", alt="erste", neu="x")])]
    with u.baue() as a:
        d = Gespraech(a).frage("Eins", DOK)
        assert not any("aenderung" in e for e in d["verlauf"])


def test_schema_fehler_einmal_wiederholt(u):
    u.api.antworten = [("schema_enforcement_failed", []), ("end_turn", [sagt("Da.")]),
                       ("schema_enforcement_failed", []), ("schema_enforcement_failed", [])]
    with u.baue() as a:
        g = Gespraech(a)
        assert g.frage()["verlauf"][-1]["text"] == "Da."
        assert "fehlerhaft" in g.frage()["verlauf"][-1]["text"]


def test_abgeschnittener_text_bleibt(u):
    u.api.antworten = [("max_tokens", [denken(), sagt("Halber Satz")]), ("end_turn", [sagt("Rest.")])]
    with u.baue() as a:
        g = Gespraech(a)
        assert "Hier abgebrochen" in g.frage()["verlauf"][-1]["text"]
        g.frage("Weiter")
        assert u.api.anfragen[-1]["messages"][1]["content"] == [sagt("Halber Satz")]


def test_modellwechsel_mitten_in_der_antwort(u):
    wechsel = {"type": "fallback", "from": {"model": "claude-opus-5-6"}, "to": {"model": "claude-opus-4-8"},
               "trigger": {"type": "refusal", "category": "cyber"}}
    u.api.antworten = [
        ("tool_use", [denken("alt"), sagt("Anfang"), ruft("aenderung_vorschlagen", "weg", alt="erste", neu="y"), wechsel,
                      denken("neu"), ruft("aenderung_vorschlagen", "da", alt="erste", neu="dritte")]),
        ("end_turn", [sagt("Fertig.")])]
    with u.baue() as a:
        d = Gespraech(a).frage("Los", DOK)
    assert [e["aenderung"]["neu"] for e in d["verlauf"] if "aenderung" in e] == ["dritte"]
    antwort, ergebnis = u.api.anfragen[1]["messages"][1:]
    assert [b["type"] for b in antwort["content"]] == ["text", "fallback", "thinking", "tool_use"]
    assert antwort["content"][1]["from"] == {"model": "claude-opus-5-6"}
    assert [e["tool_use_id"] for e in ergebnis["content"]] == ["da"]


def test_nur_eine_antwort_neustart_und_neu(u):
    u.api.antworten = ["haengt", "haengt"]
    with u.baue() as a:
        g = Gespraech(a)
        g.frage("Eins", warten=False)
        assert g.post("/claude/frage", text="Zwei")[0] == 409
        assert a.get("/claude")[1]["denkt"]
        assert g.post("/claude/neu")[0] == 200
        assert a.get("/claude")[1]["verlauf"] == [] and not a.get("/claude")[1]["denkt"]
        g.frage("Drei", warten=False)
    assert len(list((u.tmp / "daten/claude-archiv").glob("*.json"))) == 1
    with u.baue() as a:
        d = a.get("/claude")[1]
        assert not d["denkt"] and "Neustart" in d["verlauf"][-1]["text"] and d["verlauf"][0]["text"] == "Drei"
        u.api.antworten = [("end_turn", [sagt("Hallo.")])]
        assert Gespraech(a).frage("Vier")["verlauf"][-1]["text"] == "Hallo."


def test_fruehere_gespraeche(u):
    u.api.antworten = [("end_turn", [sagt("Das Gilgamesch-Epos.")]), ("end_turn", [sagt("Ja.")]), ("end_turn", [sagt("Wieder da.")])]
    with u.baue() as a:
        g = Gespraech(a)
        archiv = lambda w="": a.get("/claude/archiv" + (f"?suche={w}" if w else ""))[1]["gespraeche"]
        g.frage("Was ist das älteste Epos?")
        g.post("/claude/neu")
        g.frage("Regnet es?")
        assert [(x["titel"], x["zeile"]) for x in archiv()] == [("Was ist das älteste Epos?", "Das Gilgamesch-Epos.")]
        assert len(archiv("gilga")) == 1 and not archiv("nix")
        gid = archiv()[0]["id"]
        assert g.post("/claude/weglegen", id=gid)[0] == 200
        assert archiv() == [] and g.post("/claude/oeffnen", id=gid)[0] == 404
        assert g.post("/claude/weglegen", id=gid, zurueck=True)[0] == 200
        assert g.post("/claude/oeffnen", id=gid)[0] == 200
        assert [e["text"] for e in a.get("/claude")[1]["verlauf"]] == ["Was ist das älteste Epos?", "Das Gilgamesch-Epos."]
        assert [x["titel"] for x in archiv()] == ["Regnet es?"]
        g.frage("Und jetzt?")
        assert "Gilgamesch" in str(u.api.anfragen[-1]["messages"][0])
        assert g.post("/claude/oeffnen", id="../claude")[0] == 400


def test_zeit(u, monkeypatch):
    uhr = [datetime(2026, 12, 23, 9, 0, tzinfo=claude_.BERLIN).timestamp()]
    monkeypatch.setattr(claude_.Claude, "jetzt", lambda self: datetime.fromtimestamp(uhr[0], claude_.BERLIN))
    u.api.antworten = [("end_turn", [sagt("x")])] * 9
    with u.baue(claude_von=8, claude_bis=20, claude_minuten=12) as a:
        g = Gespraech(a)
        assert a.get("/claude")[1]["frei"] == 12
        g.frage()
        uhr[0] += 120
        assert g.frage()["frei"] == 10
        uhr[0] += 7200
        assert g.frage()["frei"] == 5
        uhr[0] += 3600
        s, d = g.post("/claude/frage", text="?")
        assert s == 403 and "aufgebraucht" in d["fehler"] and a.get("/claude")[1]["zu"]
        uhr[0] = datetime(2026, 12, 24, 7, 59, tzinfo=claude_.BERLIN).timestamp()
        s, d = g.post("/claude/frage", text="?")
        assert s == 403 and "von 8 bis 20" in d["fehler"]
        uhr[0] += 120
        assert a.get("/claude")[1] | {"verlauf": 0} == {"verlauf": 0, "denkt": False, "frei": 12, "zu": False, "von": 8}
        assert g.frage()["frei"] == 12


def test_nicht_eingerichtet(u):
    with u.baue(claude_schluessel="") as a:
        s, d = a.get("/claude")
        assert s == 409 and d["einrichten"]
        assert a.get("/bereiche")[1]["claude"] is False
        assert Gespraech(a).post("/claude/frage", text="x")[0] == 409


def pdf(pfad, *seiten):
    c = canvas.Canvas(str(pfad))
    for s in seiten:
        for i, z in enumerate(s.split("\n")):
            c.drawString(50, 800 - 20 * i, z)
        c.showPage()
    c.save()


def test_fachtexte(tmp_path, u):
    ordner, geheim = tmp_path / "share/fachtexte", tmp_path / "share/verwaltung-eingang"
    ordner.mkdir(parents=True)
    geheim.mkdir()
    (geheim / "bescheid.txt").write_text("Bescheid über Dialyse und Geheimnis")
    (ordner / "link.txt").symlink_to(geheim / "bescheid.txt")
    (ordner / "ordnerlink").symlink_to(geheim)
    pdf(ordner / "Avicenna Kanon.pdf", "Einleitung", "Die Pulslehre behandelt den Schlag-\nader als Zeichen.")
    (ordner / "kaputt.pdf").write_bytes(b"%PDF-1.4 nichts")
    (ordner / "Notiz.md").write_text("Humoralpathologie bei Galen")
    f = Fachtexte(ordner, tmp_path / "f.db")
    t = f.suchen("Was sagt er über Pulslehre?")
    assert "Titel: Avicenna Kanon" in t and "PDF-Seite 2" in t and "Schlagader" in t
    assert "Abschnitt 1" in f.suchen("humoralpathologie")
    assert "Keine Treffer in 3" in f.suchen("Geheimnis Dialyse")
    (ordner / "Notiz.md").unlink()
    assert "Keine Treffer" in f.suchen('Galen" OR *')
    u.api.antworten = [("tool_use", [ruft("fachtexte_suchen", frage="Pulslehre")]), ("end_turn", [sagt("Dort.")])]
    with u.baue() as a:
        Gespraech(a).frage()
    assert "Avicenna Kanon" in u.api.anfragen[1]["messages"][-1]["content"][0]["content"]


def test_mempalace(tmp_path, u):
    c = sqlite3.connect(tmp_path / "auszug.db")
    c.execute("CREATE VIRTUAL TABLE texte USING fts5(text, bereich, quelle, tokenize='unicode61 remove_diacritics 2')")
    c.executemany("INSERT INTO texte VALUES(?,?,?)", [
        ("Gliederung der Dissertation besprochen", "ma / diss", "2026-02-03 Gliederung"), ("Einkauf", "kueche / x", "y")])
    c.commit()
    c.close()
    daten = (tmp_path / "auszug.db").read_bytes()
    u.api.antworten = [("tool_use", [ruft("mempalace_suchen", frage="Gliederung Dissertation")]), ("end_turn", [sagt("x")])]
    with u.baue() as a:
        assert a.lauf(a.anfrage("PUT", "/claude/mempalace", data=b"unsinn"))[0] == 422
        assert not (tmp_path / "daten/mempalace.db").exists()
        assert a.lauf(a.anfrage("PUT", "/claude/mempalace", data=daten))[0] == 200
        Gespraech(a).frage()
    assert "mempalace_suchen" in [t["name"] for t in u.api.anfragen[0]["tools"]]
    antwort = u.api.anfragen[1]["messages"][-1]["content"][0]["content"]
    assert antwort.startswith("Ort: ma / diss, 2026-02-03 Gliederung\nGliederung") and "Einkauf" not in antwort
    assert MemPalace(tmp_path / "daten/mempalace.db").suchen('Galen" OR *') == "Keine Treffer."




def test_lexikonartikel_als_material(u, monkeypatch):
    import lexikon

    async def artikel(self, aid):
        return {"id": aid, "titel": "Gabe", "quelle": "DWDS", "kapitel": [
            {"titel": "Etymologie", "absaetze": [{"art": "p", "text": "ahd. geba", "rtl": False}]}]}
    monkeypatch.setattr(lexikon.Lexikon, "artikel", artikel)
    u.api.antworten = [("tool_use", [ruft("aenderung_vorschlagen", alt="geba", neu="gebe")]), ("end_turn", [sagt("Nein.")])]
    with u.baue() as a:
        d = Gespraech(a).frage("Ändere das.", {"id": "lexikon:dwds:Gabe"})
    assert "ahd. geba" in u.api.anfragen[0]["messages"][0]["content"][0]["text"] and 'name="Gabe (DWDS)"' in str(u.api.anfragen[0])
    assert not any("aenderung" in e for e in d["verlauf"])
    assert "Lexikonartikel" in str(u.api.anfragen[1]["messages"][-1])


PDFID = "00000000-0000-4000-8000-000000000001"


def buch(zahl):
    f = BytesIO()
    c = canvas.Canvas(f, pagesize=(400, 600))
    for n in range(1, zahl + 1):
        for i in range(40):
            c.drawString(20, 580 - i * 14, f"Seite{n} Zeile {i} " + "wort " * 8)
        c.showPage()
    c.save()
    return f.getvalue()


def beschrieben():
    from rmscene import scene_items as si
    from rmscene import scene_stream as ss
    from rmscene.crdt_sequence import CrdtSequenceItem
    from rmscene.tagged_block_common import CrdtId
    ebene, bloecke = CrdtId(0, 11), list(simple_text_document(""))
    def dazu(art, nr, wert):
        return art(ebene, CrdtSequenceItem(CrdtId(1, nr), CrdtId(0, 0), CrdtId(0, 0), 0, wert))
    punkte = [si.Point(x=x, y=200 + x / 5, speed=0, direction=0, width=16, pressure=200) for x in range(-300, 300, 10)]
    bloecke += [dazu(ss.SceneGlyphItemBlock, 500, si.GlyphRange(0, 10, "wichtige Stelle", si.PenColor.YELLOW, [si.Rectangle(-200, 100, 300, 40)])),
                dazu(ss.SceneLineItemBlock, 501, si.Line(si.PenColor.BLACK, si.Pen.FINELINER_2, punkte, 2.0, 0))]
    f = BytesIO()
    write_blocks(f, bloecke)
    return base64.b64encode(f.getvalue()).decode()


def test_pdf(u):
    from PIL import Image
    stand = PDFID + "_1f-2a"
    dok = {"id": PDFID, "name": "Buch", "pdf": stand, "hier": 4,
           "blaetter": [{"pdf": n} for n in range(80)]}
    dok["blaetter"][1] = {"pdf": 1, "weg": True}
    dok["blaetter"][6]["rm"] = beschrieben()          # ohne die gelöschte: Seite 6
    u.api.antworten = [
        ("tool_use", [ruft("seite_ansehen", "t1", seiten="6"), ruft("dokument_suchen", "t2", worte="seite9 ZEILE"),
                      ruft("aenderung_vorschlagen", "t3", alt="Seite9", neu="x"), ruft("seiten_lesen", "t4", seiten="2")]),
        ("end_turn", [sagt("Gesehen.")]), ("end_turn", [sagt("Ja.")]), ("end_turn", [sagt("Umgeblättert.")])]
    with u.baue() as a:
        g = Gespraech(a)
        assert g.post("/claude/frage", text="?", dokument=dok)[0] == 409
        leg = lambda s, roh: a.lauf(a.anfrage("PUT", f"/claude/pdf?stand={s}", data=roh))[0]
        assert leg(stand, b"kein") == 422 and leg("../../x", buch(1)) == 422
        assert leg(stand, buch(80)) == 200 and a.get(f"/claude/pdf?stand={stand}")[1]["da"]
        g.frage("Was meint die Randnotiz?", dok)
        g.frage("Und?", dok)
        g.frage("Und hier?", dok | {"hier": 5})
    eins, zwei, drei, vier = u.api.anfragen
    t = eins["messages"][0]["content"][0]["text"]
    assert 'seiten="79"' in t and '<seite nr="4" offen="ja">\nSeite5 Zeile 0' in t and len(t) < 6000
    assert "[Vom Nutzer markiert: wichtige Stelle]" in t and "steht Handschrift" in t and "Seite20 " not in t
    sicht, fund, fest, zweite = zwei["messages"][-1]["content"]
    b = Image.open(BytesIO(base64.b64decode(sicht["content"][1]["source"]["data"])))
    assert sicht["content"][0]["text"] == "Seite 6:" and max(b.size) == 1568 and b.convert("L").getextrema()[0] < 60
    assert '<seite nr="8">' in fund["content"] and fund["content"].count("<seite") == 1
    assert fest["is_error"] and "Seite3 Zeile 39" in zweite["content"]
    # Bilder gehen nur einmal mit, Unverändertes nicht noch einmal; nach dem Umblättern kommt die neue Seite
    assert "image/jpeg" not in json.dumps(drei) and "[Bild, bei Bedarf" in json.dumps(drei, ensure_ascii=False)
    assert "Unverändert." in drei["messages"][-1]["content"][0]["text"]
    assert '<seite nr="5" offen="ja">' in vier["messages"][-1]["content"][0]["text"]


def test_handschrift_im_notizbuch(u):
    dok = {"id": "d9", "name": "Heft", "seiten": [{"id": "s1", "rm": beschrieben()}]}
    u.api.antworten = [("tool_use", [ruft("seite_ansehen", "t1", seiten="1")]), ("end_turn", [sagt("Da steht etwas.")])]
    with u.baue() as a:
        Gespraech(a).frage("Lies das", dok)
    assert "steht Handschrift" in u.api.anfragen[0]["messages"][0]["content"][0]["text"]
    assert u.api.anfragen[1]["messages"][-1]["content"][0]["content"][1]["type"] == "image"


def test_altes_gespraech_bekommt_neue_werkzeuge(u):
    u.api.antworten = [("end_turn", [sagt("Alt.")]), ("end_turn", [sagt("Neu.")])]
    with u.baue() as a:
        Gespraech(a).frage("Eins")
    datei = u.tmp / "daten/claude.json"
    z = json.loads(datei.read_text())
    datei.write_text(json.dumps(z | {"werkzeuge": z["werkzeuge"][:2]}))
    with u.baue() as a:
        Gespraech(a).frage("Zwei")
    zwei = u.api.anfragen[1]
    assert len(zwei["tools"]) == 4 and len(zwei["messages"]) == 1 and "Du: Alt." in zwei["messages"][0]["content"][0]["text"]
