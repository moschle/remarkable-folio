import asyncio
import base64
import binascii
import email
import email.utils
import hashlib
import imaplib
import io
import json
import logging
import os
import re
import smtplib
import ssl
import tempfile
import threading
import time
import unicodedata
from collections import OrderedDict
from contextlib import contextmanager, suppress
from datetime import datetime
from email import policy
from email.message import EmailMessage
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

from aiohttp import web

from anlage import ART, Unlesbar, baue, wandle
from app import MERKEN, Fehler
from signatur import Signatur, Unbrauchbar
from signatur import adressen as adressen_im
from tinte import AltesFormat, haenge_an, hat_text, lies, mit_tinte, nur_tinte

log = logging.getLogger("zentrale.post")
BERLIN = ZoneInfo("Europe/Berlin")
JE_SEITE = 9
KUERZEL = {"": "eingang", "g": "gesendet", "p": "papierkorb"}
ORDNER = {  # Kennzeichen nach RFC 6154, sonst übliche Namen
    "gesendet": (b"\\sent", ("sent", "gesendet", "inbox.sent", "sent items", "sent messages", "gesendete objekte",
                              "gesendete elemente")),
    "papierkorb": (b"\\trash", ("trash", "papierkorb", "inbox.trash", "deleted messages", "deleted items",
                                "gelöschte objekte", "gelöschte elemente"))}
VORRAT_S = 60
FRIST = 20
MAX_MAIL = 60 * 1024 * 1024
MAX_ANHANG = 18 * 1024 * 1024  # als base64 rund 25 MB, mehr nehmen viele Postfächer nicht an
KEIN_MENSCH = re.compile(r"no.?reply|do.?not.?reply|mailer-daemon|bounce|newsletter", re.I)
WORD = (".doc", ".docx", ".odt", ".rtf")
BILD = (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tif", ".tiff", ".webp")
imaplib._MAXLINE = 10_000_000


# ---------- Zeichensätze und Kopfzeilen

def entziffern(roh: bytes, zeichensatz=None):
    cs = (zeichensatz or "").strip().lower()
    cs = {"gb2312": "gb18030", "iso-8859-1": "cp1252", "us-ascii": "", "unknown-8bit": "",
          "iso-8859-8-i": "iso-8859-8", "windows-874": "cp874"}.get(cs, cs)
    versuche = ["utf-8", cs]
    if cs.startswith(("iso-2022", "utf-16", "utf-32", "utf-7")):
        versuche.reverse()
    for c in filter(None, versuche):
        try:
            return roh.decode(c)
        except (UnicodeError, LookupError):
            pass
    try:
        return roh.decode(cs or "cp1252", "replace")
    except (UnicodeError, LookupError):
        return roh.decode("cp1252", "replace")


KODIERT = re.compile(r"=\?([^?\s]+)\?([bBqQ])\?(.*?)\?=")


def wortdekode(text):
    """RFC 2047; benachbarte Wörter gleichen Zeichensatzes erst zusammensetzen (geteilte UTF-8-Zeichen)."""
    teile, ende = [], 0
    for m in KODIERT.finditer(text):
        dazwischen = text[ende:m.start()]
        if dazwischen.strip() or not teile:
            teile.append((None, dazwischen))
        cs, art, inhalt = m.group(1).split("*")[0].lower(), m.group(2).lower(), m.group(3)
        try:
            if art == "b":
                roh = email.base64mime.decode(inhalt + "=" * (-len(inhalt) % 4))
            else:
                roh = email.quoprimime.header_decode(inhalt).encode("latin-1", "replace")
        except ValueError:
            roh = inhalt.encode()
        if teile and teile[-1][0] == cs:
            teile[-1] = (cs, teile[-1][1] + roh)
        else:
            teile.append((cs, roh))
        ende = m.end()
    teile.append((None, text[ende:]))
    return "".join(t if cs is None else entziffern(t, cs) for cs, t in teile)


def rohkopf(msg, name):
    for k, v in msg.raw_items():
        if k.lower() == name.lower():
            v = str(v).encode("utf-8", "surrogateescape")
            return re.sub(r"\r?\n(?=[ \t])", "", entziffern(v)).strip()
    return ""


def kopf(msg, name):
    return " ".join(wortdekode(rohkopf(msg, name)).split())


def antwortziele(msg, konto):
    """An den Absender; bei einer selbst geschriebenen Mail an die damaligen Empfänger."""
    von = adressen(msg, "From")
    if any(a.lower() == konto["adresse"].lower() for _, a in von):
        return adressen(msg, "To") or von
    return adressen(msg, "Reply-To") or von


def weitere(msg, konto):
    """Wer bei "allen antworten" außer den Antwortzielen noch dazugehört."""
    schon = {konto["adresse"].lower()} | {a.lower() for _, a in antwortziele(msg, konto)}
    erg = []
    for n, a in adressen(msg, "To") + adressen(msg, "Cc"):
        if a.lower() not in schon and ADRESSE.fullmatch(a):
            schon.add(a.lower())
            erg.append((n, a))
    return erg[:50]


def weitergeleitet(msg):
    """Die ursprüngliche Mail als Text unter den eigenen Worten."""
    a, f = lesefassung(msg)
    kopfzeilen = [f"{w}: {t}" for w, t in (("Von", kopf(msg, "From")), ("Datum", kopf(msg, "Date")),
                                           ("Betreff", kopf(msg, "Subject")), ("An", kopf(msg, "To"))) if t]
    return "---------- Weitergeleitete Nachricht ----------\n" + "\n".join(kopfzeilen) + "\n\n" \
        + "\n\n".join(x["text"] for x in a + f) + "\n"


def adressen(msg, name):
    """[(Anzeigename, Adresse)]; erst trennen, dann dekodieren."""
    roh = rohkopf(msg, name)
    paare = email.utils.getaddresses([roh]) if roh else []
    return [(" ".join(wortdekode(n).split()), a) for n, a in paare if "@" in a]


def absender(msg):
    for n, a in adressen(msg, "From"):
        return n or a, a
    return kopf(msg, "From"), ""


def ortszeit(msg, intern=None):
    for wert in (rohkopf(msg, "Date"), intern):
        try:
            t = email.utils.parsedate_to_datetime(wert)
            return (t.astimezone(BERLIN) if t.tzinfo else t).strftime("%Y-%m-%dT%H:%M")
        except (TypeError, ValueError, IndexError, OverflowError):
            pass
    return ""


# ---------- HTML und Text

UNSICHTBAR = re.compile(
    r"display:none|visibility:hidden|mso-hide:all|(?:^|;)(?:max-height|opacity|font-size):0(?:px|pt|%)?(?:!important)?(?:;|$)"
    r"|font-size:1px")
BLOCK = {"p", "div", "tr", "li", "br", "h1", "h2", "h3", "h4", "h5", "h6", "table", "blockquote", "ul", "ol",
         "pre", "hr", "section", "article", "header", "footer", "center"}
ABSATZ = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "table", "ul", "ol"}
LEER = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
WEG = {"script", "style", "head", "title", "noscript", "svg", "template", "select", "button", "object", "iframe"}


class HtmlText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stapel, self.zeilen, self.puffer, self.zitat, self.weg = [], [], [], 0, 0

    def umbruch(self, leer=False):
        zeile = " ".join("".join(self.puffer).split())
        self.puffer = []
        if zeile:
            self.zeilen.append("> " * bool(self.zitat) + zeile)
        if leer and self.zeilen and self.zeilen[-1]:
            self.zeilen.append("")

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag in BLOCK:
            self.umbruch(tag in ABSATZ)
        if tag in ("td", "th"):
            self.puffer.append(" ")
        if tag in LEER:
            return
        klasse, kennung = a.get("class", "").lower(), a.get("id", "").lower()
        weg = (tag in WEG or "hidden" in a or "preheader" in klasse or "gmail_signature" in klasse
               or kennung == "signature"
               or bool(UNSICHTBAR.search(a.get("style", "").lower().replace(" ", ""))))
        zitat = tag == "blockquote"
        self.stapel.append((tag, weg, zitat))
        self.weg += weg
        self.zitat += zitat

    def handle_startendtag(self, tag, attrs):
        if tag in BLOCK:
            self.umbruch()

    def handle_endtag(self, tag):
        if tag in BLOCK:
            self.umbruch(tag in ABSATZ)
        if tag not in (t for t, _, _ in self.stapel):
            return
        while self.stapel:
            t, weg, zitat = self.stapel.pop()
            if zitat:
                self.umbruch()
            self.weg -= weg
            self.zitat -= zitat
            if t == tag:
                break

    def handle_data(self, data):
        if not self.weg:
            self.puffer.append(data)


def html_zu_text(html):
    p = HtmlText()
    p.feed(html)
    p.close()
    p.umbruch()
    return "\n".join(p.zeilen)


def saeubern(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
    text = re.sub("[\u00ad\u034f\u200b\u2060\ufeff\x00-\x08\x0b-\x1f]", "", text)
    # ZWNJ gehört ins Persische, als Füllzeichen von Werbemails aber nicht
    text = re.sub("(?<![\u0600-\u06ff])\u200c|\u200c(?![\u0600-\u06ff])", "", text)
    text = re.sub(r"\[(?:cid|image):[^\]]*\]", "", text)
    text = re.sub(r"[ \t]*[<\[](?:https?://|mailto:)[^>\]\s]*[>\]]", "", text)
    text = re.sub(r"https?://\S{80,}", "", text)
    return "\n".join(z.rstrip() for z in text.split("\n"))


def rtl(text):
    text = re.sub(r"\S+[@/]\S+", "", text)
    r = sum(unicodedata.bidirectional(c) in ("R", "AL") for c in text)
    return r > sum(unicodedata.bidirectional(c) == "L" for c in text)


KOPFZEILE = re.compile(
    r"^\s*(?:(?:Am|On|Le|El)\b.{4,250}(?:\bschrieb\b.{0,120}|\bwrote|\ba écrit|\bescribió)\s*:"
    r"|.{0,150}(?:\bschrieb am\b.{4,100}|در تاریخ.{4,150}نوشت\s*)\s*:?)\s*$", re.I)
TRENNER = re.compile(
    r"^\s*-{2,}\s*(?:Ursprüngliche Nachricht|Original Message|Originalnachricht|Forwarded message|"
    r"Weitergeleitete Nachricht)\s*-{2,}\s*$|^\s*(?:Anfang der weitergeleiteten (?:Nachricht|E-Mail)|"
    r"Begin forwarded message)\s*:\s*$", re.I)
VON = re.compile(r"^\s*\*?(?:Von|From|از)\s*:", re.I)
FELD = re.compile(r"^\s*\*?(?:Von|From|Gesendet|Sent|Datum|Date|An|To|Cc|Betreff|Subject|Antwort an|Reply-To|"
                  r"از|به|تاریخ|موضوع|فرستاده شده)\s*:", re.I)
GESENDET = re.compile(
    r"^\s*(?:Gesendet (?:von|mit) (?:meine[mr] .{0,40}|(?:der|dem) .{0,30}(?:App|Mail).{0,30}|(?:GMX|WEB\.DE|Outlook).{0,30})|"
    r"Von meinem \S+ gesendet\.?|Sent from (?:my |Mail|Outlook|Yahoo|the all).{0,40}|"
    r"Get Outlook for .*|Outlook für (?:iOS|Android).*|ارسال شده از .*)$", re.I)


def zerlegen(text):
    """Text -> (eigene Zeilen, zitierter Verlauf)."""
    z = text.split("\n")
    eigen, frueher = [], []
    i, im_verlauf = 0, False
    while i < len(z):
        s = z[i]
        if s.lstrip().startswith(">"):
            inhalt = re.sub(r"^\s*(?:>\s?)+", "", s)
            if not (KOPFZEILE.match(inhalt) or TRENNER.match(inhalt)):
                frueher.append(inhalt)
            i += 1
            continue
        laenge = next((n for n in (1, 2, 3) if (n == 1 or all(z[i:i + n])) and
                       KOPFZEILE.match(" ".join(x.strip() for x in z[i:i + n]))
                       and re.search(r"\d", "".join(z[i:i + n]))), 0)
        block = TRENNER.match(s) or (VON.match(s) and any(
            re.match(r"^\s*\*?(?:Gesendet|Sent|Datum|Date|تاریخ|فرستاده شده)\s*:", x, re.I) for x in z[i + 1:i + 5]))
        if laenge or block:
            frueher.append("")
            i += laenge or bool(TRENNER.match(s))
            while i < len(z) and not z[i].strip():
                i += 1
            if i < len(z) and FELD.match(z[i]):
                while i < len(z) and z[i].strip():
                    i += 1
                im_verlauf = True
            elif not (i < len(z) and z[i].lstrip().startswith(">")):
                im_verlauf = True
            continue
        if re.match(r"^_{10,}\s*$", s) and any(VON.match(x) for x in z[i + 1:i + 4]):
            i += 1
            continue
        (frueher if im_verlauf else eigen).append(s)
        i += 1
    return eigen, frueher


def ohne_signatur(zeilen):
    for i, s in enumerate(zeilen):
        if s in ("--", "-- ") or GESENDET.match(s):
            if any(x.strip() for x in zeilen[:i]):
                return zeilen[:i]
    return zeilen


def absaetze(zeilen, werbung=False):
    bloecke = [b.strip("\n") for b in re.split(r"\n\s*\n", "\n".join(zeilen).strip())]
    erg = []
    for b in filter(None, bloecke):
        if re.fullmatch(r"[\s\-_=*~|•·.]+", b):
            continue
        if werbung and len(b) < 300 and re.search(
                r"abmelden|abbestellen|unsubscribe|im browser (?:ansehen|anzeigen|öffnen)|view (?:this |it )?"
                r"(?:email |mail )?in (?:your |the )?browser|newsletter-einstellungen|manage (?:your )?preferences",
                b, re.I):
            continue
        teile, vorher = [], ""
        for zeile in (x.strip() for x in b.split("\n")):
            # harte Umbrüche (~76 Zeichen) wieder zusammenfügen, kurze Zeilen lassen
            fliesst = len(vorher) >= 60 and not re.match(r"(?:[-*•]|\d+[.)])\s", zeile)
            teile.append((" " if fliesst else "\n") + zeile)
            vorher = zeile
        t = "".join(teile).strip()
        erg.append({"text": t, "rtl": rtl(t)})
    return erg


def teiltext(teil):
    roh = teil.get_payload(decode=True) or b""
    text = entziffern(roh, teil.get_content_charset())
    if teil.get_content_subtype() == "html" or re.match(r"\s*<(?:!doctype|html)\b", text, re.I):
        return html_zu_text(text)
    if str(teil.get_param("format", "")).lower() == "flowed":
        text = re.sub(r"(?<!^--) \r?\n(?!>)", " ", text, flags=re.M)
    return text


def dateiname(teil):
    name = teil.get_filename()
    return " ".join(wortdekode(str(name)).split()) if name else ""


def ist_anhang(teil):
    return (teil.get_content_disposition() == "attachment" or teil.get_content_maintype() not in ("text", "multipart")
            or bool(dateiname(teil)))


def koerper(teil):
    """Liefert den lesbaren Text eines MIME-Baums."""
    if teil.get_content_maintype() == "message" or (not teil.is_multipart() and ist_anhang(teil)):
        return ""
    if not teil.is_multipart():
        return teiltext(teil) if teil.get_content_subtype() in ("plain", "html") else ""
    kinder = teil.get_payload()
    if teil.get_content_subtype() == "alternative":
        texte = [(k.get_content_type(), saeubern(koerper(k)).strip()) for k in kinder]
        plain = next((t for a, t in texte if a == "text/plain" and t), "")
        reich = next((t for a, t in reversed(texte) if a != "text/plain" and t), "")
        # manche Absender legen nur einen Stummel in die Textfassung
        return reich if not plain or (len(plain) < 200 and len(reich) > 3 * len(plain)) else plain
    return "\n\n".join(filter(None, (koerper(k) for k in kinder)))


def anhangsliste(msg):
    erg = []

    def gehe(t):
        if t.get_content_maintype() == "message":
            inneres = t.get_payload()
            daten = inneres[0].as_bytes() if isinstance(inneres, list) and inneres else b""
            erg.append((dateiname(t) or "Nachricht.eml", "message/rfc822", daten))
        elif t.is_multipart():
            for k in t.get_payload():
                gehe(k)
        elif ist_anhang(t):
            typ = t.get_content_type()
            if typ in ("application/pgp-signature", "application/pkcs7-signature", "application/x-pkcs7-signature"):
                return
            daten = t.get_payload(decode=True) or b""
            # eingebettete Logos und Zählbilder
            if (t.get_content_maintype() == "image" and t.get_content_disposition() != "attachment"
                    and (t["Content-ID"] or not dateiname(t)) and len(daten) < 100_000):
                return
            name = dateiname(t) or "anhang" + {"application/pdf": ".pdf", "text/calendar": ".ics",
                                                "image/jpeg": ".jpg", "image/png": ".png"}.get(typ, "")
            erg.append((name, typ, daten))

    gehe(msg)
    return erg


def art(name, typ):
    endung = os.path.splitext(name.lower())[1]
    if typ == "application/pdf" or endung == ".pdf":
        return "pdf"
    if endung in WORD or "wordprocessingml" in typ or typ == "application/msword":
        return "word"
    if endung in BILD or typ.startswith("image/"):
        return "bild"
    return "text" if typ.startswith("text/") else "datei"


def seitenzahl(sorte, daten):
    if sorte == "bild":
        return 1
    if sorte != "pdf":
        return None
    n = len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", daten))
    return n or max((int(x) for x in re.findall(rb"/Count\s+(\d{1,5})", daten)), default=None)


def lesefassung(msg):
    eigen, frueher = zerlegen(saeubern(koerper(msg)))
    werbung = bool(msg["List-Unsubscribe"])
    a = absaetze(ohne_signatur(eigen), werbung)
    f = absaetze(ohne_signatur(frueher), werbung)
    return (a, f) if a else (f, [])


def als_pdf(name, typ, daten):
    sorte = art(name, typ)
    if sorte == "pdf":
        return daten
    if sorte == "bild":
        from PIL import Image, ImageOps, ImageSequence
        try:
            seiten = []
            with Image.open(io.BytesIO(daten)) as bild:
                for i, b in enumerate(ImageSequence.Iterator(bild)):
                    if i >= (50 if bild.format == "TIFF" else 1):
                        break
                    b = ImageOps.exif_transpose(b).convert("RGBA")
                    weiss = Image.new("RGBA", b.size, "white")
                    seiten.append(Image.alpha_composite(weiss, b).convert("RGB"))
            aus = io.BytesIO()
            seiten[0].save(aus, "PDF", save_all=True, append_images=seiten[1:], resolution=150)
            return aus.getvalue()
        except (OSError, ValueError, Image.DecompressionBombError):
            raise Fehler(422, "Das Bild lässt sich nicht öffnen.") from None
    if sorte == "word":
        endung = os.path.splitext(name.lower())[1]
        with tempfile.TemporaryDirectory() as ordner:
            quelle = Path(ordner, "anhang" + (endung if endung in WORD else ".docx"))
            quelle.write_bytes(daten)
            try:
                return wandle(quelle, "pdf")
            except OSError:
                raise Fehler(422, "Das Dokument ließ sich nicht umwandeln.") from None
    raise Fehler(422, "Diese Datei lässt sich nicht als PDF zeigen.")


def sicherer_name(name):
    name = unicodedata.normalize("NFC", name.replace("\\", "/").split("/")[-1])
    name = "".join(c for c in name if unicodedata.category(c)[0] != "C" or c == "\u200c")
    name = re.sub(r'[<>:"|?*]', "_", name).strip(" .")
    stamm, endung = os.path.splitext(name or "anhang")
    endung = endung[:16]
    while len((stamm + endung).encode()) > 200:
        stamm = stamm[:-1]
    return stamm, endung


def ablegen(ordner, name, daten):
    ordner.mkdir(parents=True, exist_ok=True)
    stamm, endung = sicherer_name(name)
    for n in range(1, 1000):
        ziel = ordner / f"{stamm}{f' ({n})' if n > 1 else ''}{endung}"
        try:
            f = open(ziel, "xb")
        except FileExistsError:
            continue
        try:
            with f:
                f.write(daten)
        except OSError:
            ziel.unlink(missing_ok=True)
            raise
        return ziel.name
    raise Fehler(409, "Zu viele Dateien mit diesem Namen.")


# ---------- Konten, IMAP, SMTP

ADRESSE = re.compile(r"[^\s@<>,;:\"()\[\]]+@[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+", re.I | re.A)


def empfaenger(an):
    """"a@x.de, b@y.de" -> Liste ohne Doppelte."""
    erg = list(dict.fromkeys(a for a in re.split(r"[\s,;]+", an) if a))
    falsch = next((a for a in erg if not ADRESSE.fullmatch(a)), None)
    if falsch or not erg:
        raise Fehler(422, f"Die Adresse {falsch} ist ungültig." if falsch else "Der Empfänger fehlt.")
    if len(erg) > 20:
        raise Fehler(422, "Das sind zu viele Empfänger.")
    return erg


def notizbuch(name, seiten, art):
    """Getippter Text, dahinter die Seiten mit Handschrift."""
    try:
        baeume = [lies(s) for s in seiten]
        tinte = nur_tinte(seiten)
    except AltesFormat:
        raise Unlesbar(f"Die Notizen in „{name}“ sind im alten Format.") from None
    except Exception:
        raise Unlesbar(f"„{name}“ ist nicht lesbar.") from None
    if tinte and art != "pdf":
        raise Unlesbar(f"„{name}“ hat Handschrift und geht nur als PDF.")
    text = [s for s, b in zip(seiten, baeume) if b and hat_text(b)]
    if tinte and not text:
        return tinte
    daten = baue(name, text, art)
    return haenge_an(daten, tinte) if tinte else daten


def anlagen(liste):
    """Auftrag des Boten -> [(Dateiname, Bytes, Art)]; Texte werden hier zu PDF oder Word."""
    erg, namen = [], set()
    if not isinstance(liste, list) or len(liste) > 20:
        raise Fehler(400, "Die Anhänge sind ungültig.")
    for a in liste:
        try:
            name, art = str(a["name"]), a["art"]
            if art not in ART:
                raise ValueError
            if a.get("pdf"):
                daten, art = base64.b64decode(a["pdf"], validate=True), "pdf"
                if not daten.startswith(b"%PDF"):
                    raise ValueError
                if a.get("blaetter"):
                    blaetter = [(None if b["pdf"] < 0 else b["pdf"], base64.b64decode(b.get("rm") or "", validate=True) or None)
                                for b in a["blaetter"] if not b.get("weg")]
                    weg = {b["pdf"] for b in a["blaetter"] if b.get("weg")}
                    try:
                        daten = mit_tinte(daten, blaetter, lambda rm: baue(name, [rm], "pdf"), weg)
                    except AltesFormat:
                        raise Unlesbar(f"Die Notizen in „{name}“ sind im alten Format.") from None
                    except Exception as e:
                        if any(rm for _, rm in blaetter):  # lieber nicht senden als ohne die Notizen
                            log.error("Handschrift nicht eingesetzt: %s", type(e).__name__)
                            raise Unlesbar(f"Die Handschrift in „{name}“ lässt sich nicht einsetzen.") from None
            else:
                daten = notizbuch(name, [base64.b64decode(s["rm"], validate=True) for s in a["seiten"]], art)
        except Unlesbar as e:
            raise Fehler(422, str(e)) from None
        except (KeyError, TypeError, ValueError, AttributeError, binascii.Error):
            raise Fehler(400, "Ein Anhang ist unlesbar.") from None
        if name.lower().endswith("." + art):
            name = name[:-len(art) - 1]
        stamm = sicherer_name(name.replace("/", "-").replace("\\", "-") + ".x")[0]
        n = 1
        while (datei := f"{stamm}{f' ({n})' if n > 1 else ''}.{art}").lower() in namen:
            n += 1
        namen.add(datei.lower())
        erg.append((datei, daten, art))
    if sum(len(d) for _, d, _ in erg) > MAX_ANHANG:
        raise Fehler(422, "Die Anhänge sind zusammen größer als 18 MB.")
    return erg


def konten(optionen):
    erg = {}
    for k in optionen.get("post") or []:
        if all(k.get(f) for f in ("adresse", "passwort", "imap")):
            k = dict(k, benutzer=k.get("benutzer") or k["adresse"], name=k.get("name") or k["adresse"])
            k["id"] = hashlib.sha256(f"{k['adresse']}\0{k['benutzer']}\0{k['imap']}".encode()).hexdigest()[:8]
            erg[k["id"]] = k
    return erg


def bereit(optionen):
    return bool(konten(optionen))


def wirt(angabe, port):
    host, _, p = angabe.strip().partition(":")
    return host, int(p or port)


@contextmanager
def imap(konto, ordner="INBOX", nur_lesen=True):
    host, port = wirt(konto["imap"], 993)
    kontext = ssl.create_default_context()
    if port == 143:
        m = imaplib.IMAP4(host, port, timeout=FRIST)
        m.starttls(kontext)
    else:
        m = imaplib.IMAP4_SSL(host, port, ssl_context=kontext, timeout=FRIST)
    try:
        try:
            m.login(konto["benutzer"], konto["passwort"])
        except UnicodeEncodeError:
            m.authenticate("PLAIN", lambda _: f"\0{konto['benutzer']}\0{konto['passwort']}".encode())
        if ordner:
            typ, anzahl = m.select(ordner, readonly=nur_lesen)
            if typ != "OK":
                raise imaplib.IMAP4.error("select")
            m.anzahl = int(anzahl[0])
            m.gueltig = int((m.response("UIDVALIDITY")[1] or [b"0"])[0] or 0)
        yield m
    finally:
        try:
            m.logout()
        except (OSError, imaplib.IMAP4.error):
            pass


def fetch_teilen(daten):
    """imaplib-Antwort -> [(Angaben, Kopf- bzw. Mailbytes)] je Nachricht."""
    erg = []
    for stueck in daten:
        if stueck is None:
            continue
        anfang, literal = stueck if isinstance(stueck, tuple) else (stueck, None)
        if re.match(rb"\d+ \(", anfang):
            erg.append([b"", b""])
        if not erg:
            continue
        erg[-1][0] += b" " + anfang
        if literal is not None:
            if re.search(rb"BODY\[(?:HEADER[^\]]*)?\](?:<\d+>)? \{\d+\}$", anfang):
                erg[-1][1] = literal
            else:
                erg[-1][0] += b'"' + literal + b'"'
    return erg


def angaben(meta):
    uid = re.search(rb"\bUID (\d+)", meta)
    flags = re.search(rb"FLAGS \(([^)]*)\)", meta)
    datum = re.search(rb'INTERNALDATE "([^"]+)"', meta)
    return (int(uid[1]) if uid else 0, flags[1].decode("ascii", "replace").lower() if flags else "",
            datum[1].decode("ascii", "replace").strip() if datum else "")


def ordnername(m, art):
    """Name des Ordners "gesendet" oder "papierkorb" auf dem Server, sonst None."""
    marke, kandidaten = ORDNER[art]
    typ, zeilen = m.list()
    namen = {}
    for z in zeilen if typ == "OK" else []:
        if isinstance(z, tuple):
            flags, name = z[0], b'"' + z[1] + b'"'
        else:
            t = re.match(rb'\(([^)]*)\) (?:"(?:\\.|[^"])*"|NIL) (.+)$', z or b"")
            if not t:
                continue
            flags, name = t[1], t[2]
        name = name.decode("ascii", "replace")
        if marke in flags.lower().split():
            return name
        namen[name.strip('"').lower()] = name
    return next((namen[k] for k in kandidaten if k in namen), None)


def verzeichnis(m):
    """Alle Mails des gewählten Ordners als {uid: (Ankunft, neu)}. Die Reihenfolge auf dem Server ist nicht die Zeitfolge."""
    if not m.anzahl:
        return {}
    typ, daten = m.fetch("1:*", "(UID FLAGS INTERNALDATE)")
    if typ != "OK":
        raise imaplib.IMAP4.error("fetch")
    erg = {}
    for meta, _ in fetch_teilen(daten):
        uid, flags, intern = angaben(meta)
        if not uid or "\\deleted" in flags:
            continue
        try:
            ankunft = datetime.strptime(intern, "%d-%b-%Y %H:%M:%S %z").timestamp()
        except ValueError:
            ankunft = 0
        erg[uid] = (ankunft, "\\seen" not in flags)
    return erg


def koepfe(m, uids, gesendet):
    """{uid: Angaben für die Liste}"""
    typ, daten = m.uid("FETCH", ",".join(map(str, uids)),
                       "(UID FLAGS INTERNALDATE BODYSTRUCTURE BODY.PEEK[HEADER.FIELDS (FROM TO SUBJECT DATE)])")
    if typ != "OK":
        raise imaplib.IMAP4.error("fetch")
    erg = {}
    for meta, kopfbytes in fetch_teilen(daten):
        uid, _, intern = angaben(meta)
        if not uid:
            continue
        msg = email.message_from_bytes(kopfbytes, policy=policy.compat32)
        von, adresse = absender(msg)
        if gesendet and (an := adressen(msg, "To")):
            von, adresse = ", ".join(n or x for n, x in an), an[0][1]
        anhang = re.search(rb'\("attachment"|\("application" "(?!pgp|pkcs7|x-pkcs7)', meta, re.I)
        erg[uid] = {"von": von, "adresse": adresse, "betreff": kopf(msg, "Subject"), "zeit": ortszeit(msg, intern),
                    "anhang": bool(anhang)}
    return erg


class Post:
    def __init__(self, optionen, share):
        self.konten, self.share, self.signatur = konten(optionen), share, None
        self.vorrat, self.mails, self.ordner = {}, OrderedDict(), {}
        self.funde = OrderedDict()  # (Konto, Ordner, UIDVALIDITY, neueste UID, Wort) -> (Zeit, uids)
        self.schloss = threading.Lock()

    def finden(self, mid):
        """-> (Konto, Ordnerart, UIDVALIDITY, UID)"""
        t = re.fullmatch(r"([0-9a-f]{8})([gp]?)-(\d+)-(\d+)", str(mid or ""))
        if not t or t[1] not in self.konten:
            raise Fehler(404, "Diese Mail gibt es nicht.")
        return self.konten[t[1]], KUERZEL[t[2]], int(t[3]), int(t[4])

    def name(self, konto, art):
        if art == "eingang":
            return "INBOX"
        if (konto["id"], art) not in self.ordner:
            with imap(konto, None) as m:
                self.ordner[konto["id"], art] = ordnername(m, art)
        return self.ordner[konto["id"], art]

    def vergessen(self, kid):
        for art in ("eingang", *ORDNER):
            self.vorrat.pop((kid, art), None)

    @contextmanager
    def verbunden(self, mid, nur_lesen=True):
        konto, art, gueltig, uid = self.finden(mid)
        try:
            with imap(konto, self.name(konto, art) or "INBOX", nur_lesen) as m:
                if m.gueltig != gueltig:
                    raise Fehler(404, "Diese Mail gibt es nicht mehr.")
                yield konto, m, str(uid)
        except (OSError, imaplib.IMAP4.error) as e:
            log.warning("Konto %s: %s", konto["name"], type(e).__name__)
            raise Fehler(502, f"Das Konto {konto['name']} ist nicht erreichbar.") from None

    def holen(self, mid):
        with self.schloss:
            if mid in self.mails:
                self.mails.move_to_end(mid)
                return self.mails[mid]
        with self.verbunden(mid) as (konto, m, uid):
            typ, daten = m.uid("FETCH", uid, "(RFC822.SIZE)")
            groesse = re.search(rb"RFC822\.SIZE (\d+)", b" ".join(x for x in daten if isinstance(x, bytes)))
            if typ != "OK" or not groesse:
                raise Fehler(404, "Diese Mail gibt es nicht mehr.")
            if int(groesse[1]) > MAX_MAIL:
                raise Fehler(413, "Diese Mail ist zu groß.")
            typ, daten = m.uid("FETCH", uid, "(UID INTERNALDATE BODY.PEEK[])")
            teile = [t for t in fetch_teilen(daten) if t[1]]
            if typ != "OK" or not teile:
                raise Fehler(404, "Diese Mail gibt es nicht mehr.")
            meta, roh = teile[0]
        msg = email.message_from_bytes(roh, policy=policy.compat32)
        erg = (konto, msg, angaben(meta)[2], len(roh))
        with self.schloss:
            self.mails[mid] = erg
            while len(self.mails) > 1 and (len(self.mails) > 8 or sum(e[3] for e in self.mails.values()) > MAX_MAIL):
                self.mails.popitem(last=False)
        return erg

    def mail(self, mid):
        konto, msg, intern, _ = self.holen(mid)
        von, adresse = absender(msg)
        a, f = lesefassung(msg)
        anhaenge = [{"nr": nr, "name": name, "art": art(name, typ), "groesse": len(daten),
                     "seiten": seitenzahl(art(name, typ), daten)}
                    for nr, (name, typ, daten) in enumerate(anhangsliste(msg), 1)]
        return {"id": mid, "konto": konto["name"], "von": von, "adresse": adresse,
                "an": ", ".join(n or x for n, x in adressen(msg, "To")), "betreff": kopf(msg, "Subject"),
                "antwort_an": ", ".join(x for _, x in antwortziele(msg, konto)),
                "alle": [x for _, x in weitere(msg, konto)], "eigene": konto["adresse"],
                "signiert": self.signiert(konto), "zeit": ortszeit(msg, intern), "absaetze": a, "frueher": f, "anhaenge": anhaenge}

    def signiert(self, konto):
        """Ginge eine Antwort aus diesem Konto mit S/MIME-Signatur hinaus?"""
        try:
            return bool(self.signatur and self.signatur.fuer(konto["adresse"]))
        except Unbrauchbar:
            return False

    def anhang(self, mid, nr):
        liste = anhangsliste(self.holen(mid)[1])
        if not str(nr).isdigit() or not 1 <= int(nr) <= len(liste):
            raise Fehler(404, "Diesen Anhang gibt es nicht.")
        return liste[int(nr) - 1]

    def gelesen(self, mid):
        with self.verbunden(mid, nur_lesen=False) as (konto, m, uid):
            m.uid("STORE", uid, "+FLAGS.SILENT", "(\\Seen)")
        self.vergessen(konto["id"])

    def verschieben(self, mid, ziel):
        """In den Papierkorb oder von dort zurück. Der Server führt, alle Programme sehen dasselbe."""
        konto, art, _, _ = self.finden(mid)
        if ziel not in ("papierkorb", "zurueck") or (ziel == "zurueck") != (art == "papierkorb"):
            raise Fehler(400, "Das Ziel ist ungültig.")
        try:
            nach = self.name(konto, "papierkorb")
            if ziel == "zurueck":
                msg, ich = self.holen(mid)[1], konto["adresse"].lower()
                # Eine Mail an sich selbst lag im Eingang und gehört dorthin zurück
                an_mich = ich in {a.lower() for _, a in adressen(msg, "To") + adressen(msg, "Cc")}
                eigen = absender(msg)[1].lower() == ich and not an_mich
                nach = self.name(konto, "gesendet") if eigen else "INBOX"
        except (OSError, imaplib.IMAP4.error):
            raise Fehler(502, f"Das Konto {konto['name']} ist nicht erreichbar.") from None
        if not nach:
            raise Fehler(409, f"Das Konto {konto['name']} hat keinen Papierkorb.")
        with self.verbunden(mid, nur_lesen=False) as (_, m, uid):
            kann = m.capability()[1][0].upper().split()
            if b"MOVE" in kann:
                typ, _ = m.uid("MOVE", uid, nach)
            else:
                typ, daten = m.uid("FETCH", uid, "(FLAGS)")
                if typ == "OK" and any(daten):  # sonst ist sie schon weg
                    typ, _ = m.uid("COPY", uid, nach)
                    if typ == "OK":
                        typ, _ = m.uid("STORE", uid, "+FLAGS.SILENT", "(\\Deleted)")
                        if b"UIDPLUS" in kann:
                            m.uid("EXPUNGE", uid)
            if typ != "OK":
                raise Fehler(502, "Die Mail ließ sich nicht verschieben.")
        self.vergessen(konto["id"])
        with self.schloss:
            self.mails.pop(mid, None)

    def antwort(self, mid, text, begonnen=lambda an: None, anhaenge=(), alle=False):
        """-> Antwortdaten. begonnen(True) kurz vor dem Versand, begonnen(False), wenn sicher nichts hinausging."""
        konto, msg, _, _ = self.holen(mid)
        ziele = antwortziele(msg, konto)
        if not ziele:
            raise Fehler(422, "Diese Mail hat keine Antwortadresse.")
        neu = EmailMessage()
        betreff = kopf(msg, "Subject")
        neu["From"] = konto["adresse"]
        dazu = weitere(msg, konto) if alle else []
        try:
            for feld, wer in (("To", ziele), ("Cc", dazu)):
                if wer:
                    neu[feld] = ", ".join(email.utils.formataddr((n, a)) if a.isascii() else a for n, a in wer)
        except ValueError:
            raise Fehler(422, "Die Antwortadresse ist fehlerhaft.") from None
        neu["Subject"] = betreff if re.match(r"(?i)\s*(re|aw)\s*:", betreff) else f"Re: {betreff}"
        neu["Date"] = email.utils.localtime()
        neu["Message-ID"] = email.utils.make_msgid(domain=konto["adresse"].rsplit("@", 1)[-1])
        ids = re.findall(r"<[^<>\s]+>", rohkopf(msg, "Message-ID"))
        if ids:
            bezug = re.findall(r"<[^<>\s]+>", rohkopf(msg, "References") or rohkopf(msg, "In-Reply-To"))
            neu["In-Reply-To"] = ids[0]
            neu["References"] = " ".join(bezug[-20:] + ids[:1])
        an = [a for _, a in ziele + dazu]

        def danach(fertig):
            _, art, _, uid = self.finden(mid)
            with imap(konto, self.name(konto, art) or "INBOX", nur_lesen=False) as m:
                m.uid("STORE", str(uid), "+FLAGS.SILENT", "(\\Answered \\Seen)")
                self.kopie(konto, m, fertig)
        return self.hinaus(konto, neu, text, anhaenge, an, begonnen, danach)

    def absenderkonto(self):
        """Neue Mails gehen aus dem Konto mit Signatur hinaus, sonst aus dem ersten."""
        return next((k for k in self.konten.values() if self.signiert(k)), next(iter(self.konten.values())))

    def neue(self, an, betreff, text, begonnen=lambda an: None, anhaenge=(), weiter=None, mit=()):
        """weiter: Kennung einer Mail, die samt den Anhängen Nr. mit weitergeleitet wird."""
        konto = self.absenderkonto()
        if weiter:
            konto, msg, _, _ = self.holen(weiter)
            text = (text.rstrip() + "\n\n" if text.strip() else "") + weitergeleitet(msg)
            anhaenge = [*anhaenge, *(self.anhang(weiter, nr) for nr in mit)]
            if sum(len(a[-1]) if isinstance(a[-1], bytes) else len(a[1]) for a in anhaenge) > MAX_ANHANG:
                raise Fehler(422, "Die Anhänge sind zusammen größer als 18 MB.")
        ziele = empfaenger(an)
        neu = EmailMessage()
        neu["From"] = konto["adresse"]
        try:
            neu["To"] = ", ".join(ziele)
            neu["Subject"] = " ".join(betreff.split())
        except ValueError:
            raise Fehler(422, "Die Adresse ist fehlerhaft.") from None
        neu["Date"] = email.utils.localtime()
        neu["Message-ID"] = email.utils.make_msgid(domain=konto["adresse"].rsplit("@", 1)[-1])

        def danach(fertig):
            with imap(konto) as m:
                self.kopie(konto, m, fertig)
            if weiter:
                with suppress(Fehler), self.verbunden(weiter, nur_lesen=False) as (_, m, uid):
                    m.uid("STORE", uid, "+FLAGS.SILENT", "($Forwarded)")
        return self.hinaus(konto, neu, text, anhaenge, ziele, begonnen, danach)

    def hinaus(self, konto, neu, text, anhaenge, ziele, begonnen, danach):
        """Text und Anhänge einsetzen, unterschreiben, senden, Kopie ablegen."""
        neu.set_content(text)
        for name, x, y in anhaenge:
            if isinstance(y, bytes):  # aus der weitergeleiteten Mail: (Name, Typ, Bytes)
                haupt, _, unter = (x if re.fullmatch(r"(?!multipart|message|text)[\w.+-]+/[\w.+-]+", x, re.A)
                                   else "application/octet-stream").partition("/")
                neu.add_attachment(y, maintype=haupt, subtype=unter, filename=name)
            else:
                neu.add_attachment(x, maintype=ART[y][0], subtype=ART[y][1], filename=name)
        try:
            neu = self.signatur and self.signatur.unterschreibe(neu, konto["adresse"]) or neu
        except Unbrauchbar as e:
            raise Fehler(409, str(e)) from None
        weg = self.senden(konto, neu, ziele, begonnen) or []
        ok = {"ok": True, "an": ", ".join(z for z in ziele if z not in weg)}
        # ab hier ist die Mail raus: nichts darf mehr als Fehler enden
        try:
            danach(neu)
        except Exception as e:
            log.warning("Konto %s, Gesendet-Kopie: %s", konto["name"], type(e).__name__)
            ok["hinweis"] = "Gesendet, aber ohne Kopie im Gesendet-Ordner."
        if weg:
            ok["hinweis"] = "Nicht zugestellt an " + ", ".join(weg)
        return ok

    def senden(self, konto, neu, ziele, begonnen=lambda an: None):
        host, port = wirt(konto.get("smtp") or "", int(konto.get("smtp_port") or 465))
        kontext = ssl.create_default_context()
        unklar = False
        try:
            if port == 465:
                s = smtplib.SMTP_SSL(host, port, context=kontext, timeout=FRIST)
            else:
                s = smtplib.SMTP(host, port, timeout=FRIST)
            try:
                if port != 465:
                    s.starttls(context=kontext)
                s.login(konto["benutzer"], konto["passwort"])
                begonnen(True)
                unklar = True
                if isinstance(neu, bytes):  # unterschrieben: genau diese Bytes
                    abgelehnt = s.sendmail(konto["adresse"], ziele, neu)
                else:
                    abgelehnt = s.send_message(neu, from_addr=konto["adresse"], to_addrs=ziele)
            finally:
                try:
                    s.quit()
                except (OSError, smtplib.SMTPException):
                    s.close()
        except (OSError, smtplib.SMTPException, ValueError) as e:
            log.warning("Konto %s, Versand: %s", konto["name"], type(e).__name__)
            abgebrochen = isinstance(e, smtplib.SMTPServerDisconnected) or isinstance(e, OSError) and not isinstance(e, smtplib.SMTPException)
            if unklar and abgebrochen:
                raise Fehler(502, "Unklar, ob gesendet. Bitte im Gesendet-Ordner nachsehen.", unklar=True) from None
            begonnen(False)
            # Eine endgültige Absage (5xx) ist kein Ausfall: sonst versucht der Bote sie ewig neu und alles dahinter wartet
            codes = [c for c, _ in e.recipients.values()] if isinstance(e, smtplib.SMTPRecipientsRefused) else \
                [e.smtp_code] if isinstance(e, (smtplib.SMTPSenderRefused, smtplib.SMTPDataError)) else []
            if isinstance(e, ValueError) or codes and all(c >= 500 for c in codes):
                raise Fehler(422, "Der Mailserver nimmt die Antwort nicht an.") from None
            raise Fehler(502, "Die Antwort wurde nicht gesendet.") from None
        return list(abgelehnt or ())

    def kopie(self, konto, m, neu):
        self.vergessen(konto["id"])
        if "gmail" in konto["imap"] or "googlemail" in konto["imap"]:
            return  # Gmail legt die Kopie selbst ab
        ordner = ordnername(m, "gesendet")
        if not ordner:
            raise imaplib.IMAP4.error("kein Gesendet-Ordner")
        typ, _ = m.append(ordner, "\\Seen", imaplib.Time2Internaldate(time.time()),
                          neu if isinstance(neu, bytes) else neu.as_bytes(policy=policy.SMTP))
        if typ != "OK":
            raise imaplib.IMAP4.error("append")

    def bekannte(self):
        """Adressen aus den letzten Mails: zuerst, wem oft geschrieben wurde, dann, wer zuletzt schrieb."""
        eigene = {k["adresse"].lower() for k in self.konten.values()}
        namen, rang = {}, {}
        for kid, konto in self.konten.items():
            for art in ("gesendet", "eingang"):
                try:
                    ordner = self.name(konto, art)
                    if not ordner:
                        continue
                    with imap(konto, ordner) as m:
                        if not m.anzahl:
                            continue
                        _, daten = m.fetch(f"{max(1, m.anzahl - 1999)}:*", "(UID INTERNALDATE BODY.PEEK[HEADER.FIELDS (FROM TO CC)])")
                except (OSError, imaplib.IMAP4.error) as e:
                    log.warning("Konto %s, Adressen: %s", konto["name"], type(e).__name__)
                    continue
                for nr, (_, roh) in enumerate(fetch_teilen(daten)):
                    msg = email.message_from_bytes(roh, policy=policy.compat32)
                    for feld in ("To", "Cc") if art == "gesendet" else ("From",):
                        for name, adresse in adressen(msg, feld):
                            a = adresse.lower()
                            if a in eigene or KEIN_MENSCH.search(a) or not ADRESSE.fullmatch(a):
                                continue
                            if name and name.lower() != a:
                                namen[a] = name
                            alt = rang.get(a, (0, 0))
                            rang[a] = (alt[0] + (art == "gesendet"), max(alt[1], nr))
        return [{"name": namen.get(a, ""), "adresse": a} for a in sorted(rang, key=rang.get, reverse=True)[:1500]]

    def stand(self, kid, art):
        """-> (Vorratseintrag, gescheitert); bei Ausfall der letzte bekannte Stand."""
        alt = self.vorrat.get((kid, art))
        if alt and time.monotonic() - alt["t"] < VORRAT_S:
            return alt, False
        konto = self.konten[kid]
        try:
            ordner = self.name(konto, art)
            neu = {"t": time.monotonic(), "gueltig": 0, "alle": {}, "koepfe": {}}
            if ordner:
                with imap(konto, ordner) as m:
                    neu |= {"gueltig": m.gueltig, "alle": verzeichnis(m)}
            if alt and alt["gueltig"] == neu["gueltig"]:
                neu["koepfe"] = {u: k for u, k in alt["koepfe"].items() if u in neu["alle"]}
        except Exception as e:
            log.warning("Konto %s: %s", konto["name"], type(e).__name__)
            return alt or {"gueltig": 0, "alle": {}, "koepfe": {}}, True
        self.vorrat[kid, art] = neu
        return neu, False

    def suchen(self, kid, art, st, worte):
        """-> (uids der Mails, in denen alle Wörter vorkommen, gescheitert). Kopf und Text durchsucht der Mailserver."""
        erg = set(st["alle"])
        neueste = max(st["alle"], default=0)       # neue Post macht die gemerkten Funde ungültig
        offen = []
        for w in worte:
            alt = self.funde.get((kid, art, st["gueltig"], neueste, w))
            if alt and time.monotonic() - alt[0] < VORRAT_S:
                erg &= alt[1]
            else:
                offen.append(w)
        if not erg or not offen:
            return erg, False
        konto = self.konten[kid]
        try:
            with imap(konto, self.name(konto, art)) as m:
                if m.gueltig != st["gueltig"]:
                    raise imaplib.IMAP4.error("UIDVALIDITY")
                for w in offen:
                    m.literal = w.encode()
                    typ, daten = m.uid("SEARCH", "CHARSET", "UTF-8", "TEXT")
                    if typ != "OK":
                        raise imaplib.IMAP4.error("search")
                    uids = {int(u) for z in daten if z for u in z.split()}
                    self.funde[kid, art, st["gueltig"], neueste, w] = (time.monotonic(), uids)
                    while len(self.funde) > 50:
                        self.funde.popitem(last=False)
                    erg &= uids
            return erg, False
        except Exception as e:
            log.warning("Konto %s, Suche: %s", konto["name"], type(e).__name__)
            return set(), True

    def nachladen(self, kid, art, st, uids):
        """Köpfe für die gezeigte Seite holen; True, wenn das scheitert."""
        fehlt = [u for u in uids if u not in st["koepfe"]]
        if not fehlt:
            return False
        konto = self.konten[kid]
        try:
            with imap(konto, self.name(konto, art)) as m:
                if m.gueltig != st["gueltig"]:
                    raise imaplib.IMAP4.error("UIDVALIDITY")
                st["koepfe"] |= koepfe(m, fehlt, art == "gesendet")
            return False
        except Exception as e:
            log.warning("Konto %s: %s", konto["name"], type(e).__name__)
            self.vorrat.pop((kid, art), None)
            return True


def einrichten(app, optionen, daten):
    post = Post(optionen, Path(os.environ.get("FOLIO_SHARE", "/share")))
    post.signatur = Signatur(optionen, daten)

    def nur_eingerichtet():
        if not post.konten:
            raise Fehler(409, "Mail ist noch nicht eingerichtet.", einrichten=True)

    async def liste(request):
        nur_eingerichtet()
        s = request.query.get("seite", "1")
        if not s.isdigit() or not 1 <= int(s) <= 500:
            raise Fehler(400, "Seite ungültig.")
        s, art = int(s), request.query.get("ordner", "eingang")
        if art not in KUERZEL.values():
            raise Fehler(400, "Diesen Ordner gibt es nicht.")
        staende = dict(zip(post.konten, await asyncio.gather(
            *(asyncio.to_thread(post.stand, k, art) for k in post.konten))))
        worte = request.query.get("suche", "")[:200].split()[:6]
        funde = dict(zip(staende, await asyncio.gather(
            *(asyncio.to_thread(post.suchen, k, art, st, worte) for k, (st, _) in staende.items()))))
        alle = sorted(((a, k, u) for k, (st, _) in staende.items() for u, (a, _) in st["alle"].items()
                       if u in funde[k][0]), reverse=True)
        seite = alle[(s - 1) * JE_SEITE:s * JE_SEITE]
        kaputt = await asyncio.gather(*(asyncio.to_thread(
            post.nachladen, k, art, st, [u for _, kk, u in seite if kk == k]) for k, (st, _) in staende.items()))
        zeichen = next(z for z, a in KUERZEL.items() if a == art)
        mails = [{"id": f"{k}{zeichen}-{staende[k][0]['gueltig']}-{u}", "konto": post.konten[k]["name"],
                  **staende[k][0]["koepfe"][u], "neu": staende[k][0]["alle"][u][1]}
                 for _, k, u in seite if u in staende[k][0]["koepfe"]]
        return web.json_response({
            "stand": datetime.now(BERLIN).strftime("%Y-%m-%dT%H:%M"),
            "mails": mails,
            "seiten": max(1, -(-len(alle) // JE_SEITE)),
            "fehler": [post.konten[k]["name"] for (k, (_, f)), n in zip(staende.items(), kaputt) if f or n or funde[k][1]]})

    async def mail(request):
        nur_eingerichtet()
        return web.json_response(await asyncio.to_thread(post.mail, request.query.get("id")))

    async def rumpf(request):
        nur_eingerichtet()
        d = await request.json()
        if not isinstance(d, dict):
            raise Fehler(400, "Anfrage ungültig.")
        return d

    async def gelesen(request):
        d = await rumpf(request)
        await asyncio.to_thread(post.gelesen, d.get("id"))
        return web.json_response({"ok": True})

    async def verschieben(request):
        d = await rumpf(request)
        ids = d["ids"] if isinstance(d.get("ids"), list) else [d.get("id")]
        for mid in ids[:100]:
            await asyncio.to_thread(post.verschieben, mid, d.get("ziel"))
        return web.json_response({"ok": True})

    # Kennungen, deren Versand begonnen hat. Stirbt die Zentrale zwischen Versand und Merken der Antwort,
    # darf der wiederholte Auftrag die Mail nicht ein zweites Mal senden.
    versand = daten / "post-versand.json"

    def begonnene():
        try:
            return json.loads(versand.read_text("utf-8"))
        except (OSError, ValueError):
            return {}

    def merke(kennung, an):
        alle = {k: t for k, t in begonnene().items() if t > time.time() - 7 * 24 * 3600 and k != kennung}
        if an:
            alle[kennung] = time.time()
        neu = versand.with_suffix(".neu")
        with open(neu, "w", encoding="utf-8") as f:
            json.dump(alle, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(neu, versand)

    async def absenden(request, d, versenden):
        """versenden(text, begonnen, anhaenge) höchstens einmal je Kennung."""
        text = d.get("text") or ""
        kennung = request.headers.get("X-Kennung", "")
        try:
            if kennung in begonnene():
                raise Fehler(502, "Unklar, ob gesendet. Bitte im Gesendet-Ordner nachsehen.", unklar=True)
            anhaenge = await asyncio.to_thread(anlagen, d.get("anhaenge") or [])
            if not isinstance(text, str) or not text.strip() and not anhaenge and not d.get("weiter"):
                raise Fehler(400, "Die Mail ist leer.")
            return web.json_response(await asyncio.to_thread(versenden, text, lambda an: merke(kennung, an), anhaenge))
        except Fehler as e:
            r = web.json_response(e.inhalt, status=e.status)
            r[MERKEN] = bool(e.inhalt.get("unklar"))  # nicht blind noch einmal senden
            return r

    async def antwort(request):
        d = await rumpf(request)
        return await absenden(request, d, lambda t, b, a: post.antwort(d.get("id"), t, b, a, bool(d.get("alle"))))

    async def neue(request):
        d = await rumpf(request)
        an, betreff = str(d.get("an") or ""), str(d.get("betreff") or "")
        weiter = str(d.get("weiter") or "")
        mit = d["mit"][:50] if isinstance(d.get("mit"), list) else []
        return await absenden(request, d, lambda t, b, a: post.neue(an, betreff, t, b, a, weiter, mit))

    gemerkt = {"zeit": 0.0, "adressen": None}   # die Abfrage liest tausende Köpfe: eine halbe Stunde merken

    async def bekannte(_):
        nur_eingerichtet()
        konto = post.absenderkonto()
        if gemerkt["adressen"] is None or time.time() - gemerkt["zeit"] > 1800:
            gemerkt.update(adressen=await asyncio.to_thread(post.bekannte), zeit=time.time())
        return web.json_response({"von": konto["adresse"], "signiert": post.signiert(konto), "adressen": gemerkt["adressen"]})

    async def anhang(request):
        nur_eingerichtet()
        q = request.query
        name, typ, daten = await asyncio.to_thread(post.anhang, q.get("id"), q.get("nr"))
        if q.get("pdf") == "1":
            daten = await asyncio.to_thread(als_pdf, name, typ, daten)
            if art(name, typ) != "pdf":
                name = os.path.splitext(name)[0] + ".pdf"
            typ = "application/pdf"
        if not re.fullmatch(r"[\w.+-]+/[\w.+-]+", typ, re.A):
            typ = "application/octet-stream"
        return web.Response(body=daten, headers={
            "Content-Type": typ, "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name, safe='', errors='replace')}"})

    async def ablage(request):
        d = await rumpf(request)
        ordner = {"fachtexte": "fachtexte", "verwaltung": "verwaltung-eingang"}.get(str(d.get("ziel")))
        if not ordner:
            raise Fehler(400, "Unbekanntes Ziel.")
        name, _, inhalt = await asyncio.to_thread(post.anhang, d.get("id"), d.get("nr"))
        try:
            datei = await asyncio.to_thread(ablegen, post.share / ordner, name, inhalt)
        except OSError as e:
            log.warning("Ablegen: %s", type(e).__name__)
            raise Fehler(500, "Die Datei konnte nicht abgelegt werden.") from None
        return web.json_response({"ok": True, "datei": datei})

    async def zertifikat(request):
        """Die .p12 für die Signatur; das Passwort steht in den Optionen."""
        roh = await request.read()
        if not 100 < len(roh) < 100_000 or roh[0] != 0x30:
            raise Fehler(400, "Das ist keine .p12-Datei.")
        await asyncio.to_thread(post.signatur.lege, roh)
        return web.json_response({"ok": True})

    async def zertifikatstand(_):
        try:
            teile = await asyncio.to_thread(post.signatur.lade)
        except Unbrauchbar as e:
            raise Fehler(409, str(e)) from None
        return web.json_response({
            "datei": post.signatur.datei.exists(), "passwort": bool(post.signatur.passwort),
            "adressen": sorted(adressen_im(teile[1])) if teile else [],
            "bis": teile[1].not_valid_after_utc.date().isoformat() if teile else ""})

    app.router.add_get("/post/zertifikat", zertifikatstand)
    app.router.add_put("/post/zertifikat", zertifikat)
    app.router.add_get("/post", liste)
    app.router.add_get("/post/mail", mail)
    app.router.add_get("/post/anhang", anhang)
    app.router.add_post("/post/gelesen", gelesen)
    app.router.add_post("/post/verschieben", verschieben)
    app.router.add_post("/post/antwort", antwort)
    app.router.add_post("/post/neu", neue)
    app.router.add_get("/post/adressen", bekannte)
    app.router.add_post("/post/ablegen", ablage)
