"""Baut fremdwoerter.db aus den FreeDict-Paketen (Englisch, Französisch, Latein -> Deutsch; GPL).

    python3 fremdwoerter.py <ordner mit eng-deu, fra-deu, lat-deu> <ziel.db>

Die Ordner sind ausgepackte Debian-Pakete dict-freedict-*.
"""
import collections
import gzip
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path

ZEICHEN = {z: i for i, z in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/")}
KOPF = re.compile(r"^(?P<wort>.*?)(?: (?P<laut>/[^/]+/))?(?P<rest>(?: [/(<].*)?)$")
ART = {"n": "Substantiv", "v": "Verb", "adj": "Adjektiv", "adv": "Adverb", "prep": "Präposition", "conj": "Konjunktion", "pron": "Pronomen"}
MARKEN = re.compile(r"\s*<[^>]*>")


def zahl(t):
    n = 0
    for z in t:
        n = n * 64 + ZEICHEN[z]
    return n


def schluessel(t):
    t = unicodedata.normalize("NFD", t.casefold().replace("’", "'").replace("œ", "oe").replace("æ", "ae"))
    return "".join(z for z in t if not unicodedata.combining(z)).strip()


def lies(ordner, sprache):
    d = Path(ordner) / f"{sprache}-deu/usr/share/dictd/freedict-{sprache}-deu"
    roh = gzip.decompress(Path(f"{d}.dict.dz").read_bytes())
    gesehen = set()
    for zeile in Path(f"{d}.index").read_text("utf-8").splitlines():
        wort, start, laenge = zeile.split("\t")[:3]
        if wort.startswith("00database") or (start, laenge) in gesehen:
            continue
        gesehen.add((start, laenge))
        a, n = zahl(start), zahl(laenge)
        zeilen = roh[a:a + n].decode("utf-8", "replace").split("\n")
        k = KOPF.match(zeilen[0].strip())
        kopf = k["wort"].strip()
        if not kopf or len(kopf) > 60 or len(kopf.split()) > 4:
            continue
        arten = re.findall(r"<([^>]*)>\s*$", k["rest"])
        art = next((ART[x.strip()] for x in (arten[0].split(",") if arten else []) if x.strip() in ART), "")
        sinne = []
        for z in zeilen[1:]:
            t = z.strip()
            if not t:
                continue
            if t.startswith("see:"):
                continue
            elif re.match(r"(Note|Synonyms?|Antonyms?|Cross-ref\w*)\b", t) or t.startswith(('"', "(see")) or z.startswith("      "):
                continue
            else:
                t = re.sub(r"\s+", " ", MARKEN.sub("", t)).strip(" ,;")
                t = re.sub(r"^\d+\.\s*", "", t)
                if t:
                    sinne.append(t)
        if sinne:
            yield schluessel(kopf), kopf, (k["laut"] or "").strip("/"), art, sinne


def kern(sinn):
    """Erstes deutsches Wort ohne Zusätze, für die Reihenfolge."""
    t = re.sub(r"\[[^\]]*\]|\([^)]*\)", "", sinn).split(",")[0]
    return t.strip()


def main(ordner, ziel):
    Path(ziel).unlink(missing_ok=True)
    db = sqlite3.connect(ziel)
    db.execute("CREATE TABLE w(sprache TEXT, k TEXT, kopf TEXT, laut TEXT, art TEXT, sinne TEXT)")
    for kurz, sprache in ("en", "eng"), ("fr", "fra"), ("la", "lat"):
        eintraege = list(lies(ordner, sprache))
        haeufig = collections.Counter(kern(s) for *_, sinne in eintraege for s in sinne)
        nach = collections.defaultdict(list)
        for k, kopf, laut, art, sinne in eintraege:
            nach[k, kopf].append((laut, art, sinne))
        n = 0
        for (k, kopf), alle in nach.items():
            # Unmarkierte und geläufige Übersetzungen zuerst: die Quelle ist nach dem Deutschen geordnet
            sinne = dict.fromkeys(s for *_, x in alle for s in x)
            sinne = sorted(sinne, key=lambda s: (s.startswith("["), -haeufig[kern(s)]))[:12]
            laut = next((x[0] for x in alle if x[0]), "")
            art = ", ".join(dict.fromkeys(x[1] for x in alle if x[1]))
            db.execute("INSERT INTO w VALUES(?,?,?,?,?,?)", (kurz, k, kopf, laut, art, "\n".join(sinne)))
            n += 1
        print(kurz, n)
    db.execute("CREATE INDEX i ON w(k)")
    db.commit()
    db.execute("VACUUM")


if __name__ == "__main__":
    main(*sys.argv[1:])
