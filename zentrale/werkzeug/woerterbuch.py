#!/usr/bin/env python3
"""Baut woerterbuch.json.gz aus den Wiktionary-Auszügen von kaikki.org (CC BY-SA 4.0).

    curl https://kaikki.org/dictionary/Persian/kaikki.org-dictionary-Persian.jsonl > fa.jsonl
    curl https://kaikki.org/dewiktionary/raw-wiktextract-data.jsonl.gz | gzip -dc | grep '"fa"' > de.jsonl
    python3 woerterbuch.py fa.jsonl de.jsonl ../woerterbuch.json.gz
"""
import gzip
import json
import re
import sys

ART = {"noun": "Substantiv", "verb": "Verb", "adj": "Adjektiv", "adv": "Adverb", "name": "Name", "intj": "Ausruf", "phrase": "Wendung",
       "prep": "Präposition", "conj": "Konjunktion", "pron": "Pronomen", "num": "Zahlwort", "proverb": "Sprichwort", "particle": "Partikel",
       "det": "Artikelwort", "prefix": "Vorsilbe", "suffix": "Nachsilbe", "character": "Buchstabe", "abbrev": "Abkürzung", "prep_phrase": "Wendung"}
ARABISCH = re.compile(r"[\u0600-\u06ff]")
VOKALE = re.compile(r"[\u064b-\u065f\u0670\u0640\u200e\u200f]")


def eben(t):
    """Eine Schreibweise: ohne Vokalzeichen, persisches Ye und Kaf."""
    return VOKALE.sub("", t).replace("ي", "ی").replace("ى", "ی").replace("ك", "ک").strip()


def zeilen(datei):
    with open(datei, encoding="utf-8") as f:
        for z in f:
            yield json.loads(z)


def haupt(fa, de, ziel):
    woerter, formen, deutsch = {}, {}, {}
    for e in zeilen(fa):
        wort = eben(e["word"])
        if not ARABISCH.search(wort):
            continue
        um = [f["form"] for f in e.get("forms", []) if "romanization" in f.get("tags", [])]
        bed = []
        for s in e.get("senses", []):
            g = " · ".join(s.get("glosses") or [])
            if g and g not in bed:
                bed.append(g)
        beispiele = [[x["text"], x.get("english") or x.get("translation") or ""] for s in e.get("senses", [])
                     for x in s.get("examples", []) if x.get("text") and ARABISCH.search(x["text"]) and len(x["text"]) < 160][:2]
        if bed:
            # zwei Umschriften: erst die klassische, dann die iranische
            woerter.setdefault(wort, []).append([ART.get(e["pos"], ""), um[-1] if um else "", bed[:12], beispiele])
        for f in e.get("forms", []):
            form = eben(f.get("form", ""))
            if form != wort and " " not in form and len(form) > 1 and ARABISCH.search(form) and "table-tags" not in f.get("tags", []):
                formen.setdefault(form, wort)
    for e in zeilen(de):
        if e.get("lang_code") != "de":
            continue
        sinn = {}
        for t in e.get("translations", []):
            if t.get("lang_code") == "fa" and t.get("word") and ARABISCH.search(t["word"]):
                paar = [eben(t["word"]), t.get("roman") or ""]
                l = sinn.setdefault(t.get("sense") or "", [])
                if paar not in l:
                    l.append(paar)
        if sinn:
            deutsch.setdefault(e["word"], []).append([ART.get(e.get("pos"), ""), list(sinn.items())])
    formen = {f: w for f, w in formen.items() if f not in woerter and w in woerter}
    roh = json.dumps({"woerter": woerter, "formen": formen, "deutsch": deutsch}, ensure_ascii=False, separators=(",", ":")).encode()
    with open(ziel, "wb") as f:
        f.write(gzip.compress(roh, 9, mtime=0))
    print(len(woerter), "Wörter,", len(formen), "Formen,", len(deutsch), "deutsche Stichwörter")


if __name__ == "__main__":
    haupt(*sys.argv[1:])
