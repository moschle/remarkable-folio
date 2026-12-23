import asyncio

import pytest

import app as zentrale
import lexikon as L
from conftest import SCHLUESSEL, Auf

SEP = """<div id="aueditable"><h1>Gifts and Exchange</h1><div id="pubinfo"><em>First published Tue Dec 12, 2023</em></div>
<div id="preamble"><p>Giving <em>matters</em>.</p></div>
<div id="main-text"><h2>1. History</h2><p>Mauss.</p><ul><li>one<ul><li>inner</li></ul></li></ul><h3>1.1 More</h3><blockquote><p>Quoted.</p></blockquote></div>
<div id="bibliography"><h2>Bibliography</h2><ul><li>Mauss 1925</li></ul></div></div>
<div id="article-copyright"><p>Copyright by <br><a href="http://x.example">Ada Beispiel</a>
&lt;<a href="mailto:x@y.example"><em>x@y.example</em></a>&gt;</p></div>"""
OEA = """<h1>Gifts <a href="/pdf">PDF</a></h1><div class="publication-date">| Initially published 7 Jul 2020</div>
<div class="field--name-field-author"><article><h2 class="node-title">Yan Muster</h2></article></div>
<div class="field--name-field-abstract"><div class="field__item">Kurz.</div></div>
<div class="field--name-body"><h2>Introduction</h2><p>Text.</p></div>"""
DOCU = """<div class="artikel_main"><h1>Stadtgeschichte</h1><div class="autor">von Max Muster</div><p>Warum<sup class="reference">[1]</sup>?</p>
<h2>Anmerkungen</h2><ol><li>Note</li></ol></div><p>Max Muster, Stadtgeschichte, Version: 1.0, in: Docupedia-Zeitgeschichte, 25.10.2016, DOI: 10.14765/zzf.dok.2.706.v1</p>"""
DWDS = """<h1>Haus, das</h1><div class="dwdswb-lesarten"><div class="dwdswb-lesart"><div class="dwdswb-lesart-n">1.</div>
<div class="dwdswb-lesart-content"><div class="dwdswb-lesart-def">Gebäude</div>
<div class="dwdswb-lesart"><div class="dwdswb-lesart-n">a)</div><div class="dwdswb-lesart-content"><div class="dwdswb-lesart-def">zum Wohnen</div></div></div></div></div></div>
<div class="etymwb-entry">Haus n. ‘Gebäude’. ahd. hūs – Häuschen n. ‘kleines Haus’</div>"""


def test_vergleich():
    g = lambda f, t: L.guete(L.einfach(f), t)
    assert g("ethik", "Ethik") == 0 and g("Geschichte", "Geschichte der Stadt") == 1 and g("Stadt", "Geschichte der Stadt") == 2
    assert g("Rom", "Romantik") is None and g("Fürsorge", "Fürsorgediktatur") == 1 and g("", "x") is None


def test_lesen():
    a = L.lies_sep(SEP, "https://plato.stanford.edu/entries/gifts/")
    assert a["titel"] == "Gifts and Exchange" and "Ada Beispiel" in a["autor"] and "@" not in a["autor"]
    assert [k["titel"] for k in a["kapitel"]] == ["", "1. History", "Bibliography"]
    assert [(x["art"], x["text"]) for x in a["kapitel"][1]["absaetze"]] == [
        ("p", "Mauss."), ("li", "one"), ("li", "inner"), ("h", "1.1 More"), ("zitat", "Quoted.")]
    assert "entries/gifts/" in a["zitat"] and "Dec 12, 2023" in a["zitat"]
    a = L.lies_oea(OEA, "https://www.anthroencyclopedia.com/entry/gifts")
    assert (a["titel"], a["autor"], len(a["kapitel"])) == ("Gifts", "Yan Muster", 2)
    a = L.lies_docupedia(DOCU, "https://docupedia.de/zg/muster_stadtgeschichte_v1_de_2016")
    assert a["autor"] == "Max Muster" and a["kapitel"][0]["absaetze"][0]["text"] == "Warum?"
    assert "Version 1.0, 25.10.2016" in a["zitat"] and "10.14765/zzf.dok.2.706.v1" in a["zitat"]
    a = L.lies_dwds(DWDS, "https://www.dwds.de/wb/Haus")
    assert [x["text"] for x in a["kapitel"][0]["absaetze"]] == ["1. Gebäude", "a) zum Wohnen"]
    assert a["kapitel"][1]["titel"] == "Etymologie" and len(a["kapitel"][1]["absaetze"]) == 2 and "Pfeifer" in a["zitat"]


@pytest.fixture
def lex(tmp_path, monkeypatch):
    abrufe = []

    async def hole(self, url, frist=15, **werte):
        abrufe.append(url)
        if "wb/snippet" in url:
            return '[{"lemma":"Gabe","wortart":"Substantiv","url":"https://www.dwds.de/wb/Gabe"}]'
        if url.endswith("contents.html"):
            return '<div id="content"><a href="entries/gifts/"><strong>Gifts</strong></a> (A)<a href="entries/zeno/"><strong>Zeno</strong></a></div>'
        if url.endswith("sitemap.xml"):
            raise zentrale.Fehler(502, "weg")
        if url.endswith("show/artikel"):
            return '<a href="/zg/x_demokratie_v1_de_2026">Demokratie</a>'
        if "wikipedia" in url:
            if "generator" in werte:
                return '{"query":{"pages":[{"title":"Gabe","index":1,"description":"Begriff","langlinks":[{"lang":"en","title":"Gift"}]}]}}'
            return '{"query":{"pages":[{"title":"Gabe","langlinks":[{"lang":"en","title":"Gift"}]}]}}'
        return SEP
    monkeypatch.setattr(L.Lexikon, "hole", hole)
    return abrufe


def test_suche_und_artikel(tmp_path, lex):
    app = zentrale.baue_app({"schluessel": SCHLUESSEL}, tmp_path, ("lexikon",))
    with Auf(app) as a:
        assert a.get("/lexikon")[1] == {"treffer": [], "fehler": []}
        s, d = a.get("/lexikon?q=Gabe")
        assert s == 200 and [t["id"] for t in d["treffer"]] == ["dwds:Gabe", "sep:gifts"]   # über den englischen Titel
        assert d["fehler"] == ["Open Encyclopedia of Anthropology"]
        s, d = a.get("/lexikon/artikel?id=sep:gifts")
        assert s == 200 and d["quelle"] == "Stanford Encyclopedia of Philosophy"
        n = len(lex)
        assert a.get("/lexikon/artikel?id=sep:gifts")[0] == 200 and len(lex) == n          # liegt jetzt hier
        assert a.get("/lexikon")[1]["treffer"][0]["id"] == "sep:gifts"
        for falsch in ("", "sep:", "sep:../x", "sep:a/b", "xyz:a", "dwds:a%3Fb"):
            assert a.get("/lexikon/artikel?id=" + falsch)[0] == 400, falsch
        d = a.lauf(app[L.LEXIKON].als_dokument("sep:gifts"))
        assert d["fest"] and d["seiten"][1][1].startswith("1. History\nMauss.")


def test_wikipedia_nur_als_rueckfall(tmp_path, lex, monkeypatch):
    async def nichts(self, q):
        return {}
    monkeypatch.setattr(L.Lexikon, "titel", nichts)
    d = asyncio.run(L.Lexikon(tmp_path).suche("Gabe"))
    assert [t["quelle"] for t in d["treffer"]] == ["DWDS", "Wikipedia"]
