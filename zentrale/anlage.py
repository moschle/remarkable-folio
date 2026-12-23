"""Getippter Text aus .rm-Seiten als PDF oder Word für den Mailversand."""
import os
import signal
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from rmscene import read_tree
from rmscene.scene_items import ParagraphStyle as Stil
from rmscene.text import TextDocument

from rm import rtl

ART = {"pdf": ("application", "pdf"),
       "docx": ("application", "vnd.openxmlformats-officedocument.wordprocessingml.document")}
FORMAT = {Stil.HEADING: "Titel", Stil.BOLD: "Zwischentitel", Stil.BULLET: "Punkt", Stil.BULLET2: "Punkt2",
          Stil.CHECKBOX: "Punkt", Stil.CHECKBOX_CHECKED: "Punkt"}
MARKE = {Stil.BULLET: "•", Stil.BULLET2: "–", Stil.CHECKBOX: "☐", Stil.CHECKBOX_CHECKED: "☑\ufe0e"}

# Flat ODT: Writer macht daraus PDF und Word mit denselben Absatzformaten.
# Times New Roman hat jeder Empfänger in Word, auch für Persisch; im PDF tritt die maßgleiche Liberation Serif ein.
VORLAGE = """<?xml version="1.0" encoding="UTF-8"?>
<office:document xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0" xmlns:meta="urn:oasis:names:tc:opendocument:xmlns:meta:1.0" xmlns:dc="http://purl.org/dc/elements/1.1/" office:version="1.3" office:mimetype="application/vnd.oasis.opendocument.text">
<office:meta><dc:title>{titel}</dc:title></office:meta>
<office:font-face-decls><style:font-face style:name="T" svg:font-family="'Times New Roman'"/><style:font-face style:name="A" svg:font-family="{arabisch}"/></office:font-face-decls>
<office:styles>
<style:default-style style:family="paragraph"><style:paragraph-properties fo:orphans="2" fo:widows="2"/><style:text-properties style:font-name="T" fo:font-size="12pt" fo:language="de" fo:country="DE" style:font-name-complex="A" style:font-size-complex="13pt" style:language-complex="fa" style:country-complex="IR"/></style:default-style>
<style:style style:name="Standard" style:family="paragraph"><style:paragraph-properties fo:line-height="130%" fo:margin-bottom="0.2cm" fo:text-align="start"/></style:style>
<style:style style:name="Titel" style:display-name="Heading 1" style:family="paragraph" style:parent-style-name="Standard" style:default-outline-level="1"><style:paragraph-properties fo:margin-top="0.4cm" fo:margin-bottom="0.35cm" fo:keep-with-next="always"/><style:text-properties fo:font-size="18pt" style:font-size-complex="19pt"/></style:style>
<style:style style:name="Zwischentitel" style:display-name="Heading 2" style:family="paragraph" style:parent-style-name="Standard" style:default-outline-level="2"><style:paragraph-properties fo:margin-top="0.3cm" fo:keep-with-next="always"/><style:text-properties fo:font-weight="bold" style:font-weight-complex="bold"/></style:style>
<style:style style:name="Punkt" style:family="paragraph" style:parent-style-name="Standard"><style:paragraph-properties fo:margin-left="0.8cm" fo:text-indent="-0.6cm" fo:margin-bottom="0.1cm"><style:tab-stops><style:tab-stop style:position="0cm"/></style:tab-stops></style:paragraph-properties></style:style>
<style:style style:name="Punkt2" style:family="paragraph" style:parent-style-name="Punkt"><style:paragraph-properties fo:margin-left="1.6cm"/></style:style>
</office:styles>
<office:automatic-styles>
{links}
<style:style style:name="b" style:family="text"><style:text-properties fo:font-weight="bold" style:font-weight-complex="bold"/></style:style>
<style:style style:name="i" style:family="text"><style:text-properties fo:font-style="italic" style:font-style-complex="italic"/></style:style>
<style:style style:name="bi" style:family="text"><style:text-properties fo:font-weight="bold" style:font-weight-complex="bold" fo:font-style="italic" style:font-style-complex="italic"/></style:style>
<style:page-layout style:name="A4"><style:page-layout-properties fo:page-width="21cm" fo:page-height="29.7cm" fo:margin-top="2.5cm" fo:margin-bottom="2.5cm" fo:margin-left="2.5cm" fo:margin-right="2.5cm"/></style:page-layout>
</office:automatic-styles>
<office:master-styles><style:master-page style:name="Standard" style:page-layout-name="A4"/></office:master-styles>
<office:body><office:text>
{absaetze}
</office:text></office:body></office:document>
"""


class Unlesbar(Exception):
    pass


def absaetze(seiten):
    """[bytes] -> [(Stil, [(Text, fett, kursiv)])], ohne Leerzeilen am Ende."""
    erg = []
    for rm in seiten:
        wurzel = read_tree(BytesIO(rm)).root_text
        for a in TextDocument.from_scene_item(wurzel).contents if wurzel else []:
            erg.append((a.style.value, [(s.s, s.properties["font-weight"] == "bold", s.properties["font-style"] == "italic")
                                        for s in a.contents]))
        while erg and not "".join(t for t, *_ in erg[-1][1]).strip():
            erg.pop()
    return erg


def _text(t):
    t = "".join(z for z in t if z in "\t\u2028" or ord(z) >= 32 and z not in "\ufffe\uffff")
    aus = escape(t).replace("\t", "<text:tab/>").replace("\u2028", "<text:line-break/>")
    while "  " in aus:  # sonst zieht ODF Leerzeichen zusammen
        aus = aus.replace("  ", " <text:s/>")
    return "<text:s/>" + aus[1:] if aus.startswith(" ") else aus


def fodt(name, seiten, arabisch):
    zeilen = []
    for stil, laeufe in absaetze(seiten):
        ganz = "".join(t for t, *_ in laeufe)
        form = FORMAT.get(stil, "Standard") + ("_r" if rtl(ganz) else "")
        inhalt = MARKE[stil] + "<text:tab/>" if stil in MARKE else ""
        for t, fett, kursiv in laeufe:
            art = "b" * fett + "i" * kursiv
            inhalt += f'<text:span text:style-name="{art}">{_text(t)}</text:span>' if art else _text(t)
        ebene = {Stil.HEADING: 1, Stil.BOLD: 2}.get(stil) if ganz.strip() else None
        zeilen.append(f'<text:h text:style-name="{form}" text:outline-level="{ebene}">{inhalt}</text:h>' if ebene
                      else f'<text:p text:style-name="{form}">{inhalt}</text:p>')
    if not zeilen:
        raise Unlesbar(f"In „{name}“ steht kein getippter Text.")
    links = "\n".join(
        f'<style:style style:name="{f}_r" style:family="paragraph" style:parent-style-name="{f}">'
        '<style:paragraph-properties style:writing-mode="rl-tb" fo:text-align="end"/></style:style>'
        for f in ("Standard", "Titel", "Zwischentitel", "Punkt", "Punkt2"))
    return VORLAGE.format(titel=escape(name), arabisch=arabisch, links=links, absaetze="\n".join(zeilen))


def wandle(quelle, ziel, frist=90):
    """Datei mit LibreOffice umwandeln -> Bytes. OSError, wenn nichts entstanden ist."""
    with tempfile.TemporaryDirectory() as profil:
        p = subprocess.Popen(
            ["soffice", f"-env:UserInstallation=file://{profil}", "--headless", "--norestore",
             "--convert-to", ziel, "--outdir", str(quelle.parent), str(quelle)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            p.wait(frist)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
    return quelle.with_suffix("." + ziel).read_bytes()


def baue(name, seiten, art):
    """Getippte Seiten -> Bytes als "pdf" oder "docx"."""
    try:
        inhalt = fodt(name, seiten, "Amiri" if art == "pdf" else "Times New Roman")
    except Unlesbar:
        raise
    except Exception:
        raise Unlesbar(f"„{name}“ ist nicht lesbar.") from None
    with tempfile.TemporaryDirectory() as ordner:
        quelle = Path(ordner, "text.fodt")
        quelle.write_text(inhalt, "utf-8")
        try:
            return wandle(quelle, art)
        except OSError:
            raise Unlesbar(f"„{name}“ ließ sich nicht umwandeln.") from None
