"""Baut woerter.dat, das Wörterbuch auf dem Gerät für das Nachschlagen ohne Netz (geraet/bote/woerter.go).

    python3 taschenwoerterbuch.py <de-extract.jsonl.gz> <ziel>

Deutsch: deutsches Wiktionary (kaikki.org/dictionary/downloads/de/, CC BY-SA). Englisch, Französisch, Latein: fremdwoerter.db
(FreeDict, GPL). Persisch: woerterbuch.json.gz (Wiktionary, CC BY-SA). Beugungsformen: Wiktionary und simplemma (MIT).

Aufbau: "FOLIOWB1", dann Blöcke (deflate) mit sortierten Zeilen, dann das Verzeichnis (deflate, Zeilen "sprache TAB erster
Schlüssel TAB Anfang TAB Länge"), dann dessen Anfang als 8 Bytes (big endian). Zeilen:
    schlüssel TAB E TAB kopf TAB laut TAB art TAB sinn US sinn ...      Eintrag
    schlüssel TAB F TAB grundform US grundform ... TAB schreibweise     gebeugte Form (Bären, nicht baren)
"""
import collections
import gzip
import itertools
import json
import lzma
import multiprocessing
import pickle
import re
import sqlite3
import struct
import subprocess
import sys
import zlib
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parent), str(HIER)]
from fremdwoerter import schluessel  # noqa: E402

BLOCK, SINNE, LANG = 24_000, 8, 260
OHNE = {"Nachname", "Vorname", "Straßenname", "Buchstabe"}


def sauber(t):
    return re.sub(r"\s+", " ", str(t).replace("\x1f", " ")).strip()


def kurz(t):
    t = sauber(re.sub(r"\s*\^\([^)]*\)", "", str(t)))      # Verweise auf andere Bedeutungen
    return t if len(t) <= LANG else t[:LANG].rsplit(" ", 1)[0] + " …"


def eintrag(zeile):
    """Eine Zeile Wiktionary -> (wort, laut, art, [sinn], [form], [grundform])"""
    d = json.loads(zeile)
    if d.get("lang_code") != "de":
        return None
    sinne, grund = [], []
    for s in d["senses"]:
        tags = s.get("tags") or []
        grund += [x["word"] for x in s.get("form_of", []) if x.get("word")]
        if "form-of" in tags or "no-gloss" in tags or not s.get("glosses"):
            continue
        roh = ", ".join(s.get("raw_tags") or [])
        sinne.append(kurz((roh + ": " if roh else "") + s["glosses"][-1]))
    art = d.get("pos_title") or ""
    if art in OHNE:
        return None
    laut = next((x["ipa"] for x in d.get("sounds", []) if x.get("ipa")), "").strip("[]/")
    formen = [x["form"] for x in d.get("forms", []) if x.get("form")] if sinne else []
    return d["word"], laut, art if art != "unknown" else "", sinne, formen, grund


def deutsch(datei):
    eintraege, formen = {}, collections.defaultdict(dict)
    zcat = subprocess.Popen(["zcat", datei], stdout=subprocess.PIPE)
    vor = subprocess.Popen(["grep", "-a", "-F", '"lang_code": "de", "lang": "Deutsch", "senses"'], stdin=zcat.stdout, stdout=subprocess.PIPE)
    with multiprocessing.Pool() as pool:
        for e in pool.imap(eintrag, vor.stdout, 2000):
            if not e:
                continue
            wort, laut, art, sinne, eigene, grund = e
            if sinne:
                alt = eintraege.setdefault(wort, [laut, [], []])
                alt[1] += [a for a in [art] if a and a not in alt[1]]
                alt[2] += [s for s in sinne if s not in alt[2]]
            for f in eigene:
                if " " not in f and len(f) > 1 and not f.endswith("."):
                    formen[f][wort] = 1
            for g in grund:
                formen[wort][g] = 1
    return [(schluessel(w), w, laut, ", ".join(a), s) for w, (laut, a, s) in eintraege.items()], formen, schluessel


def fremd(sprache):
    db = sqlite3.connect(f"file:{HIER.parent / 'fremdwoerter.db'}?mode=ro", uri=True)
    e = [(k, kopf, laut, art, sinne.split("\n")) for k, kopf, laut, art, sinne in
         db.execute("SELECT k, kopf, laut, art, sinne FROM w WHERE sprache=?", (sprache,))]
    return e, simplemma_formen(sprache, [x[1] for x in e]), schluessel


# Regelmäßige Formen stehen in simplemma nicht im Wörterbuch, es leitet sie ab. Hier entstehen sie aus den Grundformen
# und bleiben, wenn simplemma sie auf dieselbe zurückführt.
ENDUNGEN = {"en": [("", "s"), ("", "es"), ("", "ed"), ("", "ing"), ("", "er"), ("", "est"), ("", "ly"), ("e", "ed"), ("e", "ing"), ("e", "er"), ("e", "est"),
                   ("y", "ies"), ("y", "ied"), ("y", "ier"), ("y", "iest")],
            "fr": [("", "s"), ("", "x"), ("", "e"), ("", "es"), ("al", "aux"), ("eux", "euse"), ("eux", "euses"), ("if", "ive"), ("if", "ives"),
                   ("er", "ère"), ("er", "ères"), ("en", "enne"), ("en", "ennes"), ("el", "elle"), ("el", "elles")]
            + [("er", x) for x in "e es ons ez ent ais ait ions iez aient ai as a âmes èrent é ée és ées ant erai eras era erons erez eront erais erait eraient".split()]
            + [("ir", x) for x in "is it issons issez issent issais issait issaient issant i ie ies irent ira iront irait".split()],
            "la": [], "fa": []}


def simplemma_formen(sprache, koepfe=()):
    import simplemma
    from simplemma.strategies.dictionaries.dictionary_factory import DEFAULT_DICTIONARY_FACTORY
    aus = {f: {g: 1} for f, g in DEFAULT_DICTIONARY_FACTORY.get_dictionary(sprache).items()}
    for kopf in koepfe:
        if " " in kopf or len(kopf) < 3:
            continue
        neu = [kopf[:len(kopf) - len(weg)] + dazu for weg, dazu in ENDUNGEN[sprache] if kopf.endswith(weg)]
        if sprache == "en" and re.search(r"[^aeiou][aeiou][bdglmnprt]$", kopf):
            neu += [kopf + kopf[-1] + x for x in ("ed", "ing", "er", "est")]
        for f in neu:
            if f not in aus and simplemma.lemmatize(f, lang=sprache) == kopf:
                aus[f] = {kopf: 1}
    return aus


def persisch():
    from persisch import eben
    d = json.loads(gzip.decompress((HIER.parent / "woerterbuch.json.gz").read_bytes()))
    e = [(eben(w), w, next((x[1] for x in alle if x[1]), ""), "", list(dict.fromkeys(b for x in alle for b in x[2])))
         for w, alle in d["woerter"].items()]
    formen = collections.defaultdict(dict, {f: dict(g) for f, g in simplemma_formen("fa").items()})
    for f, w in d["formen"].items():
        formen[f] = {w: 1} | formen[f]
    return e, formen, eben


def zeilen(eintraege, formen, schl):
    da = {kopf for _, kopf, *_ in eintraege}
    aus = [(k, 0, nr, "\t".join([k, "E", sauber(kopf), sauber(laut), sauber(art), "\x1f".join(map(kurz, sinne[:SINNE]))]))
           for nr, (k, kopf, laut, art, sinne) in enumerate(eintraege) if k and sinne]
    nach = collections.defaultdict(dict)
    for f, grund in formen.items():
        for g in grund:
            if g in da and schl(g) != (k := schl(f)) and k:
                nach[k, sauber(f)][g] = 1
    aus += [(k, 1, nr, f"{k}\tF\t" + "\x1f".join(map(sauber, list(g)[:4])) + "\t" + f) for nr, ((k, f), g) in enumerate(nach.items())]
    aus.sort(key=lambda z: (z[0].encode(), *z[1:3]))      # Go vergleicht Bytes
    return aus


def main(datei, ziel):
    verzeichnis = []
    with open(ziel, "wb") as f:
        f.write(b"FOLIOWB1")
        for sprache, quelle in (("de", lambda: deutsch(datei)), ("en", lambda: fremd("en")), ("fr", lambda: fremd("fr")),
                                ("la", lambda: fremd("la")), ("fa", persisch)):
            e, formen, schl = quelle()
            alle, anfang, block, erster = zeilen(e, formen, schl), f.tell(), [], None

            def ab():
                z = zlib.compressobj(9, zlib.DEFLATED, -15)
                roh = z.compress("\n".join(block).encode()) + z.flush()
                verzeichnis.append(f"{sprache}\t{erster}\t{f.tell()}\t{len(roh)}")
                f.write(roh)
            groesse = 0
            for k, gruppe in itertools.groupby(alle, key=lambda z: z[0]):     # ein Schlüssel steht immer ganz in einem Block
                if groesse > BLOCK:
                    ab()
                    block, groesse, erster = [], 0, None
                erster = k if erster is None else erster
                for z in gruppe:
                    block.append(z[3])
                    groesse += len(z[3])
            ab()
            print(sprache, len(e), "Einträge", len(alle) - len(e), "Formen", (f.tell() - anfang) // 1024, "kB")
        ort = f.tell()
        z = zlib.compressobj(9, zlib.DEFLATED, -15)
        f.write(z.compress("\n".join(verzeichnis).encode()) + z.flush())
        f.write(struct.pack(">Q", ort))


if __name__ == "__main__":
    main(*sys.argv[1:])
