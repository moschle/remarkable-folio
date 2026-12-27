import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timedelta

import pytest
from anki._backend import RustBackend
from anki.collection import Collection

import anki_
import app as zentrale
from conftest import SCHLUESSEL, Auf


def sammlung(ordner):
    ordner.mkdir(parents=True, exist_ok=True)
    return Collection(str(ordner / "collection.anki2"), backend=RustBackend(langs=["de"]))


def karte(col, vorn, hinten, stapel="Persisch", art="Einfach"):
    n = col.new_note(col.models.by_name(art))
    n.fields[0] = vorn
    if len(n.fields) > 1:
        n.fields[1] = hinten
    col.add_note(n, col.decks.id(stapel))
    return n.cards()[0].id


def iso(minuten=0):
    return (datetime.now(anki_.BERLIN) + timedelta(minutes=minuten)).isoformat()


class App(Auf):
    def __init__(self, daten, **mehr):
        self.nr = 0
        opt = {"schluessel": SCHLUESSEL, "anki_benutzer": "m", "anki_passwort": "p", **mehr}
        super().__init__(zentrale.baue_app(opt, daten, module=("anki_",)))

    def tu(self, pfad, **d):
        self.nr += 1
        return self.post(pfad, d, kennung=f"kennung-{id(self)}-{self.nr}")


@pytest.fixture
def voll(tmp_path):
    col = sammlung(tmp_path / "anki")
    ids = [karte(col, "<b>کتاب</b>[sound:k.mp3]<br>ketāb", "das Buch<br><i>Plural: کتاب‌ها</i> &amp; mehr"),
           karte(col, "خانه", "<ul><li>Haus</li><li>Heim</li></ul><img src='h.jpg'>"),
           karte(col, "Wort", "getippt", art="Einfach (Antwort eintippen)"),
           karte(col, "Der {{c1::Kanon}} ist von Avicenna", "", "Medizin", art="Lückentext"),
           karte(col, "Eine deutlich längere Frage, die sicher kein einzelnes Hauptwort ist?", "Ja", "Persisch::Tief")]
    col.close()
    return tmp_path, ids


def test_stapel_und_karten(voll):
    daten, ids = voll
    with App(daten) as a:
        s, d = a.get("/anki")
        assert s == 200 and d["stand"] is None
        st = {x["name"]: x for x in d["stapel"]}
        assert set(st) == {"Persisch", "Persisch::Tief", "Medizin"} and st["Persisch"]["neu"] == 4
        assert [(x["kurz"], x["ebene"], x["kinder"], x["zu"]) for x in d["stapel"] if x["name"][0] == "P"] == [
            ("Persisch", 0, True, True), ("Tief", 1, False, False)]
        assert a.tu("/anki/klappen", stapel=st["Persisch"]["id"], zu=False)[0] == 200
        assert {x["name"]: x["zu"] for x in a.get("/anki")[1]["stapel"]}["Persisch"] is False
        assert a.tu("/anki/klappen", stapel=5, zu=True)[0] == 404 and a.tu("/anki/klappen", stapel=5)[0] == 400
        s, d = a.get(f"/anki/karten?stapel={st['Persisch']['id']}")
        k = {x["id"]: x for x in d["karten"]}
        assert set(k) == {*ids[:3], ids[4]} and d["rest"] == 4
        assert k[ids[0]]["frage"] == [{"text": "کتاب", "rtl": True, "gross": True, "reich": "<b>کتاب</b>"},
                                      {"text": "ketāb", "rtl": False, "gross": False}]
        assert [z["text"] for z in k[ids[0]]["antwort"]] == ["das Buch", "Plural: کتاب‌ها & mehr"]
        (z,) = k[ids[1]]["antwort"]                      # mit Bild: gezeichnet, der Text bleibt dabei
        assert z["text"] == "– Haus – Heim [Bild]" and z["bild"].startswith("data:image/png;base64,") and z["b"] == 1200 and z["h"] > 60
        assert [z["text"] for z in k[ids[2]]["antwort"]] == ["getippt"] and len(k[ids[2]]["frage"]) == 1
        assert not k[ids[4]]["frage"][0]["gross"]
        assert k[ids[0]]["stufen"] == ["<1 Min.", "<6 Min.", "<10 Min.", k[ids[0]]["stufen"][3]]
        d = a.get(f"/anki/karten?stapel={st['Medizin']['id']}")[1]
        assert d["karten"][0]["frage"][0]["text"] == "Der [...] ist von Avicenna"
        assert d["karten"][0]["antwort"][0]["text"] == "Der Kanon ist von Avicenna"
        assert a.get("/anki/karten?stapel=5")[0] == 404 and a.get("/anki/karten")[0] == 400


def protokoll(daten):
    col = sammlung(daten / "anki")
    try:
        return col.db.all("select cid, ease from revlog order by id")
    finally:
        col.close()


def test_antworten_beliebige_reihenfolge_und_zurueck(voll):
    daten, ids = voll
    with App(daten) as a:
        st = {x["name"]: x["id"] for x in a.get("/anki")[1]["stapel"]}
        a.get(f"/anki/karten?stapel={st['Persisch']}")
        for i, note in ((2, 4), (0, 3), (1, 1)):
            assert a.tu("/anki/antwort", karte=ids[i], note=note, zeit=iso())[1] == {"ok": True, "gewertet": True}
        a.get(f"/anki/karten?stapel={st['Medizin']}")
        assert a.tu("/anki/zurueck")[0] == 200
        a.get(f"/anki/karten?stapel={st['Persisch']}")
        assert a.tu("/anki/zurueck")[0] == 200
        assert a.tu("/anki/antwort", karte=ids[1], note=2, zeit=iso())[1]["gewertet"]
        assert a.tu("/anki/zurueck")[0] == 200 and a.tu("/anki/zurueck")[0] == 200
        assert a.tu("/anki/zurueck")[0] == 409
        assert a.tu("/anki/antwort", karte=ids[0], note=5)[0] == 400
        assert a.tu("/anki/antwort", karte=ids[0], note=3, zeit="gestern")[0] == 400
        assert a.tu("/anki/antwort", karte=ids[3], note=3)[1]["gewertet"]
    assert protokoll(daten) == [[ids[3], 3]]


def test_verspaetete_antworten(voll):
    daten, ids = voll
    with App(daten) as a:
        def antwort(i, note, zeit):
            return a.tu("/anki/antwort", karte=ids[i], note=note, zeit=zeit)[1]["gewertet"]
        eins, zwei = iso(-60), iso(-58)
        assert antwort(0, 1, eins) and antwort(0, 3, zwei)      # beide offline gegeben
        assert not antwort(0, 1, eins) and not antwort(0, 3, zwei)
        assert antwort(1, 4, iso(-30)) and not antwort(1, 4, iso())  # erst in Tagen wieder fällig
        ohne = datetime.now(anki_.BERLIN).strftime("%Y-%m-%dT%H:%M")
        assert antwort(2, 1, ohne) and antwort(2, 3, ohne)      # laufende Minute ohne Sekunden
        assert a.tu("/anki/antwort", karte=1, note=3)[1] == {"ok": True, "gewertet": False}
    assert len(protokoll(daten)) == 5


def test_wiederholung_nur_wenn_faellig(voll):
    daten, ids = voll
    col = sammlung(daten / "anki")
    col.sched.set_due_date([ids[0]], "0")
    col.sched.set_due_date([ids[1]], "3")
    col.sched.suspend_cards([ids[2]])
    col.close()
    with App(daten) as a:
        erg = [a.tu("/anki/antwort", karte=i, note=3, zeit=iso())[1]["gewertet"] for i in ids[:3]]
    assert erg == [True, False, False]


def test_nicht_eingerichtet(tmp_path):
    with App(tmp_path, anki_passwort="") as a:
        s, d = a.get("/anki")
        assert s == 409 and d["einrichten"] and not (tmp_path / "anki").exists()
        assert a.get("/bereiche")[1]["anki"] is False


@pytest.fixture
def server(tmp_path, monkeypatch):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {k: v for k, v in os.environ.items() if "proxy" not in k.lower()}
    p = subprocess.Popen([sys.executable, "-m", "anki.syncserver"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         env=env | {"SYNC_USER1": "m:p", "SYNC_BASE": str(tmp_path / "server"),
                                    "SYNC_HOST": "127.0.0.1", "SYNC_PORT": str(port)})
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    yield f"http://127.0.0.1:{port}/"
    p.terminate()
    p.wait(10)


def test_abgleich(tmp_path, server):
    mac = sammlung(tmp_path / "mac")
    ids = [karte(mac, "کتاب", "Buch"), karte(mac, "خانه", "Haus")]
    auth = mac.sync_login("m", "p", server)

    def hochladen():
        mac.close_for_full_sync()
        mac.full_upload_or_download(auth=auth, server_usn=None, upload=True)
        mac.reopen(after_full_sync=True)

    with App(tmp_path / "leer", anki_adresse=server) as a:
        s, d = a.tu("/anki/abgleich")
        assert s == 409 or a.get("/anki")[1]["stapel"] == []

    assert mac.sync_collection(auth, False).required
    hochladen()
    with App(tmp_path / "d", anki_adresse=server) as a:
        s, d = a.tu("/anki/abgleich")
        assert s == 200 and d["ok"] and d["stand"][:2] == "20"
        (st,) = a.get("/anki")[1]["stapel"]
        assert st["neu"] == 2 and a.get("/anki")[1]["stand"] == d["stand"]
        a.get(f"/anki/karten?stapel={st['id']}")
        assert a.tu("/anki/antwort", karte=ids[0], note=4, zeit=iso())[1]["gewertet"]
        assert a.tu("/anki/abgleich")[0] == 200
        assert a.tu("/anki/zurueck")[0] == 409
        mac.sync_collection(auth, False)
        assert mac.db.all("select cid, ease from revlog") == [[ids[0], 4]]
        # Am Mac beantwortet: die späte Antwort vom Gerät zählt nicht mehr
        k = mac.get_card(ids[1])
        k.start_timer()
        mac.sched.answerCard(k, 4)
        mac.sync_collection(auth, False)
        assert a.tu("/anki/abgleich")[0] == 200
        assert not a.tu("/anki/antwort", karte=ids[1], note=1, zeit=iso(-5))[1]["gewertet"]
    # Schemaänderung am Mac erzwingt vollen Abgleich: nichts wird überschrieben
    m = mac.models.by_name("Einfach")
    mac.models.add_field(m, mac.models.new_field("Neu"))
    mac.models.update_dict(m)
    hochladen()
    with App(tmp_path / "d", anki_adresse=server) as a:
        s, d = a.tu("/anki/abgleich")
        assert s == 409 and "vollen Abgleich" in d["fehler"]
        assert a.get("/anki")[0] == 200
    mac.close()
    assert len(protokoll(tmp_path / "d")) == 2


def test_abgleich_fehler(voll, server):
    with App(voll[0], anki_adresse=server, anki_passwort="falsch") as a:
        s, d = a.tu("/anki/abgleich")
        assert s == 409 and d["einrichten"]
    with App(voll[0], anki_adresse=server) as a:       # Server leer, hier Karten: nie hochladen
        s, d = a.tu("/anki/abgleich")
        assert s == 409 and "leer" in d["fehler"]
    with App(voll[0], anki_adresse="http://127.0.0.1:9/") as a:
        assert a.tu("/anki/abgleich")[0] == 502


def test_archiv_ausgeblendet(voll):
    daten, _ = voll
    col = sammlung(daten / "anki")
    col.decks.rename(col.decks.id_for_name("Medizin"), "Archiv::Medizin")
    col.close()
    with App(daten) as a:
        assert {x["name"] for x in a.get("/anki")[1]["stapel"]} == {"Persisch", "Persisch::Tief"}


def test_weglegen(voll):
    daten, ids = voll
    with App(daten) as a:
        st = {x["name"]: x for x in a.get("/anki")[1]["stapel"]}["Persisch"]["id"]
        da = lambda: {x["id"] for x in a.get(f"/anki/karten?stapel={st}")[1]["karten"]}
        assert ids[0] in da() and ids[1] in da()
        assert a.tu("/anki/weglegen", karte=ids[0], art="aussetzen")[0] == 200
        assert a.tu("/anki/weglegen", karte=ids[1], art="zurueckstellen")[0] == 200
        assert not {ids[0], ids[1]} & da()
        assert a.tu("/anki/zurueck")[0] == 200 and ids[1] in da() and ids[0] not in da()
        assert a.tu("/anki/zurueck")[0] == 200 and ids[0] in da()
        assert a.tu("/anki/weglegen", karte=ids[0], art="löschen")[0] == 400
        assert a.tu("/anki/weglegen", karte=5, art="aussetzen")[0] == 200     # anderswo gelöscht: nichts zu tun


def test_auszeichnung():
    from anki_ import als_zeilen, zeilen
    z = als_zeilen(zeilen('<b>eins<br>zwei <i>x</b> y</i> 1 &lt; 2<br><span class="cloze">Kanon</span><span>!</span>'))
    assert [x["text"] for x in z] == ["eins", "zwei x y 1 < 2", "Kanon!"]
    assert [x.get("reich") for x in z] == ["<b>eins</b>", "<b>zwei <i>x</i></b><i> y</i> 1 &lt; 2", "<b>Kanon</b>!"]
    assert "reich" not in als_zeilen(zeilen("schlicht"))[0]
    assert zeilen("[anki:play:a:0]") == ["♪"] and zeilen("a [sound:x.mp3]") == ["a"]


def test_plan_fuer_ohne_netz(voll, monkeypatch):
    daten, ids = voll
    col = sammlung(daten / "anki")
    col.sched.set_due_date([ids[0]], "3")
    col.sched.set_due_date([ids[1]], "0")
    col.sched.bury_cards([ids[2]])
    weit = karte(col, "weit", "weg")
    col.sched.set_due_date([weit], "40")
    col.close()
    with App(daten) as a:
        s, p = a.get("/anki/plan")
        assert s == 200
        k = {x["id"]: x for x in p["karten"]}
        assert set(k) == set(ids)
        jetzt = time.time()
        assert k[ids[1]]["ab"] == 0 and k[ids[1]]["art"] == 2 and len(k[ids[1]]["stufen"]) == 4
        assert k[ids[0]]["ab"] == p["bis"] + 2 * 86400 and "stufen" not in k[ids[0]]
        assert k[ids[2]]["ab"] == p["bis"] > jetzt and k[ids[2]]["art"] == 0
        st = {x["name"]: x for x in p["stapel"]}["Persisch"]
        assert (st["neu_heute"], st["wdh_heute"], st["neu_tag"], st["wdh_tag"], st["lern"], st["wieder"]) == (1, 1, 20, 200, [60, 600], [600])
        s, d = a.get(f"/anki/inhalt?ids={ids[0]},{ids[1]},5")
        assert s == 200 and d["karten"]["5"] is None and d["karten"][str(ids[1])]["antwort"][0]["bild"]
        assert d["karten"][str(ids[0])]["frage"][0]["text"] == "کتاب"
        assert a.get("/anki/inhalt?ids=")[0] == 400
        monkeypatch.setattr(anki_, "HOECHSTENS", 3)
        assert {x["id"] for x in a.get("/anki/plan")[1]["karten"]} == {ids[1], ids[3], ids[4]}   # was heute dran ist
    alt = {x["id"]: x["f"] for x in p["karten"]}
    (daten / "anki" / "collection.media").mkdir(exist_ok=True)
    (daten / "anki" / "collection.media" / "h.jpg").write_bytes(b"x")
    with App(daten) as a:
        neu = {x["id"]: x["f"] for x in a.get("/anki/plan")[1]["karten"]}
        assert neu[ids[1]] != alt[ids[1]] and neu[ids[4]] == alt[ids[4]]


def test_fristen_laufen_ab_der_antwort(voll):
    daten, ids = voll
    with App(daten) as a:
        assert a.tu("/anki/antwort", karte=ids[0], note=4, zeit=iso(-3 * 1440))[1]["gewertet"]
        assert a.tu("/anki/antwort", karte=ids[1], note=4, zeit=iso())[1]["gewertet"]
        assert a.tu("/anki/antwort", karte=ids[4], note=1, zeit=iso(-60))[1]["gewertet"]
    col = sammlung(daten / "anki")
    da, frisch, lernt = (col.get_card(ids[i]) for i in (0, 1, 4))
    assert da.due - col.sched.today == da.ivl - 3 and frisch.due - col.sched.today == frisch.ivl
    assert lernt.queue == 1 and lernt.due < time.time() - 3000
    col.close()
