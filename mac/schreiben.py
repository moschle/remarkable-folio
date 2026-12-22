#!/usr/bin/env python3
"""Hält die Schreibprojekte auf Mac und reMarkable gleich.

Mac:        alle .md in "Obsidian Vault" und darin im Ordner "Schreiben". Dort liegen Verknüpfungen auf Texte, die
            woanders zu Hause sind; geschrieben wird immer in die echte Datei.
reMarkable: Ordner "Schreiben". Neue Notizbücher mit Text darin landen als .md in "Obsidian Vault/Schreiben".

Gelöscht wird nie etwas. Vor jedem Überschreiben landet die alte Fassung in SICHERUNG. Änderungen auf beiden Seiten
werden zusammengeführt; geht das nicht, bleiben beide Fassungen.
Aufruf: schreiben.py [--probe]"""
import base64, difflib, fcntl, hashlib, io, json, os, re, subprocess, sys, tarfile, tempfile, time, uuid
from pathlib import Path

HIER = Path(__file__).resolve().parent
VAULT = Path(os.environ.get("FOLIO_VAULT", "~/Documents/Obsidian Vault")).expanduser()
NEUES, STAND, SICHERUNG = VAULT / "Schreiben", HIER / "schreiben.json", HIER / "sicherung"
PYTHON = os.environ.get("FOLIO_PYTHON", str(HIER.parent / ".venv/bin/python"))
SSH = json.loads(os.environ["FOLIO_SSH"]) if "FOLIO_SSH" in os.environ else None
X = os.environ.get("FOLIO_X", "/home/root/.local/share/remarkable/xochitl")
SEITE = os.environ.get("FOLIO_SEITE", "/tmp/folio-benutzt")     # der Bote berührt sie bei jeder Anfrage einer Folio-Seite
ORDNER, RUHE, RUHE_NEU = "Schreiben", 5, 10   # Minuten ohne Tippen, bevor am reMarkable etwas geändert wird
PROBE = "--probe" in sys.argv


def ssh(wirt):
    return SSH or ["ssh", "-i", str(Path("~/.ssh/remarkable").expanduser()), "-o", "BatchMode=yes", "-o", "ConnectTimeout=4",
                   "-o", "HostKeyAlias=remarkable-folio", "-o", "StrictHostKeyChecking=accept-new", f"root@{wirt}"]


class Geraet:
    def __init__(self, stand):
        for w in dict.fromkeys(["10.11.99.1", stand.get("wlan", ""), "remarkable"]):
            if not w: continue
            r = subprocess.run(ssh(w) + ["ip -4 addr show wlan0 2>/dev/null | sed -n 's/.*inet \\([0-9.]*\\).*/\\1/p'"], capture_output=True, text=True)
            if r.returncode == 0:
                self.wirt = w
                if r.stdout.strip(): stand["wlan"] = r.stdout.split()[0]
                return
        if sys.stdout.isatty() or os.environ.get("FOLIO_LAUT"): print(r.stderr.strip())
        raise SystemExit(0)     # nicht da: beim nächsten Mal

    def __call__(self, befehl, daten=b""):
        r = subprocess.run(ssh(self.wirt) + [befehl], input=daten, capture_output=True)
        if r.returncode: raise RuntimeError(f"Befehl am reMarkable gescheitert ({r.returncode}): {r.stderr.decode()[-200:]}")
        return r.stdout

    def dateien(self, muster):
        """tar-Abruf {Name: Bytes}; was es nicht gibt, fehlt einfach."""
        roh = self(f"cd {X} && ls -d {muster} 2>/dev/null > /tmp/folio.liste; tar cf - -T /tmp/folio.liste")
        with tarfile.open(fileobj=io.BytesIO(roh)) as t:
            return {m.name: t.extractfile(m).read() for m in t if m.isfile()}


def umwandeln(**auftrag):
    r = subprocess.run([PYTHON, str(HIER / "rmtext.py")], input=json.dumps(auftrag), capture_output=True, text=True)
    if r.returncode: raise RuntimeError("rmtext: " + r.stderr.strip()[-200:])
    return json.loads(r.stdout)


def summe(d): return hashlib.md5(d).hexdigest()


def zusammen(seiten): return "".join(t + f for t, f in seiten)


def zerlege(roh):
    """Rohtext einer Seite -> (Text, Fuge): die Umbrüche am Ende stehen am reMarkable nicht auf der Seite."""
    t = roh.rstrip("\n")
    return t, roh[len(t):]


def in_seiten(text):
    """Neuer Text -> Seiten, möglichst an Überschriften."""
    seiten, jetzt, n = [], [], 0
    for z in text.splitlines(keepends=True) or [""]:
        if jetzt and (n > 1500 and re.match(r"#{1,2} ", z) or n > 6000 and jetzt[-1] == "\n" and z.strip()):
            seiten.append("".join(jetzt)); jetzt, n = [], 0
        jetzt.append(z); n += len(z)
    return [zerlege(s) for s in seiten + ["".join(jetzt)]]


def verteile(neu, seiten):
    """Neue Fassung auf die vorhandenen Seiten legen, damit Seiten und ihre Reihenfolge bleiben."""
    alt = [(z, nr) for nr, (t, f) in enumerate(seiten) for z in (t + f).splitlines(keepends=True)]
    zeilen, ziel, wo = neu.splitlines(keepends=True), [""] * len(seiten), 0
    for art, a0, a1, b0, b1 in difflib.SequenceMatcher(None, [z for z, _ in alt], zeilen, autojunk=False).get_opcodes():
        for k in range(b0, b1):
            if art == "equal": wo = alt[a0 + k - b0][1]
            elif art == "replace": wo = max(wo, alt[min(a0 + k - b0, a1 - 1)][1])
            ziel[wo] += zeilen[k]
    return [zerlege(z) for z in ziel]


def abstand(a, b):
    a, b = a.splitlines(), b.splitlines()
    return sum(1 for z in difflib.ndiff(a, b) if z[:1] in "+-") if len(a) + len(b) < 400 else \
        sum(max(a1 - a0, b1 - b0) for t, a0, a1, b0, b1 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if t != "equal")


def fuehre_zusammen(mac, basis, rm):
    """-> Text oder None, wenn dieselbe Stelle auf beiden Seiten anders geändert ist"""
    with tempfile.TemporaryDirectory() as d:
        pf = [Path(d, n) for n in ("mac", "basis", "rm")]
        for p, t in zip(pf, (mac, basis, rm)): p.write_text(t, encoding="utf-8")
        r = subprocess.run(["git", "merge-file", "-p", *map(str, pf)], capture_output=True)
    return r.stdout.decode() if r.returncode == 0 else None


def sichere(name, text):
    """text: Fassung als Text, oder die Bytes einer Seite (.rm) samt Handschrift"""
    if PROBE: return
    SICHERUNG.mkdir(mode=0o700, exist_ok=True)
    (SICHERUNG / f"{time.strftime('%Y-%m-%d_%H%M%S')}_{name}").write_bytes(text.encode() if isinstance(text, str) else text)


def schreibe_mac(pfad, text):
    if PROBE: return
    echt = pfad.resolve()
    neu = echt.with_name(f".{echt.name}.folio")
    neu.write_text(text, encoding="utf-8")
    if echt.exists(): os.chmod(neu, echt.stat().st_mode & 0o777)
    os.replace(neu, echt)


def lies_mac(pfad):
    return pfad.read_text(encoding="utf-8").replace("\r\n", "\n")


def lesbar(pfad):
    try: return lies_mac(pfad)
    except (OSError, UnicodeDecodeError): return ""      # etwa kein UTF-8: bleibt am Mac, hält die anderen nicht auf


def mac_dateien():
    erg = {}
    for o in (NEUES, VAULT):
        if o.is_dir():
            for p in sorted(o.iterdir()):
                echt = p.resolve()
                if p.suffix.lower() == ".md" and p.name[0] != "." and echt.is_file() and "Verwaltung" not in echt.parts:
                    if not any(echt == q.resolve() for q in erg.values()): erg[str(p.relative_to(VAULT))] = p
    return erg


js = lambda d: json.dumps(d, indent=4, ensure_ascii=False).encode()


def metadaten(name, eltern, typ="DocumentType"):
    t = str(int(time.time() * 1000))
    return {"createdTime": t, "lastModified": t, "lastOpened": "0", "lastOpenedPage": 0, "new": False, "parent": eltern,
            "pinned": False, "source": "", "type": typ, "visibleName": name}


def inhalt(seiten):
    w = lambda v, t="1:1": {"timestamp": t, "value": v}
    # Sortierschlüssel wie xochitl: gleich lang, aufsteigend
    idx = lambda n: "b" + chr(97 + n // 676) + chr(97 + n // 26 % 26) + chr(97 + n % 26)
    return {"cPages": {"lastOpened": w(seiten[0]), "original": w(-1, "0:0"),
                       "pages": [{"id": s, "idx": w(idx(n), "1:2"), "template": w("Blank")} for n, s in enumerate(seiten)],
                       "uuids": [{"first": str(uuid.uuid4()), "second": 1}]},
            "coverPageNumber": -1, "documentMetadata": {}, "extraMetadata": {}, "fileType": "notebook", "fontName": "", "formatVersion": 2,
            "lineHeight": 100, "orientation": "portrait", "pageCount": len(seiten), "pageTags": [], "sizeInBytes": "0", "tags": [],
            "textAlignment": "left", "textScale": 1, "zoomMode": "bestFit"}


def als_tar(dateien):
    p = io.BytesIO()
    with tarfile.open(fileobj=p, mode="w", format=tarfile.USTAR_FORMAT) as t:
        for n, d in dateien.items():
            i = tarfile.TarInfo(n); i.size, i.mtime = len(d), int(time.time()); t.addfile(i, io.BytesIO(d))
    return p.getvalue()


def einspielen(g, paket, pruefen="true", neustart=False):
    """Legt die Dateien aus dem tar erst vollständig neben die Bibliothek und benennt sie dann einzeln um: eine
    abgebrochene Übertragung ändert nichts. neustart: xochitl ist dabei kurz aus und startet auch wieder, wenn die
    Verbindung abreißt."""
    t = f"{X}/../.folio-neu"
    ein = f"cd {t} && find . -type f | while read f; do mkdir -p {X}/$(dirname $f) && mv $f {X}/$f || exit 1; done"
    if neustart: ein = f"{{ trap '' HUP PIPE; systemctl stop xochitl; ({ein}); r=$?; sync; systemctl start xochitl; exit $r; }}"
    g(f"rm -rf {t} && mkdir {t} && tar xf - -C {t} && cd {X} && {pruefen} && {ein} && sync", paket)


def main():
    sperre = open(HIER / ".schreiben.sperre", "w")
    try: fcntl.flock(sperre, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: return
    stand = json.loads(STAND.read_text()) if STAND.exists() else {"texte": {}}
    texte = stand["texte"]
    g = Geraet(stand)
    meta = {n[:-9]: json.loads(d) for n, d in g.dateien("*.metadata").items()}
    lebt = lambda i: i in meta and not meta[i].get("deleted")
    ordner = next((i for i, m in meta.items() if m["type"] == "CollectionType" and m["visibleName"] == ORDNER and m["parent"] == "" and lebt(i)), None)
    hier = {i for i, m in meta.items() if ordner and m["parent"] == ordner and m["type"] == "DocumentType" and lebt(i)}
    jung = lambda minuten, wo=".": int(g(f"cd {X} && find {wo} -name '*.rm' -mmin -{minuten} | wc -l"))
    mac, neu = mac_dateien(), {}
    # Seiten, die seit dem letzten Lauf geschrieben wurden, ohne dass xochitl es vermerkt hat (Claude-Änderung über den Boten)
    beginn, seit = time.time(), int((time.time() - stand.get("lauf", 0)) / 60) + 2
    frisch = set(g(f"cd {X} && find . -name '*.rm' -mmin -{seit} | cut -d/ -f2 | sort -u").decode().split())

    def melde(s): print(time.strftime("%d.%m. %H:%M"), s, flush=True)
    def merke():
        if PROBE: return
        t = STAND.with_suffix(".neu"); t.write_text(json.dumps(stand, ensure_ascii=False)); os.replace(t, STAND)

    # Bekannte Texte
    def einer(name, s):
        pfad = mac.get(name)
        if not pfad or s["id"] not in hier: return      # auf einer Seite gelöscht oder verschoben: beide lassen, wie sie sind
        i, m = s["id"], lies_mac(pfad)
        if m == zusammen(s["seiten"]) and meta[i].get("lastModified") == s.get("zeit") and i not in frisch: return
        d = g.dateien(f"{i}.content {i}/*.rm")
        c = json.loads(d[f"{i}.content"])
        ids = [p["id"] for p in c.get("cPages", {}).get("pages", []) if "deleted" not in p]
        roh = [d.get(f"{i}/{p}.rm") for p in ids]
        gelesen = iter(umwandeln(lesen=[base64.b64encode(x).decode() for x in roh if x]))
        fuge = dict(zip(s["ids"], (f for _, f in s["seiten"])))
        rm_seiten = []
        for nr, (p, x) in enumerate(zip(ids, roh)):
            t = ((next(gelesen) if x else None) or "").rstrip("\n")
            f = fuge.get(p, "\n\n" if t else "")
            if nr < len(ids) - 1 and t and p == s["ids"][-1]: f = "\n\n"      # dahinter kam eine Seite dazu
            rm_seiten.append((t, f))
        if rm_seiten and rm_seiten[-1][0] and ids[-1] not in fuge: rm_seiten[-1] = (rm_seiten[-1][0], "\n")
        r, basis = zusammen(rm_seiten), zusammen(s["seiten"])
        # seit unserer letzten Änderung unberührt und nicht neu geöffnet: xochitl kann noch den Stand davor im Speicher haben
        frueher = [s["vorher"]] if isinstance(s.get("vorher"), str) else s.get("vorher") or []
        aelter = frueher if r == basis and meta[i].get("lastOpened") == s.get("offen") else []
        for v in frueher if r != basis else []:
            if abstand(r, v) < abstand(r, basis): basis = v       # xochitl hat unsere Änderung mit seinem älteren Stand überschrieben
        if m == r: neuer = m
        elif r == basis: neuer = m
        elif m == basis: neuer = r
        else: neuer = fuehre_zusammen(m, basis, r)
        if neuer != r:       # am reMarkable ist etwas zu ändern: nur, wenn dort niemand schreibt oder das Dokument gerade offen war
            offen = time.time() * 1000 - max(int(meta[i].get("lastOpened") or 0), int(meta[i].get("lastModified") or 0)) < RUHE * 60000
            if offen or jung(RUHE, i): return
        if neuer is None:
            k = NEUES / f"{pfad.stem} (reMarkable {time.strftime('%d.%m. %H-%M')}).md"
            if not PROBE: NEUES.mkdir(exist_ok=True); k.write_text(r, encoding="utf-8")
            texte[str(k.relative_to(VAULT))] = {"id": "-", "ids": [], "seiten": []}
            neuer = m; melde(f"{name}: dieselbe Stelle auf beiden Seiten geändert, beide Fassungen behalten")
        if neuer != m:
            sichere(pfad.name, m)
            if lies_mac(pfad) != m: return              # eben noch am Mac geändert: nächstes Mal
            schreibe_mac(pfad, neuer); melde(f"{name}: vom reMarkable geholt")
        ziel, vorher = rm_seiten, []
        if neuer != r:
            ziel = verteile(neuer, rm_seiten)
            welche = [n for n, (a, b) in enumerate(zip(rm_seiten, ziel)) if a[0] != b[0]]
            sichere("reMarkable_" + pfad.name, r)
            pakete = umwandeln(aendern=[[base64.b64encode(roh[n]).decode() if roh[n] else None, ziel[n][0]] for n in welche])
            if not PROBE:
                pruefen = " && ".join([f'[ "$(md5sum < {i}/{ids[n]}.rm | cut -c1-32)" = {summe(roh[n])} ]' for n in welche if roh[n]] or ["true"])
                for n in welche:
                    if roh[n]: sichere(f"reMarkable_{pfad.stem}_{ids[n]}.rm", roh[n])
                einspielen(g, als_tar({f"{i}/{ids[n]}.rm": base64.b64decode(p) for n, p in zip(welche, pakete)}), pruefen)
            vorher = (aelter + [r])[-3:]; melde(f"{name}: am reMarkable aktualisiert")
        assert zusammen(ziel) == neuer
        vorher = vorher or aelter
        texte[name] = {"id": i, "ids": ids, "seiten": ziel, "zeit": meta[i].get("lastModified")} \
            | ({"vorher": vorher, "offen": meta[i].get("lastOpened")} if vorher else {})
        merke()

    for name, s in list(texte.items()):
        try: einer(name, s)
        except (RuntimeError, OSError, ValueError, LookupError) as e: melde(f"{name}: übersprungen, {str(e)[:150]}")      # hält die anderen nicht auf

    # Am reMarkable neu
    bekannt = {s["id"] for s in texte.values()}
    for i in sorted(hier - bekannt):
        d = g.dateien(f"{i}.content {i}/*.rm"); c = json.loads(d.get(f"{i}.content", b"{}"))
        if c.get("fileType") not in ("notebook", ""): continue
        ids = [p["id"] for p in c.get("cPages", {}).get("pages", []) if "deleted" not in p]
        da = [p for p in ids if f"{i}/{p}.rm" in d]
        t = dict(zip(da, umwandeln(lesen=[base64.b64encode(d[f"{i}/{p}.rm"]).decode() for p in da])))
        seiten = [((t.get(p) or "").rstrip("\n"), "\n\n" if t.get(p) else "") for p in ids]
        if not any(x for x, _ in seiten): continue
        letzte = max(n for n, (x, _) in enumerate(seiten) if x); seiten[letzte] = (seiten[letzte][0], "\n")
        stamm = re.sub(r"[/:\\]", "-", meta[i]["visibleName"]).strip(" .") or "Ohne Titel"; pfad, n = NEUES / f"{stamm}.md", 2
        while pfad.exists() or pfad.is_symlink(): pfad, n = NEUES / f"{stamm} {n}.md", n + 1
        if not PROBE: NEUES.mkdir(exist_ok=True); pfad.write_text(zusammen(seiten), encoding="utf-8")
        texte[str(pfad.relative_to(VAULT))] = {"id": i, "ids": ids, "seiten": seiten, "zeit": meta[i].get("lastModified")}
        mac = mac_dateien() if not PROBE else mac
        melde(f"{pfad.name}: neu vom reMarkable"); merke()

    # Am Mac neu: dafür muss xochitl kurz neu starten, also nur in Ruhe
    offene = {n: p for n, p in mac.items() if n not in texte and lesbar(p).strip()}
    for name, p in list(offene.items()):     # am Mac umbenannt oder verschoben: dasselbe Dokument, kein zweites
        alt = next((k for k, s in texte.items() if k not in mac and s["id"] in hier and zusammen(s["seiten"]) == lies_mac(p)), None)
        if alt: texte[name] = texte.pop(alt); del offene[name]; melde(f"{alt}: heißt am Mac jetzt {name}")
    # Ruhe heißt: nichts geschrieben, kein Dokument geöffnet oder umgeblättert, keine Folio-Seite benutzt
    if (offene or not ordner) and not jung(RUHE_NEU) and not any(int(z) for z in g(
            f"cd {X} && find . {SEITE} -maxdepth 1 \\( -name '*.metadata' -o -name '*.content' -o -path {SEITE} \\) -mmin -{RUHE_NEU} 2>/dev/null | wc -l; pidof start.sh | wc -w").split()):
        dazu = {}
        if not ordner:
            ordner = str(uuid.uuid4()); neu[f"{ordner}.metadata"], neu[f"{ordner}.content"] = js(metadaten(ORDNER, "", "CollectionType")), b"{}"
        for name, p in offene.items():
            m = lies_mac(p); seiten = in_seiten(m); assert zusammen(seiten) == m
            i, ids = str(uuid.uuid4()), [str(uuid.uuid4()) for _ in seiten]
            for s, x in zip(ids, umwandeln(schreiben=[t for t, _ in seiten])): neu[f"{i}/{s}.rm"] = base64.b64decode(x)
            md = metadaten(p.stem, ordner)
            neu[f"{i}.metadata"], neu[f"{i}.content"] = js(md), js(inhalt(ids))
            dazu[name] = {"id": i, "ids": ids, "seiten": seiten, "zeit": md["lastModified"]}
            melde(f"{name}: neu aufs reMarkable ({len(ids)} Seiten)")
        if neu and not PROBE:
            einspielen(g, als_tar(neu), neustart=True)
            texte.update(dazu)
    stand["lauf"] = beginn
    merke()


if __name__ == "__main__":
    main()
