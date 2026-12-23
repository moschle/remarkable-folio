"""Nachschlagen in freien Fachlexika. Titellisten liegen hier, ein Artikel wird erst beim Öffnen geholt und bleibt dann da."""
import asyncio
import hashlib
import json
import logging
import os
import re
import time
import unicodedata
from datetime import date
from pathlib import Path
from urllib.parse import quote, unquote

import aiohttp
from aiohttp import web
from bs4 import BeautifulSoup

from app import Fehler
from persisch import ARABISCH, PERSISCH, eben
from rm import rtl

log = logging.getLogger("zentrale.lexikon")
LEXIKON = web.AppKey("lexikon", object)
KOPF = {"User-Agent": "Mozilla/5.0 (compatible; Lexikonseite; private use)", "Accept-Language": "de,en;q=0.8"}
TAG = 24 * 3600
LISTE_ALT, ARTIKEL_ALT = 30 * TAG, 60 * TAG
QUELLEN = {"dwds": "DWDS", "docupedia": "Docupedia-Zeitgeschichte", "sep": "Stanford Encyclopedia of Philosophy",
           "oea": "Open Encyclopedia of Anthropology", "wiki": "Wikipedia",
           "fa": "Wiktionary, Persisch", "fade": "Wiktionary, Persisch", "fac": "Claude, Persisch"}
SPRACHE = {"dwds": "de", "docupedia": "de", "sep": "en", "oea": "en", "wiki": "de", "fa": "fa", "fade": "fa", "fac": "fa"}
SEP, OEA, DOCU, DWDS, WIKI = ("https://plato.stanford.edu", "https://www.anthroencyclopedia.com", "https://docupedia.de",
                              "https://www.dwds.de", "https://de.wikipedia.org")


def bereit(_):
    return True


def einfach(t):
    """Für den Vergleich: klein, Umlaute wie in den Adressen (ae), ohne Akzente und Satzzeichen."""
    t = t.casefold()
    for a, b in ("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"):
        t = t.replace(a, b)
    t = "".join(z for z in unicodedata.normalize("NFD", t) if not unicodedata.combining(z))
    return " ".join(re.findall(r"\w+", t))


def guete(frage, titel):
    """0 passt genau, 1 beginnt so, 2 alle Wörter kommen vor, None passt nicht."""
    t = einfach(titel)
    if not frage:
        return None
    if t == frage:
        return 0
    worte = t.split()
    if all(any(w == f or len(f) >= 4 and w.startswith(f) for w in worte) for f in frage.split()):
        return 1 if t.startswith(frage) else 2
    return None


def suppe(html):
    s = BeautifulSoup(html, "html.parser")
    for x in s(["script", "style", "noscript", "button", "svg", "figure", "table", "math"]):
        x.decompose()
    return s


def text(e):
    t = re.sub(r"\s+", " ", e.get_text() if hasattr(e, "get_text") else str(e)).strip()
    return re.sub(r" ([,.;:)’”“])(?!\w)", r"\1", t)


class Gliederung:
    """Sammelt Absätze in Kapitel; das Gerät zeigt immer nur eines."""

    def __init__(self, titel=""):
        self.kapitel = [{"titel": titel, "absaetze": []}]

    def neu(self, titel):
        self.kapitel.append({"titel": titel, "absaetze": []})

    def dazu(self, t, art="p"):
        if t:
            self.kapitel[-1]["absaetze"].append({"art": art, "text": t, "rtl": rtl(t)})

    def nimm(self, wurzel, kapitel="h2"):
        fertig = set()
        for e in wurzel.find_all(["h1", "h2", "h3", "h4", "h5", "p", "li", "dt", "dd", "blockquote", "pre"]):
            if id(e) in fertig or e.name in ("p", "li", "blockquote") and e.find_parent(["li", "blockquote", "dd"]):
                continue  # steht schon im äußeren Absatz
            if e.name[0] == "h":
                self.neu(text(e)) if e.name <= kapitel else self.dazu(text(e), "h")
            elif e.name == "li":
                fertig.update(id(x) for x in e.find_all(True))
                innen = [text(x) for x in e.find_all("li") if not x.find("li")]
                for x in e.find_all(["ul", "ol"]):
                    x.extract()
                self.dazu(text(e), "li")
                for t in innen:
                    self.dazu(t, "li")
            elif e.name == "blockquote":
                self.dazu(text(e), "zitat")
            else:
                self.dazu(text(e))

    def fertig(self):
        return [k for k in self.kapitel if k["absaetze"]]


# ---------- Artikel lesen: HTML -> Angaben

def heute():
    d = date.today()
    return f"{d.day}.{d.month}.{d.year}"


def lies_sep(html, url):
    s = suppe(html)
    haupt = s.select_one("#aueditable") or s.select_one("#article-content")
    titel = text(haupt.h1)
    stand = text(s.select_one("#pubinfo") or "")
    rechte = s.select_one("#article-copyright")
    autor = ""
    if rechte:
        for x in rechte.select('a[href^="mailto:"], a[href*="info.html"]'):
            x.extract()
        autor = " ".join(re.sub(r"<\s*>", ",", text(rechte)).split())
        autor = re.sub(r"^by\s*", "", autor).strip(" ,").replace(" ,", ",")
    g = Gliederung()
    for wahl in "#preamble", "#main-text", "#bibliography":
        if teil := s.select_one(wahl):
            g.nimm(teil)
    return {"titel": titel, "autor": autor, "stand": stand, "kapitel": g.fertig(),
            "zitat": f"{autor}: “{titel}”, in: The Stanford Encyclopedia of Philosophy, hrsg. von Edward N. Zalta und Uri Nodelman. "
                     f"{stand}. {url}, abgerufen am {heute()}."}


def lies_oea(html, url):
    s = suppe(html)
    titel = text(s.h1)
    for x in s.h1.find_all("a"):
        titel = titel.removesuffix(text(x)).strip()
    g = Gliederung()
    if zusammen := s.select_one(".field--name-field-abstract .field__item"):
        g.nimm(zusammen) if zusammen.find("p") else g.dazu(text(zusammen))
    g.nimm(s.select_one(".field--name-body"))
    autor = ", ".join(dict.fromkeys(text(a) for a in s.select(".field--name-field-author .node-title") if text(a)))
    zitat = s.select_one(".cite-dialog__citation")
    stand = text(s.select_one(".publication-date") or "").strip("| ")
    return {"titel": titel, "autor": autor, "stand": stand, "kapitel": g.fertig(),
            "zitat": text(zitat) if zitat else f"{autor}: “{titel}”, in: The Open Encyclopedia of Anthropology. {url}, abgerufen am {heute()}."}


def lies_docupedia(html, url):
    s = suppe(html)
    haupt = s.select_one(".artikel_main")
    titel, autor = text(haupt.h1 or s.h1), re.sub(r"^von ", "", text(haupt.select_one(".autor") or ""))
    ganz = text(s)
    version = re.search(r"Version:? (\d+\.\d+)", ganz)
    tag = re.search(r"in: Docupedia-Zeitgeschichte, ?(\d\d?\.\d\d?\.\d{4})", ganz)
    doi = re.search(r"10\.14765/[\w.]+", ganz)
    for x in haupt.select("sup.reference, .modal, .thumb, .bildinfo_box, .mod_breadcrumb"):
        x.extract()
    haupt.h1 and haupt.h1.extract()
    g = Gliederung()
    g.nimm(haupt)
    stand = f"Version {version[1]}, {tag[1]}" if version and tag else tag[1] if tag else ""
    return {"titel": titel, "autor": autor, "stand": stand, "kapitel": g.fertig(),
            "zitat": f"{autor}: {titel}{', ' + stand if stand else ''}, in: Docupedia-Zeitgeschichte, {url}"
                     f"{', DOI: ' + doi[0] if doi else ''}, abgerufen am {heute()}."}


def lies_dwds(html, url):
    s = suppe(html)
    g = Gliederung()

    def bedeutung(e, tiefe):
        nr = e.find(class_="dwdswb-lesart-n", recursive=False)
        inhalt = e.find(class_="dwdswb-lesart-content", recursive=False) or e
        satz = inhalt.find(class_="dwdswb-lesart-def", recursive=False)
        if satz:
            g.dazu(f"{text(nr) if nr else ''} {text(satz)}".strip(), "li" if tiefe else "p")
        for k in inhalt.find_all(class_="dwdswb-verwendungsbeispiele", recursive=False)[:1]:
            beispiele = [text(b) for b in k.select(".dwdswb-belegtext")[:3]]
            g.dazu(" · ".join(beispiele), "klein")
        for k in inhalt.find_all(class_="dwdswb-lesart", recursive=False):
            bedeutung(k, tiefe + 1)
    titel = text(s.h1)
    for teil in s.select(".dwdswb-lesarten"):
        for e in teil.find_all(class_="dwdswb-lesart", recursive=False):
            bedeutung(e, 0)
    pfeifer = s.select(".etymwb-entry")
    if pfeifer:
        g.neu("Etymologie")
        for e in pfeifer:
            for t in re.split(r" – (?=\w)", text(e)):  # Ableitungen stehen bei Pfeifer hinter einem Strich
                g.dazu(t)
    wort = titel.split(",")[0]
    zitat = f"„{wort}“, bereitgestellt durch das Digitale Wörterbuch der deutschen Sprache, {url}, abgerufen am {heute()}."
    if pfeifer:
        zitat += (f" Etymologie: „{wort}“, in: Wolfgang Pfeifer et al., Etymologisches Wörterbuch des Deutschen (1993), "
                  "digitalisierte und von Wolfgang Pfeifer überarbeitete Version im DWDS.")
    return {"titel": titel, "autor": "", "stand": "", "kapitel": g.fertig(), "zitat": zitat}


def lies_wiki(html, url):
    s = suppe(html)
    for x in s.select("sup.reference, .mw-editsection, .hatnote, .thumb, .navbox, .infobox, .mw-ref, .NavFrame, .toc, "
                      "#Vorlage_Begriffsklärungshinweis, .noprint, .metadata"):
        x.extract()
    titel = unquote(url.rsplit("/", 1)[-1]).replace("_", " ")
    g = Gliederung()
    g.nimm(s)
    weg = {"Einzelnachweise", "Weblinks", "Siehe auch"}
    return {"titel": titel, "autor": "", "stand": "", "kapitel": [k for k in g.fertig() if k["titel"] not in weg],
            "zitat": f"„{titel}“, in: Wikipedia, Die freie Enzyklopädie, {url}, abgerufen am {heute()}."}


LESER = {"sep": lies_sep, "oea": lies_oea, "docupedia": lies_docupedia, "dwds": lies_dwds, "wiki": lies_wiki}


# ---------- Titellisten

def titel_sep(html):
    """-> {name: [Titel, Verweise ...]}; Untereinträge ("of speech") bekommen ihren Oberbegriff davor."""
    erg, verweise = {}, {}
    for a in BeautifulSoup(html, "html.parser").select('#content a[href^="entries/"]'):
        name, li = a["href"].split("/")[1], a.find_parent("li")
        ober, liste = "", li and li.find_parent("ul")
        if liste and liste.parent.name == "li":
            vorn = liste.parent.find("strong", recursive=False) or liste.parent.select_one(":scope > a > strong")
            ober = text(vorn or liste.parent.find(string=True)).split(" — ")[0].replace(", General Topics", "") + ": "
        if a.strong:
            t = ober + text(a)
            erg.setdefault(name, [t[0].upper() + t[1:]])
        elif li:
            verweise.setdefault(name, []).append(ober + text(li).split(" — ")[0])
    return {n: t + verweise.get(n, []) for n, t in erg.items()}


def titel_oea(xml):
    return {n: [n.replace("-", " ").capitalize()] for n in re.findall(r"<loc>[^<]*/entry/([\w-]+)</loc>", xml)}


def titel_docupedia(html):
    erg = {}
    for a in BeautifulSoup(html, "html.parser").select('a[href*="/zg/"]'):
        n = re.search(r"/zg/([\w.%-]+)$", a["href"])
        t = text(a)
        if n and re.search(r"_\d{4}$", n[1]) and t and not t.startswith(("weiterlesen", "http")):
            erg.setdefault(n[1], [t])
    return erg


LISTEN = {"sep": (SEP + "/contents.html", titel_sep), "oea": (OEA + "/sitemap.xml", titel_oea),
          "docupedia": (DOCU + "/zg/show/artikel", titel_docupedia)}


class Lexikon:
    def __init__(self, daten: Path, persisch=None):
        self.persisch = persisch
        self.ordner = daten / "lexikon"
        self.ordner.mkdir(parents=True, exist_ok=True)
        self.sperren = {}

    async def hole(self, url, frist=15, **werte):
        try:
            async with aiohttp.ClientSession(headers=KOPF, timeout=aiohttp.ClientTimeout(total=frist)) as s:
                async with s.get(url, params=werte or None) as r:
                    if r.status == 404:
                        raise Fehler(404, "Diesen Artikel gibt es nicht.")
                    if r.status != 200:
                        raise Fehler(502, "Die Quelle antwortet gerade nicht.")
                    return await r.text(errors="replace")
        except (TimeoutError, aiohttp.ClientError) as e:
            log.warning("%s: %s", url.split("/")[2], type(e).__name__)
            raise Fehler(502, "Die Quelle ist gerade nicht erreichbar.") from None

    def lies(self, datei, alter=None):
        p = self.ordner / datei
        try:
            if alter is None or time.time() - p.stat().st_mtime < alter:
                return json.loads(p.read_text("utf-8"))
        except (OSError, ValueError):
            pass
        return None

    def lege(self, datei, o):
        neu = self.ordner / (datei + ".neu")
        neu.write_text(json.dumps(o, ensure_ascii=False), "utf-8")
        neu.replace(self.ordner / datei)

    async def titel(self, quelle):
        datei = f"titel-{quelle}.json"
        async with self.sperren.setdefault(quelle, asyncio.Lock()):
            if da := self.lies(datei, LISTE_ALT):
                return da
            url, lesen = LISTEN[quelle]
            try:
                neu = lesen(await self.hole(url, 40))
                if not neu:
                    raise Fehler(502, "Die Quelle hat sich verändert.")
                self.lege(datei, neu)
                return neu
            except Fehler:
                if alt := self.lies(datei):
                    return alt
                raise

    async def dwds(self, wort):
        d = json.loads(await self.hole(DWDS + "/api/wb/snippet/", 8, q=wort))
        erg = {}
        for e in d:
            if e.get("lemma") and str(e.get("url", "")).startswith(DWDS + "/wb/"):
                erg.setdefault(unquote(e["url"][len(DWDS) + 4:]), (e["lemma"], e.get("wortart") or ""))
        return [{"id": "dwds:" + k, "titel": t, "zusatz": a} for k, (t, a) in erg.items()][:4]

    async def wiki(self, wort):
        """-> (Treffer, englische Titel der passenden Artikel)"""
        d = json.loads(await self.hole(
            WIKI + "/w/api.php", 8, action="query", format="json", formatversion="2", redirects="1", generator="search",
            gsrsearch=wort, gsrlimit="8", prop="langlinks|description|pageprops", lllang="en", lllimit="max", ppprop="disambiguation"))
        seiten = sorted(d.get("query", {}).get("pages", []), key=lambda p: p.get("index", 99))
        seiten = [p for p in seiten if "disambiguation" not in p.get("pageprops", {})]
        ohne = lambda t: re.sub(r"\s*\(.*\)$", "", t)
        # "Heterotopie (Geisteswissenschaft)" passt zu "Heterotopie", ebenso eine Weiterleitung auf Platz eins
        passt = [p for p in seiten if einfach(ohne(p["title"])) == einfach(wort)] or seiten[:1]
        englisch = {ohne(x["title"]) for p in passt[:3] for x in p.get("langlinks", [])}
        vorn = passt + [p for p in seiten if p not in passt and guete(einfach(wort), p["title"]) is not None]
        return [{"id": "wiki:" + p["title"].replace(" ", "_"), "titel": p["title"], "zusatz": p.get("description", "")}
                for p in vorn[:4]], englisch

    async def suche(self, frage):
        frage = " ".join(frage.split())[:100]
        persisch = []
        if self.persisch:
            persisch = await asyncio.to_thread(self.persisch.buch.suche, frage)
            # Was im Wörterbuch fehlt (Umgangssprache, gebeugte Formen, viele deutsche Wörter), stellt Claude auf Antippen zusammen
            if len(frage.split()) <= 3 and not any(eben(t["titel"]) == eben(frage) for t in persisch):
                persisch.append({"id": "fac:" + frage, "titel": frage, "zusatz": ""})
            persisch = [t | {"quelle": QUELLEN[t["id"].split(":")[0]]} for t in persisch]
        if ARABISCH.search(frage):
            return {"treffer": persisch, "fehler": []}
        aufgaben = {"dwds": self.dwds(frage), "wiki": self.wiki(frage), **{q: self.titel(q) for q in LISTEN}}
        roh = dict(zip(aufgaben, await asyncio.gather(*aufgaben.values(), return_exceptions=True)))
        fehler = [QUELLEN[q] for q, r in roh.items() if isinstance(r, BaseException)]
        for q, r in roh.items():
            if isinstance(r, BaseException) and not isinstance(r, Fehler):
                log.warning("Suche %s: %s", q, type(r).__name__)
        wiki, englisch = roh["wiki"] if isinstance(roh["wiki"], tuple) else ([], ())
        fach = []
        for q in ("docupedia", "sep", "oea"):
            if isinstance(roh[q], BaseException):
                continue
            treffer = []
            for name, namen in roh[q].items():
                # Der englische Begriff kommt aus dem deutschen Wikipedia-Artikel: "Gabe" findet so auch "Gifts"
                g = [x for x in (guete(einfach(w), t) for w in (frage, *englisch) for t in namen) if x is not None]
                if any(einfach(t).rstrip("s") == einfach(w).rstrip("s") for w in englisch for t in namen):
                    g = [0]
                if g:
                    treffer.append((min(g), len(namen[0]), {"id": f"{q}:{name}", "titel": namen[0], "zusatz": ""}))
            fach += sorted(treffer, key=lambda t: t[:2])[:6]
        fach = [t for *_, t in sorted(fach, key=lambda t: t[0])]
        alle = (roh["dwds"] if isinstance(roh["dwds"], list) else []) + fach
        if not fach:
            alle += [t for t in persisch if not t["id"].startswith("fac:")] + wiki  # Wikipedia nur als Rückfall
            persisch = [t for t in persisch if t["id"].startswith("fac:")]
        return {"treffer": [t | {"quelle": QUELLEN[t["id"].split(":")[0]]} for t in alle] + persisch, "fehler": fehler}

    def gelesen(self, a):
        """Merkt, was im Lexikon wirklich aufgeschlagen wurde; Nachgeschlagenes aus Texten zählt nicht dazu."""
        p = self.ordner / "gelesen.json"
        try:
            alt = json.loads(p.read_text("utf-8"))
        except (OSError, ValueError):
            alt = self.zuletzt()["treffer"]
        neu = [{"id": a["id"], "titel": a["titel"], "zusatz": a.get("autor", ""), "quelle": a["quelle"]}]
        neu += [t for t in alt if t.get("id") != a["id"]]
        tmp = p.with_suffix(".neu")
        tmp.write_text(json.dumps(neu[:12], ensure_ascii=False), "utf-8")
        os.replace(tmp, p)

    def zuletzt(self):
        try:
            return {"treffer": json.loads((self.ordner / "gelesen.json").read_text("utf-8")), "fehler": []}
        except (OSError, ValueError):
            pass
        dateien = sorted(self.ordner.glob("artikel-*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:12]
        return {"treffer": [{"id": a["id"], "titel": a["titel"], "zusatz": a["autor"], "quelle": a["quelle"]}
                            for a in (self.lies(p.name) for p in dateien) if a], "fehler": []}

    async def artikel(self, aid):
        quelle, _, name = str(aid).partition(":")
        if quelle in ("fa", "fade", "fac") and self.persisch:
            return await self.wort(aid, quelle, name)
        name, _, nummer = name.partition("#") if quelle == "dwds" else (name, "", "")      # Bank#1, Bank#2
        verboten = r"[\x00-\x1f#\\]" if quelle == "wiki" else r"[\x00-\x1f?#\\]|\.\."
        if quelle not in LESER or not name or len(name) > 200 or re.search(verboten, name) or not re.fullmatch(r"\d*", nummer):
            raise Fehler(400, "Diesen Artikel gibt es nicht.")
        if quelle in LISTEN and not re.fullmatch(r"[\w.%-]+", name):
            raise Fehler(400, "Diesen Artikel gibt es nicht.")
        datei = f"artikel-{hashlib.sha256(aid.encode()).hexdigest()[:24]}.json"
        if da := self.lies(datei, ARTIKEL_ALT):
            return da
        sicher = quote(unquote(name), safe="-_.~()'!*,;:@")
        url = {"sep": f"{SEP}/entries/{sicher}/", "oea": f"{OEA}/entry/{sicher}", "docupedia": f"{DOCU}/zg/{sicher}",
               "dwds": f"{DWDS}/wb/{quote(unquote(name), safe='')}" + (f"#{nummer}" if nummer else ""), "wiki": f"{WIKI}/wiki/{sicher}"}[quelle]
        try:
            if quelle == "wiki":
                d = json.loads(await self.hole(WIKI + "/w/api.php", action="parse", page=unquote(name), prop="text", redirects="1",
                                               format="json", formatversion="2"))
                if "parse" not in d:
                    raise Fehler(404, "Diesen Artikel gibt es nicht.")
                html = d["parse"]["text"]
            else:
                html = await self.hole(url)
            o = await asyncio.to_thread(LESER[quelle], html, url)
        except Fehler:
            if alt := self.lies(datei):
                return alt
            raise
        except Exception as e:
            log.error("Artikel aus %s nicht lesbar: %s", quelle, type(e).__name__)
            raise Fehler(502, "Der Artikel ist nicht lesbar.") from None
        if not o["kapitel"]:
            raise Fehler(502, "Der Artikel ist nicht lesbar.")
        o |= {"id": aid, "quelle": QUELLEN[quelle], "sprache": SPRACHE[quelle], "url": url}
        self.lege(datei, o)
        return o

    async def wort(self, aid, quelle, name):
        if not name or len(name) > 100:
            raise Fehler(400, "Diesen Artikel gibt es nicht.")
        datei = f"artikel-{hashlib.sha256(aid.encode()).hexdigest()[:24]}.json"
        o = self.lies(datei) if quelle == "fac" else None
        if not o:
            o = await self.persisch.nachschlagen(name) if quelle == "fac" else await asyncio.to_thread(self.persisch.buch.artikel, quelle, name)
            o |= {"id": aid, "quelle": QUELLEN[quelle], "sprache": SPRACHE[quelle]}
        self.lege(datei, o)  # auch für "zuletzt gelesen"
        return o

    async def als_dokument(self, aid):
        """Artikel für die Frage an Claude: ein Kapitel je Seite."""
        a = await self.artikel(aid)
        seiten = [(str(nr), "\n".join([k["titel"], *(x["text"] for x in k["absaetze"])]).strip()) for nr, k in enumerate(a["kapitel"], 1)]
        name = f"{a['titel']} ({a['quelle']})".replace('"', "'")
        return {"id": "lexikon:" + aid, "name": name, "seiten": seiten, "fest": True}


def einrichten(app, optionen, daten):
    lex = app[LEXIKON] = Lexikon(daten, app.get(PERSISCH))

    async def suche(request):
        q = request.query.get("q", "").strip()
        return web.json_response(await lex.suche(q) if q else await asyncio.to_thread(lex.zuletzt))

    async def artikel(request):
        a = await lex.artikel(request.query.get("id", ""))
        await asyncio.to_thread(lex.gelesen, a)
        return web.json_response(a)

    app.router.add_get("/lexikon", suche)
    app.router.add_get("/lexikon/artikel", artikel)
