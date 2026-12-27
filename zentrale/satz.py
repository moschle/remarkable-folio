"""Markdown als gesetztes PDF, in festen Stilen (satz.css). Ohne KI, der Text bleibt, wie er ist."""
import asyncio
import base64
import html as h
import re
from datetime import date
from pathlib import Path

from aiohttp import web
from markdown_it import MarkdownIt
from mdit_py_plugins.footnote import footnote_plugin

from app import Fehler
from rm import rtl
from rmtext import lies

STILE = {"aufsatz": "Aufsatz", "brief": "Brief", "normseite": "Normseite", "korrektur": "Korrektur"}
CSS = Path(__file__).with_name("satz.css")
MONATE = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()
# Kopfangaben: erste Zeilen des Textes ("An: ...") oder YAML-Kopf, wie Obsidian ihn schreibt
ANGABEN = {"titel": "titel", "title": "titel", "untertitel": "untertitel", "subtitle": "untertitel", "autor": "autor",
           "author": "autor", "datum": "datum", "date": "datum", "an": "an", "von": "von", "betreff": "betreff",
           "sprache": "sprache", "lang": "sprache"}
WOERTER = {"de": "der die das und ist nicht ein eine den von mit sich auf für dem", "en": "the and of to is in that it was for with as his on",
           "fr": "le la les et des est une dans que qui pour du pas sur au"}
ANFUEHRUNG = {"de": "„“‚‘", "en": "“”‘’", "fr": ["«\u202f", "\u202f»", "“", "”"]}
BLOCK = re.compile(r"\s*([-*+] |\d{1,2}[.)] |>|\|)")      # Zeilen, die mit der nächsten zusammengehören
GRUSS = re.compile(r"<p>((?:Mit \w+ (?:Gr[uü]|Empfehlung)|(?:Herzlich|Best|Viele|Lieb|Freundlich|Schön)\w* Gr[uü]|Hochachtungsvoll)[^<]*</p>\s*<p>)")
FUSS = re.compile(r"\[\^([^\]\s]+)\](:?)")


def bereit(_):
    return True


def kopf(text):
    """-> ({Angabe: Wert}, übriger Text)"""
    zeilen, angaben = text.lstrip("\n").split("\n"), {}
    if zeilen[0].strip() == "---" and "---" in (z.strip() for z in zeilen[1:]):
        ende = next(i for i, z in enumerate(zeilen[1:], 1) if z.strip() == "---")
        for z in zeilen[1:ende]:
            name, _, wert = z.partition(":")
            if (n := ANGABEN.get(name.strip().lower())) and wert.strip():
                angaben[n] = wert.strip().strip("\"'")
        zeilen = zeilen[ende + 1:]
    while zeilen:
        name, punkt, wert = zeilen[0].replace("*", "").partition(":")
        n = ANGABEN.get(name.strip().lower())
        if zeilen[0].strip() and not (n and punkt):
            break
        if n and wert.strip():
            angaben[n] = wert.strip()
        zeilen.pop(0)
    return angaben, "\n".join(zeilen)


def absaetze(text):
    """Am Gerät ist jede Zeile ein Absatz, in Markdown trennt erst eine Leerzeile."""
    aus, code = [], False
    for z in text.replace("\r\n", "\n").split("\n"):
        zaun = z.lstrip().startswith("```")
        if not code:
            z = z.replace("\t", " ").replace("\u2028", "\\\n")
            z = re.sub(r"!\[\[([^\]|]+)[^\]]*\]\]", r"[Bild: \1]", z)               # Obsidian
            z = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]|]+)\]\]", r"\1", z)
            z = re.sub(r"^(\s*)(\d{3,})\.(?=\s)", r"\1\2\\.", z)                    # "1918. Das Jahr" ist keine Liste
            vor = aus[-1] if aus else ""
            umbruch = vor.endswith(("\\", "  "))
            if vor.strip() and z.strip() and not umbruch and not (BLOCK.match(vor) and (BLOCK.match(z) or z[:1] == " ")):
                aus.append("")
            elif vor.startswith(">") and z.startswith(">") and vor.strip("> ") and not umbruch:
                aus.append(">")
        aus.append(z)
        code ^= zaun
    return "\n".join(aus)


def fussnoten(text):
    """Was nur halb da ist (Verweis ohne Note, Note ohne Verweis), bleibt als Text stehen. -> (Text, Hinweis)"""
    verweise = {m[1] for z in text.split("\n") for m in FUSS.finditer(z) if not (m[2] and m.start() == 0)}
    noten = {m[1] for z in text.split("\n") if (m := FUSS.match(z)) and m[2]}
    lose = verweise ^ noten
    text = "\n".join(re.sub(r"^\[\^", r"\\[^", z) if (m := FUSS.match(z)) and m[2] and m[1] in lose else z for z in text.split("\n"))
    return text, "Fußnote ohne Gegenstück: " + ", ".join(sorted(lose)) if lose else ""


def sprache(text):
    w = re.findall(r"[a-zà-ÿ]+", text.lower())[:4000]
    return max(WOERTER, key=lambda s: sum(x in WOERTER[s].split() for x in w))


def _bild(selbst, tokens, i, optionen, env):
    return h.escape(f"[Bild: {tokens[i].content or tokens[i].attrs.get('src', '')}]")


def _zurueck(selbst, tokens, i, optionen, env):
    """Fußnoten stehen im Satz an ihrer Stelle, WeasyPrint schiebt sie an den Seitenfuß."""
    nr = tokens[i].meta["id"]
    if tokens[i].meta.get("subId"):
        return f'<sup class="wieder">{nr + 1}</sup>'
    note = env["noten"].get(nr, [])
    inhalt = "<br>".join(selbst.render(t.children, optionen, env) for t in note if t.type == "inline")
    ganz = "".join(t.content for t in note)
    return f'<span class="fn"{_richtung(ganz)}>{inhalt}</span>'


def _richtung(text):
    return ' dir="rtl"' if rtl(text) else ""


def umsetzen(text, lang):
    md = MarkdownIt("commonmark", {"html": False, "typographer": True, "quotes": ANFUEHRUNG[lang]})
    md.enable(["table", "strikethrough", "smartquotes"]).disable(["code", "lheading"]).use(footnote_plugin)
    env = {}
    tokens = md.parse(text, env)
    noten, haupt, nr = {}, [], None
    for t in tokens:
        if t.type == "footnote_block_open" or t.type == "footnote_block_close" or t.type == "footnote_anchor":
            continue
        if t.type == "footnote_open":
            nr = t.meta["id"]
            noten[nr] = []
        elif t.type == "footnote_close":
            nr = None
        elif nr is None:
            haupt.append(t)
        else:
            noten[nr].append(t)
    env["noten"] = noten
    for i, t in enumerate(haupt):
        if t.type == "inline" and haupt[i - 1].type in ("paragraph_open", "heading_open", "th_open", "td_open"):
            if rtl(t.content):
                haupt[i - 1].attrSet("dir", "rtl")
            if haupt[i - 1].type == "paragraph_open" and any(k.type == "hardbreak" for k in t.children):
                haupt[i - 1].attrSet("class", "vers")
            if (m := re.match(r"\[([ xX])\] ", t.content)) and i > 1 and haupt[i - 2].type == "list_item_open":
                haupt[i - 2].attrSet("class", "haken")
                t.children[0].content = ("☐" if m[1] == " " else "☑") + t.children[0].content[3:]
    md.add_render_rule("footnote_ref", _zurueck)
    md.add_render_rule("image", _bild)
    return md.renderer.render(haupt, md.options, env)


def _zeilen(wert):
    return "<br>".join(h.escape(z.strip()) for z in re.split(r",| / ", wert) if z.strip())


def datum(heute):
    return f"{heute.day}. {MONATE[heute.month - 1]} {heute.year}"


def seite(name, text, stil, absender="", heute=None):
    """Markdown -> (HTML, Hinweis)"""
    angaben, text = kopf(text)
    if not text.strip():
        raise Fehler(422, f"In „{name}“ steht kein getippter Text.")
    lang = angaben.get("sprache", "")[:2].lower()
    lang = lang if lang in WOERTER else sprache(text)
    text, hinweis = fussnoten(text)
    koerper = umsetzen(absaetze(text), lang)
    feld = lambda n, tag="p": f'<{tag} class="{n}"{_richtung(angaben[n])}>{h.escape(angaben[n])}</{tag}>' if n in angaben else ""
    if stil == "brief":
        von = angaben.get("von") or absender
        if "betreff" not in angaben and (m := re.match(r"\s*<h1[^>]*>(.*?)</h1>", koerper, re.S)):
            betreff, koerper = f'<p class="betreff">{m[1]}</p>', koerper[m.end():]
        else:
            betreff = feld("betreff")
        koerper = GRUSS.sub(r'<p class="gruss">\1', koerper)      # Platz für die Unterschrift
        klein = " · ".join(z.strip() for z in re.split(r",| / ", von) if z.strip())
        vorn = (f'<i class="falz" style="top:105mm"></i><i class="falz" style="top:210mm"></i><i class="falz loch"></i>'
                f'<div class="absender">{_zeilen(von)}</div><div class="fenster"><p class="klein">{h.escape(klein)}</p>'
                f'<p>{_zeilen(angaben.get("an", ""))}</p></div>'
                f'<p class="datum">{h.escape(angaben.get("datum") or datum(heute or date.today()))}</p>{betreff}')
    else:
        # Die Überschrift ganz am Anfang ist der Titel, wenn oben keiner angegeben ist
        if "titel" not in angaben:
            koerper = re.sub(r"\A<h1", '<h1 class="titel"', koerper)
        vorn = feld("titel", "h1") + feld("untertitel") + feld("autor") + feld("datum")
    titel = h.escape(angaben.get("titel") or angaben.get("betreff") or name)
    autor = f'<meta name="author" content="{h.escape(angaben["autor"])}">' if "autor" in angaben else ""
    return (f'<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8"><title>{titel}</title>{autor}</head>'
            f'<body class="{stil}"><header>{vorn}</header><main>{koerper}</main></body></html>'), hinweis


def pdf(name, text, stil, absender=""):
    """-> (PDF, Hinweis)"""
    from weasyprint import CSS as Regeln, HTML
    from weasyprint.urls import URLFetcher
    if stil not in STILE:
        raise Fehler(400, "Diesen Stil gibt es nicht.")
    inhalt, hinweis = seite(name, text, stil, absender)
    grund, _, rest = CSS.read_text("utf-8").partition("/* ---- ")
    regeln = grund + next(t.partition("---- */")[2] for t in rest.split("/* ---- ") if t.startswith(stil))
    nichts = URLFetcher(allowed_protocols=("data",))
    return HTML(string=inhalt, url_fetcher=nichts).write_pdf(stylesheets=[Regeln(string=regeln)]), hinweis


def einrichten(app, optionen, daten: Path):
    async def setze(request):
        d = await request.json()
        name, seiten = d.get("name"), d.get("seiten")
        if not isinstance(name, str) or not isinstance(seiten, list):
            raise Fehler(400, "Anfrage ungültig.")

        def lauf():
            try:
                teile = [lies(base64.b64decode(s["rm"])) for s in seiten]
            except Exception:
                raise Fehler(422, f"„{name}“ ist nicht lesbar.") from None
            text = "\n\n".join(t.strip("\n") for t in teile if t and t.strip())
            return pdf(name, text, d.get("stil"), str(optionen.get("absender") or ""))
        roh, hinweis = await asyncio.to_thread(lauf)
        return web.json_response({"pdf": base64.b64encode(roh).decode(), "stil": STILE[d["stil"]], "hinweis": hinweis})

    app.router.add_post("/satz", setze)
