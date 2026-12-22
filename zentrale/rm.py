"""Text in .rm-Seiten (Format v6) lesen und eine Stelle ändern, ohne den Rest anzufassen.

Geschrieben wird nur der Textblock, und darin nur die berührten Läufe. Alles andere bleibt Byte für Byte stehen,
auch was rmscene nicht kennt.
"""
import difflib
import logging
import re
import unicodedata
from dataclasses import fields, is_dataclass
from io import BytesIO

from rmscene import read_blocks, read_tree
from rmscene import scene_items as si
from rmscene.crdt_sequence import CrdtSequence, CrdtSequenceItem
from rmscene.scene_stream import (RootTextBlock, UnreadableBlock, text_format_from_stream, text_format_to_stream,
                                  text_item_from_stream, text_item_to_stream)
from rmscene.tagged_block_common import CrdtId, LwwValue
from rmscene.tagged_block_reader import TaggedBlockReader
from rmscene.tagged_block_writer import TaggedBlockWriter
from rmscene.text import expand_text_items

logging.getLogger("rmscene").setLevel(logging.CRITICAL)
ENDE = CrdtId(0, 0)
TEXTBLOCK = RootTextBlock.BLOCK_TYPE
KOPF = 8  # Länge (4), 0, min, aktuell, Art


class NichtEindeutig(ValueError):
    """Die gesuchte Stelle steht nicht genau einmal auf der Seite."""


class Abweichung(ValueError):
    """Die geänderte Seite stimmt nicht mit dem erwarteten Text überein."""


def rtl(text: str) -> bool:
    for z in text:
        art = unicodedata.bidirectional(z)
        if art in ("R", "AL"):
            return True
        if art == "L":
            return False
    return False


def anzahl(text: str, teil: str) -> int:
    return len(re.findall(f"(?={re.escape(teil)})", text)) if teil else 0


def _zeichen(items) -> list[tuple[CrdtId, str | int]]:
    """Alle Zeichen in Reihenfolge; gelöschte sind "", Formatwechsel sind Zahlen."""
    folge = CrdtSequence(expand_text_items(i for i in items if i.value != "" or i.deleted_length))
    return list(folge.items())


def _sichtbar(zeichen) -> str:
    return "".join(z for _, z in zeichen if isinstance(z, str))


def text(rm: bytes) -> str:
    wurzel = read_tree(BytesIO(rm)).root_text
    return _sichtbar(_zeichen(wurzel.items.sequence_items())) if wurzel else ""


def _hoechste(x) -> int:
    if isinstance(x, CrdtId):
        return x.part2
    if isinstance(x, CrdtSequence):
        return max(map(_hoechste, x.sequence_items()), default=0)
    if isinstance(x, CrdtSequenceItem):
        laenge = x.deleted_length or (len(x.value.encode("utf-16-le")) // 2 if isinstance(x.value, str) else 1)
        return max(x.item_id.part2 + max(laenge, 1) - 1, x.left_id.part2, x.right_id.part2, _hoechste(x.value))
    if isinstance(x, dict):
        return max((max(_hoechste(k), _hoechste(v)) for k, v in x.items()), default=0)
    if is_dataclass(x):
        return max((_hoechste(getattr(x, f.name)) for f in fields(x) if f.name != "points"), default=0)
    return 0


def _naechste_nummer(rm: bytes) -> int:
    hoechste, unbekannt = 0, False
    for b in read_blocks(BytesIO(rm)):
        hoechste = max(hoechste, _hoechste(b))
        unbekannt |= isinstance(b, UnreadableBlock)
    # Unlesbare Blöcke können höhere Nummern enthalten, daher dann mit Abstand
    return hoechste + (10_000 if unbekannt else 1)


def _aenderungen(alt: str, neu: str):
    """Kleinste wortweise Änderungen: (von, bis, neuer Text) in Zeichen von alt."""
    a, b = re.findall(r"\w+|\s|[^\w\s]", alt), re.findall(r"\w+|\s|[^\w\s]", neu)
    stellen = [0]
    for t in a:
        stellen.append(stellen[-1] + len(t))
    for art, a0, a1, b0, b1 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if art != "equal":
            yield stellen[a0], stellen[a1], "".join(b[b0:b1])


def _lies_textblock(rm: bytes):
    """Lage des Textblocks, seine Läufe und Stile, jeweils mit den Originalbytes."""
    leser = TaggedBlockReader(BytesIO(rm))
    leser.read_header()
    fund = None
    while True:
        with leser.read_block() as info:
            if info is None:
                break
            if info.block_type != TEXTBLOCK:
                continue
            if fund:
                raise ValueError("Seite hat mehrere Textblöcke")
            d, laeufe, stile = leser.data, [], []
            leser.read_id(1)
            with leser.read_subblock(2) as innen:
                with leser.read_subblock(1), leser.read_subblock(1):
                    for _ in range(d.read_varuint()):
                        p = d.tell()
                        item = text_item_from_stream(leser)
                        laeufe.append((item, rm[p:d.tell()]))
                with leser.read_subblock(2), leser.read_subblock(1):
                    for _ in range(d.read_varuint()):
                        p = d.tell()
                        stil = text_format_from_stream(leser)
                        stile.append((stil, rm[p:d.tell()]))
            rest = innen.offset + innen.size
            fund = info.offset, info.size, laeufe, stile, rm[rest:info.offset + info.size]
    if not fund:
        raise NichtEindeutig("Seite ohne Text")
    return fund


def _schreibe_textblock(rm, lage, laeufe, stile):
    beginn, groesse, _, _, rest = lage
    puffer = BytesIO()
    w = TaggedBlockWriter(puffer)
    w.write_id(1, ENDE)
    with w.write_subblock(2):
        with w.write_subblock(1), w.write_subblock(1):
            w.data.write_varuint(len(laeufe))
            for item, roh in laeufe:
                w.data.write_bytes(roh) if roh else text_item_to_stream(item, w)
        with w.write_subblock(2), w.write_subblock(1):
            w.data.write_varuint(len(stile))
            for (zeichen, wert), roh in stile:
                w.data.write_bytes(roh) if roh else text_format_to_stream(zeichen, wert, w)
    neu = puffer.getvalue() + rest
    kopf = len(neu).to_bytes(4, "little") + rm[beginn - 4:beginn]
    return rm[:beginn - KOPF] + kopf + neu + rm[beginn + groesse:]


def _teile(item, roh, schnitte, weg):
    """Einen Lauf an den Schnittstellen teilen; Zeichen aus weg werden zu Löschmarken."""
    if not isinstance(item.value, str) or not item.value:
        return [(item, roh)]
    n, autor, erste = len(item.value), item.item_id.part1, item.item_id.part2
    tot = [CrdtId(autor, erste + i) in weg for i in range(n)]
    grenzen = [i for i in range(1, n) if tot[i] != tot[i - 1] or CrdtId(autor, erste + i) in schnitte]
    if not grenzen and not tot[0]:
        return [(item, roh)]
    if len(item.value.encode("utf-16-le")) != 2 * n:
        raise ValueError("Der Lauf enthält Zeichen, deren Zählung am Gerät nicht gesichert ist")
    stuecke = []
    for a, b in zip([0, *grenzen], [*grenzen, n]):
        links = item.left_id if a == 0 else CrdtId(autor, erste + a - 1)
        stuecke.append((CrdtSequenceItem(CrdtId(autor, erste + a), links, item.right_id,
                                         b - a if tot[a] else 0, "" if tot[a] else item.value[a:b]), None))
    return stuecke


def ersetze(rm: bytes, alt: str, neu: str) -> bytes:
    # Bei gleichzeitig Getipptem aus zwei Quellen ist die Reihenfolge am Einschub nicht immer eindeutig
    for hinter, nachbar in ((False, "links"), (False, "rechts"), (True, "links")):
        try:
            return _ersetze(rm, alt, neu, hinter, nachbar)
        except Abweichung as e:
            fehler = e
    raise fehler


def _ersetze(rm, alt, neu, hinter, nachbar):
    lage = _lies_textblock(rm)
    laeufe, stile = lage[2], lage[3]
    zeichen = _zeichen(i for i, _ in laeufe)
    vorher = _sichtbar(zeichen)
    if anzahl(vorher, alt) != 1:
        raise NichtEindeutig("Die Stelle steht nicht genau einmal auf der Seite")
    if alt == neu:
        return rm
    neu = neu.replace("\r\n", "\n").replace("\r", "\n")
    if any(ord(z) > 0xFFFF or (ord(z) < 32 and z not in "\n\t") for z in neu):
        raise ValueError("Der neue Text enthält Zeichen, die das Gerät nicht sicher darstellt")

    start = vorher.index(alt)
    lagen = [i for i, (_, z) in enumerate(zeichen) if isinstance(z, str) and z]
    ids = [i for i, _ in zeichen]
    nummer = _naechste_nummer(rm)
    autoren = [i.part1 for i in ids if i.part1]
    stil_von = {z: w for (z, w), _ in stile}
    weg, schnitte, einschub, neue_stile = set(), set(), {}, []

    for von, bis, ersatz in _aenderungen(alt, neu):
        von, bis = von + start, bis + start
        weg.update(ids[i] for i in lagen[von:bis])
        if not ersatz:
            continue
        # Ersetzen: am ersten gelöschten Zeichen (oder hinter dem letzten), sonst direkt hinter dem Zeichen davor
        if bis > von and hinter:
            ort = lagen[bis - 1] + 1
        elif bis > von or von == 0 or vorher[von - 1] == "\n" and von < len(lagen):
            ort = lagen[von] if von < len(lagen) else len(ids)
        else:
            ort = lagen[von - 1] + 1
        links = ids[ort - 1] if ort else ENDE
        rechts = ids[ort] if ort < len(ids) else ENDE
        a, b = (links, rechts) if nachbar == "links" else (rechts, links)
        autor = a.part1 or b.part1 or (autoren[0] if autoren else 1)
        item = CrdtSequenceItem(CrdtId(autor, nummer), links, rechts, 0, ersatz)
        einschub[rechts] = item
        schnitte.add(rechts)
        umbruch = vorher.rfind("\n", 0, von)
        absatz = stil_von.get(ids[lagen[umbruch]] if umbruch >= 0 else ENDE)
        umbrueche = [CrdtId(autor, nummer + i) for i, z in enumerate(ersatz) if z == "\n"]
        nummer += len(ersatz)
        if absatz and absatz.value not in (si.ParagraphStyle.PLAIN, si.ParagraphStyle.HEADING):
            for u in umbrueche:
                neue_stile.append(((u, LwwValue(CrdtId(autor, nummer), absatz.value)), None))
                nummer += 1

    ergebnis = []
    for item, roh in laeufe:
        for stueck in _teile(item, roh, schnitte, weg):
            if davor := einschub.pop(stueck[0].item_id, None):
                ergebnis.append((davor, None))
            ergebnis.append(stueck)
    # Übrig bleibt höchstens Text am Ende oder vor einer Löschmarke mitten im Lauf
    ergebnis += [(item, None) for item in einschub.values()]

    fertig = _schreibe_textblock(rm, lage, ergebnis, stile + neue_stile)
    _pruefe(fertig, vorher[:start] + neu + vorher[start + len(alt):], ids, weg)
    return fertig


def _pruefe(rm, erwartet, ids, weg):
    try:
        nachher = _zeichen(read_tree(BytesIO(rm)).root_text.items.sequence_items())
    except ValueError as e:
        raise Abweichung(str(e)) from e
    alte = set(ids)
    if (_sichtbar(nachher) != erwartet or [i for i, _ in nachher if i in alte] != ids
            or any(z != "" for i, z in nachher if i in weg)):
        raise Abweichung("Die geänderte Seite stimmt nicht mit dem erwarteten Text überein")
