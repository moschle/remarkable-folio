"""Abgleich gegen ein nachgestelltes Gerät: python test_schreiben.py"""
import base64, json, os, subprocess, sys, tempfile, time
from pathlib import Path
import shutil
HIER = Path(__file__).resolve().parent
T = Path(tempfile.mkdtemp()); V, X, B, W = T/"Vault", T/"x", T/"bin", T/"sync"
for d in (V, X, B, W): d.mkdir()
for n in ("schreiben.py", "rmtext.py", "../zentrale/rm.py"): shutil.copy(HIER/n, W)
(B/"systemctl").write_text(f"#!/bin/sh\necho $* >> {T}/systemctl.log\n"); (B/"systemctl").chmod(0o755)
(B/"ip").write_text("#!/bin/sh\necho inet 1.2.3.4/24\n"); (B/"ip").chmod(0o755)
E = os.environ | {"FOLIO_VAULT": str(V), "FOLIO_X": str(X), "FOLIO_SEITE": str(T/"benutzt"), "FOLIO_SSH": '["sh","-c"]', "FOLIO_PYTHON": sys.executable, "COPYFILE_DISABLE": "1", "PATH": f"{B}:{os.environ['PATH']}"}
def lauf(*a):
    r = subprocess.run([sys.executable, W/"schreiben.py", *a], env=E, capture_output=True, text=True); assert r.returncode == 0, r.stderr; return r.stdout
def rm(auftrag): return json.loads(subprocess.run([sys.executable, W/"rmtext.py"], input=json.dumps(auftrag), capture_output=True, text=True, check=True).stdout)
def stand(): return json.loads((W/"schreiben.json").read_text())["texte"]
def alt(minuten=60):
    for f in X.rglob("*.*"): os.utime(f, (time.time()-minuten*60,)*2)
def meta(i, **k):
    p = X/f"{i}.metadata"; m = json.loads(p.read_text()); m.update(k); p.write_text(json.dumps(m))
def ruhig(): 
    alt()
    for i in {s["id"] for s in stand().values()} - {"-"}: meta(i, lastModified=str(int(time.time()*1000)-3600_000), lastOpened="0")
    alt()
def seite(name, n): s = stand()[name]; return X/s["id"]/(s["ids"][n]+".rm")
def lies(p): return rm({"lesen": [base64.b64encode(p.read_bytes()).decode()]})[0]
def tippe(name, n, t):
    p = seite(name, n); p.write_bytes(base64.b64decode(rm({"schreiben": [t]})[0])); meta(stand()[name]["id"], lastModified=str(int(time.time()*1000)))
def gleich(name): assert "".join(a+b for a, b in stand()[name]["seiten"]) == (V/name).read_text(), name

lang = "# Titel\n\nVorspann – mit „Zeichen“, سلام und 😀.\n\n" + "".join(f"## Kapitel {k}\n\n" + "\n\n".join(f"Absatz {k}.{a} " + "wort "*60 for a in range(8)) + "\n\n\n" for k in range(6)) + "- Punkt\n- [ ] offen\n- [x] fertig\n"
heim = T/"echt.md"; heim.write_text(lang); (V/"Roman.md").symlink_to(heim)
(V/"Notiz.md").write_text("kurz\n"); (V/"leer.md").write_text("")
(T/"Verwaltung").mkdir(); (T/"Verwaltung/geheim.md").write_text("x"); (V/"g.md").symlink_to(T/"Verwaltung/geheim.md")
print(lauf()); assert set(stand()) == {"Roman.md", "Notiz.md"}; assert len(stand()["Roman.md"]["ids"]) > 3
assert "stop xochitl" in (T/"systemctl.log").read_text()
for n in range(len(stand()["Roman.md"]["ids"])): assert lies(seite("Roman.md", n)) == stand()["Roman.md"]["seiten"][n][0]
assert lauf() == ""; ruhig(); assert lauf() == "" and heim.read_text() == lang      # nichts verändert sich von selbst
# reMarkable -> Mac, sofort auch beim Tippen, Verknüpfung bleibt
t = lies(seite("Roman.md", 1)); tippe("Roman.md", 1, t + "\n\nNeu am Gerät."); lauf()
assert "Neu am Gerät." in heim.read_text() and (V/"Roman.md").is_symlink(); gleich("Roman.md"); assert len(heim.read_text()) == len(lang) + 15
# Mac -> reMarkable erst in Ruhe
heim.write_text(heim.read_text().replace("Absatz 4.2 ", "Absatz 4.2 geändert ")); assert lauf() == ""; ruhig(); print(lauf()); gleich("Roman.md")
assert any("4.2 geändert" in lies(seite("Roman.md", n)) for n in range(len(stand()["Roman.md"]["ids"])))
# beide, verschiedene Stellen
ruhig(); lauf(); heim.write_text(heim.read_text().replace("Absatz 5.1 ", "Absatz 5.1 M ")); t = lies(seite("Roman.md", 0)); tippe("Roman.md", 0, t.replace("Vorspann", "Vorspann R")); lauf(); ruhig(); lauf()
assert "5.1 M" in heim.read_text() and "Vorspann R" in heim.read_text(); gleich("Roman.md")
# beide, dieselbe Stelle
ruhig(); lauf(); (V/"Notiz.md").write_text("Mac\n"); tippe("Notiz.md", 0, "Gerät"); ruhig(); print(lauf())
k = list((V/"Schreiben").glob("Notiz (reM*")); assert len(k) == 1 and k[0].read_text().strip() == "Gerät" and (V/"Notiz.md").read_text() == "Mac\n"; assert lies(seite("Notiz.md", 0)) == "Mac"
ruhig(); lauf(); assert len(list((V/"Schreiben").glob("Notiz (reM*"))) == 1
# xochitl überschreibt unsere Änderung mit altem Stand: Änderung kommt wieder
heim.write_text(heim.read_text().replace("Absatz 3.3 ", "Absatz 3.3 M ")); n = next(n for n, s in enumerate(stand()["Roman.md"]["seiten"]) if "3.3 " in s[0]); vor = seite("Roman.md", n).read_bytes()
ruhig(); lauf(); seite("Roman.md", n).write_bytes(vor); ruhig(); lauf(); assert "3.3 M" in heim.read_text() and "3.3 M" in lies(seite("Roman.md", n))
# dasselbe, wenn xochitl erst viel später aus seinem Speicher schreibt: das Dokument war die ganze Zeit offen
heim.write_text(heim.read_text().replace("Absatz 2.2 ", "Absatz 2.2 M ")); n = next(n for n, s in enumerate(stand()["Roman.md"]["seiten"]) if "2.2 " in s[0]); vor = lies(seite("Roman.md", n))
ruhig(); lauf(); assert "2.2 M" in lies(seite("Roman.md", n)); assert lauf() == ""; ruhig(); assert lauf() == ""
tippe("Roman.md", n, vor + "\n\nSpät getippt."); lauf(); ruhig(); lauf()
assert "2.2 M" in heim.read_text() and "Spät getippt." in heim.read_text() and "2.2 M" in lies(seite("Roman.md", n)); gleich("Roman.md")
# der Bote schreibt eine Seite (Claude-Änderung), ohne dass xochitl es in den Metadaten vermerkt: kommt trotzdem zum Mac
ruhig(); lauf(); p = seite("Roman.md", 0); p.write_bytes(base64.b64decode(rm({"schreiben": [lies(p).replace("Vorspann", "Vorwort")]})[0])); lauf()
assert "Vorwort" in heim.read_text() and "Vorspann" not in heim.read_text(); gleich("Roman.md")
# Seite mit Handschrift und Auszeichnung: nur der Text ändert sich, das Original liegt in der Sicherung
from rmscene import read_blocks
def striche(p): return sum(type(b).__name__ == "SceneLineItemBlock" for b in read_blocks(open(p, "rb")))
(V/"Hand.md").write_text("A\nv3.2.2\nNormal **bold** *italic*\n**Bold** *italic* normal\n## Bold line\nNormal line\n# Heading line\n"); ruhig(); lauf()
hand = (HIER.parent/"zentrale/tests/rm/Normal_A_stroke_2_layers_v3.3.2.rm").read_bytes(); seite("Hand.md", 0).write_bytes(hand); ruhig(); assert lauf() == "" and striche(seite("Hand.md", 0)) == 9
(V/"Hand.md").write_text((V/"Hand.md").read_text().replace("Normal line", "Ganz normale Zeile")); ruhig(); lauf()
assert striche(seite("Hand.md", 0)) == 9 and lies(seite("Hand.md", 0)) == (V/"Hand.md").read_text().rstrip("\n"); gleich("Hand.md")
assert any(f.read_bytes() == hand for f in (W/"sicherung").glob("*.rm"))
# solange eine Folio-Seite benutzt wird, startet xochitl nicht neu
(T/"benutzt").touch(); (V/"Spaeter.md").write_text("x\n"); ruhig(); lauf(); assert "Spaeter.md" not in stand(); os.utime(T/"benutzt", (0, 0)); lauf(); assert "Spaeter.md" in stand()
# am Mac umbenannt: kein zweites Dokument am Gerät
anzahl = len(list(X.glob("*.metadata"))); (V/"Hand.md").rename(V/"Handschrift.md"); ruhig(); print(lauf())
assert len(list(X.glob("*.metadata"))) == anzahl and "Handschrift.md" in stand() and "Hand.md" not in stand()
# Leerzeile am Anfang und eine Datei, die kein UTF-8 ist: halten nichts auf
(V/"Leer.md").write_text("\n\n# Titel\n\nText\n"); (V/"Latin.md").write_bytes("Gr\xfc\xdfe\n".encode("latin-1")); ruhig(); lauf()
assert "Leer.md" in stand() and "Latin.md" not in stand() and lies(seite("Leer.md", 0)) == "\n\n# Titel\n\nText"
# abgebrochene Übertragung: am Gerät ändert sich nichts
vor = seite("Roman.md", 0).read_bytes(); s = stand()["Roman.md"]
r = subprocess.run([sys.executable, "-c", f"import schreiben as s\ng = lambda b, d=b'': s.subprocess.run(['sh', '-c', b], input=d, check=True)\n"
                    f"s.einspielen(g, s.als_tar({{'{s['id']}/{s['ids'][0]}.rm': b'x' * 5000, '{s['id']}/neu.rm': b'y'}})[:3000])"], env=E, cwd=W, capture_output=True)
assert r.returncode and seite("Roman.md", 0).read_bytes() == vor and not (X/s["id"]/"neu.rm").exists()
# neues Notizbuch am Gerät
o = json.loads(next(X.glob(f"{stand()['Roman.md']['id']}.metadata")).read_text())["parent"]
(X/"neu.metadata").write_text(json.dumps({"type": "DocumentType", "visibleName": "Einfall/1", "parent": o, "lastModified": "1"}))
(X/"neu.content").write_text(json.dumps({"fileType": "notebook", "cPages": {"pages": [{"id": "a"}, {"id": "b"}]}})); (X/"neu").mkdir()
(X/"neu/a.rm").write_bytes(base64.b64decode(rm({"schreiben": ["Hallo"]})[0])); print(lauf()); assert (V/"Schreiben/Einfall-1.md").read_text() == "Hallo\n"
# am Gerät gelöscht: Mac behält
i = stand()["Notiz.md"]["id"]; meta(i, parent="trash"); (V/"Notiz.md").write_text("Mac 2\n"); ruhig(); lauf(); assert (V/"Notiz.md").read_text() == "Mac 2\n"
print("ALLES GUT")
