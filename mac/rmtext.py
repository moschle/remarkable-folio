#!/usr/bin/env python3
"""Text <-> .rm-Seite (rmscene). JSON über stdin/stdout, damit der Abgleich selbst ohne Zusatzpakete läuft.
{"lesen": [base64]} -> [Text|null]    {"schreiben": [Text]} -> [base64]    {"aendern": [[base64|null, Text]]} -> [base64]"""
import base64, io, json, logging, re, sys, uuid
from pathlib import Path
from rmscene import read_tree, simple_text_document, write_blocks
from rmscene import scene_items as si, scene_stream as ss
from rmscene.crdt_sequence import CrdtSequence
from rmscene.tagged_block_common import CrdtId, LwwValue
from rmscene.text import TextDocument

logging.disable(logging.WARNING)
P = si.ParagraphStyle
STILE = [("- [x] ", P.CHECKBOX_CHECKED), ("- [ ] ", P.CHECKBOX), ("## ", P.BOLD), ("# ", P.HEADING), ("- ", P.BULLET)]
ZEICHEN = {s: z for z, s in STILE}


def schreibe(text):
    zeilen, stile = [], []
    for z in text.split("\n"):
        vor, stil = next(((v, s) for v, s in STILE if z.startswith(v) and len(z) > len(v)), ("", P.PLAIN))
        zeilen.append(z[len(vor):]); stile.append(stil)
    roh = "\n".join(zeilen)
    bloecke = list(simple_text_document(roh, uuid.uuid4()))
    wurzel = next(b for b in bloecke if isinstance(b, ss.RootTextBlock)).value
    stil_an, pos = {}, 0
    for i, (z, stil) in enumerate(zip(zeilen, stile)):
        # Ein Absatzstil hängt am Zeilenumbruch davor, beim ersten Absatz am Textanfang
        stil_an[CrdtId(0, 0) if i == 0 else CrdtId(1, 16 + pos - 1)] = LwwValue(timestamp=CrdtId(1, 15), value=stil)
        pos += len(z) + 1
    wurzel.styles = stil_an
    if not roh: wurzel.items = CrdtSequence([])
    f = io.BytesIO(); write_blocks(f, bloecke)
    return f.getvalue()


def lies(daten):
    baum = read_tree(io.BytesIO(daten))
    if baum.root_text is None: return None
    absaetze = TextDocument.from_scene_item(baum.root_text).contents
    # rmscene übergeht einen leeren ersten Absatz
    zeilen = [""] if absaetze and absaetze[0].start_id != CrdtId(0, 0) else []
    for absatz in absaetze:
        teile = []
        for s in absatz.contents:
            t = s.s
            if kern := t.strip():
                l, r = t[:len(t) - len(t.lstrip())], t[len(t.rstrip()):]
                if s.properties.get("font-style") == "italic": kern = f"*{kern}*"
                if s.properties.get("font-weight") == "bold": kern = f"**{kern}**"
                t = l + kern + r
            teile.append(t)
        t = "".join(teile)
        zeilen.append((ZEICHEN.get(absatz.style.value, "") if t else "") + t)
    return "\n".join(zeilen)


def aendere(daten, text):
    """Nur den getippten Text der Seite ändern (rm.py der Zentrale): Handschrift, Markierungen und Auszeichnungen
    bleiben stehen. None, wenn die neue Fassung so nicht entsteht (etwa neue Überschrift) oder rm.py fehlt."""
    try:
        hier = Path(__file__).resolve().parent
        sys.path[:0] = [str(hier), str(hier.parent / "zentrale")]
        import rm
        roh = "\n".join(z[len(next((v for v, _ in STILE if z.startswith(v) and len(z) > len(v)), "")):] for z in text.split("\n"))
        roh = re.sub(r"\*\*(.+?)\*\*|\*(.+?)\*", lambda m: m[1] or m[2], roh)
        d = rm.ersetze(daten, rm.text(daten), roh)
        return d if lies(d) == text else None
    except Exception:
        return None


a = json.load(sys.stdin)
if "lesen" in a:
    erg = [lies(base64.b64decode(x)) for x in a["lesen"]]
else:
    erg = []
    for alt, t in a.get("aendern") or [(None, t) for t in a["schreiben"]]:
        d = alt and aendere(base64.b64decode(alt), t) or schreibe(t)
        if lies(d) != t: sys.exit("Text käme nicht unverändert zurück")
        erg.append(base64.b64encode(d).decode())
json.dump(erg, sys.stdout)
