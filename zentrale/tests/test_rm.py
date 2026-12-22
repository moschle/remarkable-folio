import sys
from io import BytesIO
from pathlib import Path

import pytest
from rmscene import read_blocks, read_tree, simple_text_document, write_blocks
from rmscene.crdt_sequence import CrdtSequence, CrdtSequenceItem
from rmscene.scene_items import ParagraphStyle as P
from rmscene.scene_stream import RootTextBlock
from rmscene.tagged_block_common import CrdtId, LwwValue
from rmscene.text import TextDocument

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rm

PROBEN = Path(__file__).parent / "rm"
FORMAT = (PROBEN / "Normal_A_stroke_2_layers_v3.3.2.rm").read_bytes()
ABSAETZE = (PROBEN / "Bold_Heading_Bullet_Normal.rm").read_bytes()
GELOESCHT = (PROBEN / "With_SceneInfo_Block.rm").read_bytes()
REST = (PROBEN / "test-crdt-ordering.rm").read_bytes()


def seite(text):
    f = BytesIO()
    write_blocks(f, simple_text_document(text))
    return f.getvalue()


def absaetze(b):
    doc = TextDocument.from_scene_item(read_tree(BytesIO(b)).root_text)
    return [(p.style.value, [(s.s, s.properties["font-weight"], s.properties["font-style"]) for s in p.contents])
            for p in doc.contents]


def bloecke(b):
    """Rohbytes aller Blöcke außer dem Text."""
    aus, p = [], 43
    while p < len(b):
        n = int.from_bytes(b[p:p + 4], "little")
        if b[p + 7] != rm.TEXTBLOCK:
            aus.append(b[p:p + 8 + n])
        p += 8 + n
    return aus


def test_lesen():
    assert rm.text(ABSAETZE) == "A\nnew line\nB is a letter of the alphabet\nC"
    assert rm.text(REST) == "A12_Z"


@pytest.mark.parametrize("alt,neu", [
    ("zweite Satz", "dritte Satz"), ("Der erste", "Ein"), ("Ende.", "Schluss."), ("Satz steht", "Satz, der steht"),
    (" hier", ""), ("Der erste", "Hier: Der erste"), ("Ende.", "Ende. Mehr."), ("hier.\nAm", "hier. Am"), ("Am Ende", "Am\nEnde"),
    ("Am Ende.", "در پایان."), ("Der erste Satz. Der zweite Satz steht hier.\nAm Ende.", "")])
def test_ersetzen(alt, neu):
    t = "Der erste Satz. Der zweite Satz steht hier.\nAm Ende."
    a = seite(t)
    b = rm.ersetze(a, alt, neu)
    assert rm.text(b) == t.replace(alt, neu)
    assert bloecke(a) == bloecke(b)
    ids = [i for i, _ in rm._zeichen(read_tree(BytesIO(b)).root_text.items.sequence_items())]
    assert len(ids) == len(set(ids))


def test_nicht_eindeutig():
    for alt in ("gibt es nicht", "a", "", "aa"):
        with pytest.raises(rm.NichtEindeutig):
            rm.ersetze(seite("aaa b"), alt, "x")
    with pytest.raises(rm.NichtEindeutig):
        rm.ersetze(seite("")[:43], "a", "b")
    with pytest.raises(ValueError):
        rm.ersetze(seite("eins"), "eins", "😀")


def test_formate_und_striche_bleiben():
    b = rm.ersetze(FORMAT, "bold", "wirklich fett")
    vorher, nachher = absaetze(FORMAT), absaetze(b)
    assert rm.text(b) == rm.text(FORMAT).replace("bold", "wirklich fett")
    assert [(s, [f[1:] for f in l]) for s, l in vorher] == [(s, [f[1:] for f in l]) for s, l in nachher]
    assert ("wirklich fett", "bold", "normal") in nachher[2][1]
    assert bloecke(FORMAT) == bloecke(b) and len(bloecke(b)) > 5


def test_ueber_formatwechsel():
    b = rm.ersetze(FORMAT, "Normal bold italic", "Anders ganz kursiv")
    assert "Anders ganz kursiv" in rm.text(b)
    assert [s for s, _ in absaetze(b)] == [s for s, _ in absaetze(FORMAT)]


def test_zwei_autoren_und_loeschmarken():
    b = rm.ersetze(ABSAETZE, "B is a letter", "B ist ein Buchstabe")
    assert rm.text(b) == "A\nnew line\nB ist ein Buchstabe of the alphabet\nC"
    assert [s for s, _ in absaetze(b)] == [P.BOLD, P.HEADING, P.BULLET, P.PLAIN]
    c = rm.ersetze(rm.ersetze(GELOESCHT, "Test text", "Ein Text"), "Ein Text", "Test text")
    assert rm.text(c) == rm.text(GELOESCHT)


def test_unbekannte_daten_bleiben():
    b = rm.ersetze(REST, "12", "3")
    assert rm.text(b) == "A3_Z"
    stuecke = [[x.extra_data for x in read_blocks(BytesIO(d))] for d in (REST, b)]
    assert stuecke[0] == stuecke[1] and any(stuecke[0])


def test_neuer_punkt_erbt_stil():
    b = rm.ersetze(ABSAETZE, "of the alphabet", "of\nthe alphabet")
    assert [s for s, _ in absaetze(b)] == [P.BOLD, P.HEADING, P.BULLET, P.BULLET, P.PLAIN]


def test_viele_aenderungen_nacheinander():
    import random
    z = random.Random(4)
    worte = "der die das ein Haus Baum کتاب خوب läuft über, und. \n".split(" ")
    for grund in (seite("Anfang " + " ".join(z.choices(worte, k=60)) + " Ende"), FORMAT, ABSAETZE):
        b, t = grund, rm.text(grund)
        for _ in range(60):
            von = z.randrange(len(t))
            alt = t[von:von + z.randrange(1, 30)]
            if rm.anzahl(t, alt) != 1:
                continue
            neu = " ".join(z.choices(worte, k=z.randrange(5)))
            b, t = rm.ersetze(b, alt, neu), t.replace(alt, neu)
            if not t:
                break
            assert rm.text(b) == t
        assert bloecke(b) == bloecke(grund)


def test_neue_nummern_ueber_allen_alten():
    f = BytesIO()
    bl = list(simple_text_document("eins zwei"))
    w = next(b for b in bl if isinstance(b, RootTextBlock)).value
    w.items = CrdtSequence([CrdtSequenceItem(CrdtId(1, 16), CrdtId(0, 0), CrdtId(0, 0), 0, "eins zwei")])
    w.styles[CrdtId(0, 0)] = LwwValue(CrdtId(1, 900), P.HEADING)
    write_blocks(f, bl)
    b = rm.ersetze(f.getvalue(), "zwei", "drei")
    neu = [i for i in read_tree(BytesIO(b)).root_text.items.sequence_items() if i.value == "drei"]
    assert neu[0].item_id.part2 > 900
