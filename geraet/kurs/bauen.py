"""Baut ../seiten/Kursdaten.js, die Wörter und Sätze der Tippübungen.

    python3 -I bauen.py <de1.xml> <de_50k.txt> <Pilla/src/data/curriculum>

Deutsch: KTouch, "Deutscher Kurs für KTouch" von Markus Frisch (GPL-2.0-or-later, github.com/KDE/ktouch, data/courses/de1.xml),
gesiebt mit der Häufigkeitsliste de_50k.txt (github.com/hermitdave/FrequencyWords, nur zum Sieben, nicht übernommen).
Persisch: Pilla (MIT, (c) 2026 Amin Moniry, github.com/Amin-Moniry/Pilla), wordsFa.ts und textsFa.ts.
"""
import json, os, re, sys
import xml.etree.ElementTree as ET

kurs, haeufig, pilla = sys.argv[1:4]
hier = os.path.dirname(os.path.abspath(__file__))
belegung = open(os.path.join(hier, "../seiten/Belegung.js"), encoding="utf-8").read()
tasten = set(re.sub(r"\\u([0-9a-f]{4})", lambda m: chr(int(m[1], 16)), belegung)) | {"\u200c", " "}

# ---- Deutsch
# Reste aus Übungssilben, Untertiteln und Satzanfängen
WEG = set("""he you nen al la ho ha aha au op el be ben may ken si stu del bay kid pub boy girl yard say men lok tel que pur ver km per ran cent
ten te play dea ange pier ka zig lord new york queen safe city freddy okay mal ganzen folgendes laufenden schreiben schweigen klaren riesen
heck not orten kenn wiedersehen schuld pleite erfolg freund band""".split())
WEG |= {w.capitalize() for w in WEG} | {"Heil", "Hass", "Jude"}
rang = {z.split()[0]: i for i, z in enumerate(open(haeufig, encoding="utf-8"))}
texte = [l.findtext("text") or "" for l in ET.parse(kurs).getroot().iter("lesson")]
alles = "\n".join(texte)
vor = set(re.findall(r"(?<=[a-zäöüß,] )[A-ZÄÖÜ][a-zäöüß]+", alles.replace("\n", " ")))   # groß mitten im Satz: Hauptwort
klein = set(re.findall(r"\b[a-zäöüß]{2,12}\b", alles))
de = [w for w in klein | {v for v in vor if v.lower() not in klein} if 2 <= len(w) <= 12 and rang.get(w.lower(), 10**6) < 9000 and w not in WEG]
de.sort(key=lambda w: (rang[w.lower()], w))
fliess = re.sub(r"(\w)- (?=[a-zäöüß])", r"\1", " ".join(" ".join(t.split()) for t in texte[8:]))
saetze = []
for s in re.findall(r"(?<=[.!?] )[A-ZÄÖÜ][^.!?]{18,75}[.!?](?= )", fliess):
    w = re.findall(r"[A-Za-zÄÖÜäöüß]+", s)
    if re.search(r"\b(z|Dr|\d+)\.$|- [A-ZÄÖÜ]", s) or s.startswith(("Luxem ", "Oktober ein", "März 19", "Stein im", "Präpos")):
        continue                                    # an einer Abkürzung zerschnitten
    if len(w) >= 4 and max(map(len, w)) <= 16 and len(set(w)) > 0.8 * len(w) and set(s) <= set("abcdefghijklmnopqrstuvwxyzäöüßABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÜ ,.;:-?!0123456789"):
        saetze.append(s)
saetze = list(dict.fromkeys(saetze))

# ---- Persisch
def ts(datei, name):
    t = open(os.path.join(pilla, datei), encoding="utf-8").read()
    return t[t.index("export const " + name):].split("\n];" if name != "FA_COMMON" else "`)")[0]
fa = [w for w in ts("wordsFa.ts", "FA_COMMON").split("`")[1].split() if len(w) > 1 and w != "مسؤول"]
halb = [w for w in re.findall(r"'([^']+)'", ts("wordsFa.ts", "FA_ZWNJ_WORDS").split("].map")[0]) if "\u200c" in w]
# in der Vorlage mit falschem Halbabstand; die Vorlage berichtigt sie selbst oder sie gelten als Fehlschreibung
halb = [w for w in halb if w not in ("روزها‌ی", "شما‌ها", "دوست‌ام", "روز‌بخیر", "پرواز‌ها", "دانش‌گاه", "کتاب‌خانه", "شب‌بخیر", "خانه‌ی", "نامه‌ی")]
fs = []
for name in ("FA_SENTENCES", "FA_QUOTES", "FA_PARAGRAPHS"):
    for s in re.findall(r"'([^'\n]+)'", ts("textsFa.ts", name)):
        fs += re.findall(r"[^.؟!؛]+[.؟!؛]»?", s) if name == "FA_PARAGRAPHS" else [s]
fs = [s.strip() for s in fs]
fs = [s for s in fs if 12 <= len(s) <= 80 and set(s) <= tasten and "تایپ" not in s]

aus = {"de": {"worte": list(dict.fromkeys(de)), "saetze": saetze},
       "fa": {"worte": list(dict.fromkeys(fa + halb)), "saetze": list(dict.fromkeys(fs))}}
for k in aus.values():
    for w in k["worte"] + k["saetze"]:
        assert set(w) <= tasten, w
with open(os.path.join(hier, "../seiten/Kursdaten.js"), "w", encoding="utf-8") as f:
    f.write(".pragma library\n// Erzeugt von geraet/kurs/bauen.py. Deutsch: KTouch (Markus Frisch, GPL-2.0-or-later). Persisch: Pilla (Amin Moniry, MIT).\n")
    for s, k in aus.items():
        f.write(f"var {s} = {{\n    worte: {json.dumps(' '.join(k['worte']), ensure_ascii=False)}.split(\" \"),\n    saetze: [\n")
        f.write(",\n".join("        " + json.dumps(x, ensure_ascii=False) for x in k["saetze"]) + "\n    ]\n}\n")
print({s: {n: len(v) for n, v in k.items()} for s, k in aus.items()})
