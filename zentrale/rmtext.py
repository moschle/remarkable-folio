"""Getippter Text einer .rm-Seite als Markdown."""
from io import BytesIO

from rmscene import read_tree
from rmscene.scene_items import ParagraphStyle as P
from rmscene.tagged_block_common import CrdtId
from rmscene.text import TextDocument

ZEICHEN = {P.HEADING: "# ", P.BOLD: "## ", P.BULLET: "- ", P.BULLET2: "  - ", P.CHECKBOX: "- [ ] ", P.CHECKBOX_CHECKED: "- [x] "}


def lies(daten: bytes) -> str | None:
    """Jeder Absatz des Geräts eine Zeile. None: Seite ohne getippten Text."""
    wurzel = read_tree(BytesIO(daten)).root_text
    if wurzel is None:
        return None
    absaetze = TextDocument.from_scene_item(wurzel).contents
    # rmscene übergeht einen leeren ersten Absatz
    zeilen = [""] if absaetze and absaetze[0].start_id != CrdtId(0, 0) else []
    for absatz in absaetze:
        t = ""
        for s in absatz.contents:
            kern = s.s.strip()
            if not kern:
                t += s.s
                continue
            stern = "*" * ((s.properties.get("font-style") == "italic") + 2 * (s.properties.get("font-weight") == "bold"))
            links, rechts = s.s[:len(s.s) - len(s.s.lstrip())], s.s[len(s.s.rstrip()):]
            t += links + stern + kern + stern + rechts
        zeilen.append((ZEICHEN.get(absatz.style.value, "") if t else "") + t)
    return "\n".join(zeilen)
