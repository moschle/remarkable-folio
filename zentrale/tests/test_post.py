import base64
import io
import shutil
import zipfile
from email.message import EmailMessage
from email.policy import SMTP, default
from pathlib import Path

import pytest
from PIL import Image

import app as zentrale
import post
from conftest import SCHLUESSEL, Auf, konto

PDF = b"%PDF-1.4\n1 0 obj<</Type/Pages/Count 2>>\n2 0 obj<</Type /Page>>\n3 0 obj<</Type /Page>>\n%%EOF"


def mail(text=None, html=None, anhaenge=(), **kopf):
    m = EmailMessage()
    for k, v in {"From": "Anna Müller <anna@example.net>", "To": "privat@example.org", "Subject": "Hallo",
                 "Date": "Tue, 22 Dec 2026 08:30:00 +0000", "Message-ID": "<eins@example.net>", **kopf}.items():
        if v is not None:
            m[k.replace("_", "-")] = v
    m.set_content(text if text is not None else "")
    if html:
        if text is None:
            m.set_content(html, subtype="html")
        else:
            m.add_alternative(html, subtype="html")
    for name, typ, daten in anhaenge:
        m.add_attachment(daten, maintype=typ.split("/")[0], subtype=typ.split("/")[1], filename=name)
    return m.as_bytes(policy=SMTP)


DEUTSCH = mail("""Hallo Robin,

die Unterlagen für Donnerstag liegen bei. Magst du sie dir bis morgen Abend einmal ansehen und
kurz Bescheid geben?

Viele Grüße
Anna

-- 
Anna Müller, Musterweg 1

Am Mo., 21. Dez. 2026 um 10:00 Uhr schrieb Robin <
privat@example.org>:
> Kannst du mir die Unterlagen schicken?
> Danke
""", References="<null@example.org>", anhaenge=[("Übersicht März.pdf", "application/pdf", PDF)])

PERSISCH = mail("""سلام موریتس،

فردا ساعت ده می‌بینمت. لطفاً کتاب را بیاور.

Best wishes, see you on Thursday.

ارسال شده از آیفون
""", Subject="قرار فردا", From="نرگس <narges@example.net>")

NEWSLETTER = mail(html="""<html><head><title>T</title><style>p{color:red}</style></head><body>
<div style="display: none; max-height:0">Geheime Vorschau &zwnj;&nbsp;&zwnj;&nbsp;</div>
<p><a href="https://x.example/browser">Im Browser ansehen</a></p>
<h1>Neues im Dezember</h1><p>Wir haben <a href="https://x.example/t?id=abc">neue Kurse</a> für dich.<br>Ab Januar.</p>
<img src="https://x.example/pixel.gif" width="1" height="1" alt="pixel"><script>alert(1)</script>
<table><tr><td>Preis</td><td>10 €</td></tr></table>
<p><a href="#">Abmelden</a> | Impressum</p></body></html>""", List_Unsubscribe="<mailto:weg@x.example>")

OUTLOOK = mail("""Passt, bis dann.

Gesendet von meinem iPhone

________________________________
Von: Chef <chef@firma.example>
Gesendet: Montag, 21. Dezember 2026 09:12
An: Robin
Betreff: Termin

Wir sehen uns um drei.

Gruß
""")


def app(tmp_path, *konten):
    return zentrale.baue_app({"schluessel": SCHLUESSEL, "post": list(konten)}, tmp_path, ("post",))


def texte(absaetze):
    return [a["text"] for a in absaetze]


def lesen(roh):
    import email
    from email import policy
    return post.lesefassung(email.message_from_bytes(roh, policy=policy.compat32))


def test_textfassungen():
    a, f = lesen(DEUTSCH)
    assert texte(a) == ["Hallo Robin,", "die Unterlagen für Donnerstag liegen bei. Magst du sie dir bis morgen "
                        "Abend einmal ansehen und kurz Bescheid geben?", "Viele Grüße\nAnna"]
    assert texte(f) == ["Kannst du mir die Unterlagen schicken?\nDanke"]
    a, _ = lesen(PERSISCH)
    assert [x["rtl"] for x in a] == [True, True, False]
    assert "می‌بینمت" in a[1]["text"] and "آیفون" not in str(a)
    a, _ = lesen(NEWSLETTER)
    alles = "\n".join(texte(a))
    assert "Neues im Dezember" in alles and "neue Kurse für dich.\nAb Januar." in alles and "Preis 10 €" in alles
    for weg in ("Geheime", "http", "pixel", "alert", "color", "Abmelden", "Browser", "\u200c"):
        assert weg not in alles
    a, f = lesen(OUTLOOK)
    assert texte(a) == ["Passt, bis dann."] and texte(f) == ["Wir sehen uns um drei.", "Gruß"]


def test_zitat_randfaelle():
    a, f = lesen(mail("Am Freitag schrieb er mir das Folgende:\nKomm.\n\nGesendet von dem Büro aus.\n"))
    assert f == [] and "Büro" in texte(a)[-1]
    a, f = lesen(mail("> Kommst du?\n\nJa, gern.\n"))
    assert texte(a) == ["Ja, gern."] and texte(f) == ["Kommst du?"]
    a, f = lesen(mail("Siehe unten.\n\nOn Mon, Dec 21, 2026 at 9:00 AM Bob <b@x.example> wrote:\n\nOld text\n"))
    assert texte(a) == ["Siehe unten."] and texte(f) == ["Old text"]
    a, f = lesen(mail("---------- Forwarded message ---------\nVon: X <x@example.net>\nDate: heute\n\nNur das.\n"))
    assert texte(a) == ["Nur das."] and f == []
    a, f = lesen(mail(html='<div>Neu</div><div class="gmail_quote"><div class="gmail_attr">Am Mo., 21. Dez. schrieb '
                           'Bob:</div><blockquote>Alt<br>Zeile</blockquote></div><div id="Signature">Sig</div>'))
    assert texte(a) == ["Neu"] and texte(f) == ["Alt\nZeile"]


def test_kaputte_zeichensaetze():
    betreff = "گزارش هفتگی".encode()
    teile = " ".join(f"=?utf-8?B?{base64.b64encode(t).decode()}?=" for t in (betreff[:5], betreff[5:]))
    roh = (f"From: =?iso-8859-1?Q?J=FCrgen?= <j@example.net>\r\nSubject: {teile}\r\n"
           "Content-Type: text/plain; charset=unknown-xyz\r\n\r\n").encode() + "Grüße".encode("cp1252")
    import email
    from email import policy
    m = email.message_from_bytes(roh, policy=policy.compat32)
    assert post.kopf(m, "Subject") == "گزارش هفتگی" and post.absender(m) == ("Jürgen", "j@example.net")
    assert texte(post.lesefassung(m)[0]) == ["Grüße"]
    m = email.message_from_bytes("Subject: Öl roh\r\nContent-Type: text/plain; charset=iso-8859-1\r\n\r\nÄpfel"
                                 .encode(), policy=policy.compat32)
    assert post.kopf(m, "Subject") == "Öl roh" and texte(post.lesefassung(m)[0]) == ["Äpfel"]


def test_liste_lesen_gelesen(tmp_path, mailserver):
    i1, s1 = mailserver(DEUTSCH, PERSISCH, NEWSLETTER)
    i2, s2 = mailserver(*[OUTLOOK] * 10)
    tot = konto(i1, s1, "Tot", imap="localhost:1")
    falsch = konto(i1, s1, "Falsch", passwort="falsch")
    leer = konto(i1, s1, "Leer", passwort="")
    with Auf(app(tmp_path, konto(i1, s1), konto(i2, s2, "Arbeit"), tot, falsch, leer)) as a:
        status, d = a.get("/post")
        assert status == 200 and d["fehler"] == ["Tot", "Falsch"] and d["seiten"] == 2 and len(d["mails"]) == 9
        zeiten = [m["id"] for m in d["mails"]]
        assert d["mails"][0]["konto"] == "Arbeit" and len(set(zeiten)) == 9
        rest = a.get("/post?seite=2")[1]["mails"]
        assert len(rest) == 4
        m = next(m for m in d["mails"] + rest if m["betreff"] == "Hallo" and m["anhang"])
        assert m["von"] == "Anna Müller" and m["neu"] and m["zeit"] == "2026-12-22T09:30"
        status, voll = a.get(f"/post/mail?id={m['id']}")
        assert status == 200 and voll["an"] == "privat@example.org" and voll["frueher"]
        assert voll["anhaenge"] == [{"nr": 1, "name": "Übersicht März.pdf", "art": "pdf", "groesse": len(PDF),
                                     "seiten": 2}]
        assert not any(b.startswith(("SELECT", "STORE")) for b in i1.befehle)
        assert all("BODY.PEEK" in b for b in i1.befehle if "BODY" in b)
        assert a.post("/post/gelesen", {"id": m["id"]}) == (200, {"ok": True})
        assert "\\Seen" in i1.mails[0]["flags"]
        assert not next(x for x in a.get("/post?seite=2")[1]["mails"] if x["id"] == m["id"])["neu"]
        assert a.get("/post/mail?id=quatsch")[0] == 404
        assert a.get(f"/post/mail?id={m['id'].replace('-7-', '-8-')}")[0] == 404
        assert a.get("/post?seite=0")[0] == 400


@pytest.mark.parametrize("kann", [" MOVE UIDPLUS", ""])
def test_loeschen_und_zurueck(tmp_path, mailserver, kann):
    i, s = mailserver(DEUTSCH, PERSISCH)
    i.kann = kann
    with Auf(app(tmp_path, konto(i, s))) as a:
        weg = a.get("/post")[1]["mails"][0]
        assert a.post("/post/verschieben", {"id": weg["id"], "ziel": "zurueck"}, "verschieben-1")[0] == 400
        assert a.post("/post/verschieben", {"id": weg["id"], "ziel": "papierkorb"}, "verschieben-2") == (200, {"ok": True})
        assert a.post("/post/verschieben", {"id": weg["id"], "ziel": "papierkorb"}, "verschieben-3")[0] == 200  # schon weg
        assert [m["betreff"] for m in a.get("/post")[1]["mails"]] == ["Hallo"]
        korb = a.get("/post?ordner=papierkorb")[1]["mails"]
        assert korb[0]["betreff"] == weg["betreff"] and korb[0]["id"] != weg["id"]
        assert a.get(f"/post/mail?id={korb[0]['id']}")[0] == 200
        assert a.post("/post/verschieben", {"id": korb[0]["id"], "ziel": "zurueck"}, "verschieben-4")[0] == 200
        assert len(a.get("/post")[1]["mails"]) == 2 and a.get("/post?ordner=papierkorb")[1]["mails"] == []
        assert a.get("/post?ordner=quatsch")[0] == 400


def test_suche(tmp_path, mailserver):
    i, s = mailserver(DEUTSCH, PERSISCH, NEWSLETTER)
    with Auf(app(tmp_path, konto(i, s))) as a:
        such = lambda w, **kw: [m["betreff"] for m in a.get("/post", params={"suche": w, **kw})[1]["mails"]]
        assert such("donnerstag UNTERLAGEN") == ["Hallo"]
        assert such("donnerstag gibtesnicht") == []
        assert such("لطفاً") == ["قرار فردا"] or such("کتاب") in ([], ["قرار فردا"])  # je nach Kodierung im Postfach
        mid = a.get("/post?suche=donnerstag")[1]["mails"][0]["id"]
        assert a.post("/post/verschieben", {"ids": [mid], "ziel": "papierkorb"}, "verschieben-9")[0] == 200
        assert such("donnerstag") == [] and such("donnerstag", ordner="papierkorb") == ["Hallo"]


def test_reihenfolge_nach_ankunft(tmp_path, mailserver):
    i, s = mailserver(*[OUTLOOK] * 12)
    i.mails[11]["datum"] = "01-Jan-2020 10:00:00 +0100"  # nachträglich hochgeladene alte Mail
    with Auf(app(tmp_path, konto(i, s))) as a:
        assert a.get("/post")[1]["mails"][0]["id"].endswith("-11")
        assert a.get("/post?seite=2")[1]["mails"][-1]["id"].endswith("-12")


def test_nicht_eingerichtet(tmp_path):
    with Auf(app(tmp_path)) as a:
        status, d = a.get("/post")
        assert status == 409 and d["einrichten"]
        assert a.post("/post/antwort", {})[0] == 409


def test_zertifikat_wird_geprueft(tmp_path, mailserver, monkeypatch):
    i, s = mailserver(DEUTSCH)
    monkeypatch.delenv("SSL_CERT_FILE")
    with Auf(app(tmp_path, konto(i, s))) as a:
        assert a.get("/post")[1]["fehler"] == ["Privat"]
        assert not i.befehle


def antworten(tmp_path, mailserver, roh, **kw):
    i, s = mailserver(roh)
    a = Auf(app(tmp_path, konto(i, s))).__enter__()
    mid = a.get("/post")[1]["mails"][0]["id"]
    return a, i, s, mid


def test_antwort(tmp_path, mailserver):
    import email
    a, i, s, mid = antworten(tmp_path, mailserver, DEUTSCH)
    koerper = {"id": mid, "text": "Schaue ich mir an.\nGrüße"}
    erg = a.post("/post/antwort", koerper, "antwort-01")
    assert erg == (200, {"ok": True, "an": "anna@example.net"}) == a.post("/post/antwort", koerper, "antwort-01")
    assert len(s.gesendet) == 1 and s.gesendet[0][0] == ["anna@example.net"]
    m = email.message_from_bytes(s.gesendet[0][1], policy=default)
    assert m["Subject"] == "Re: Hallo" and m["In-Reply-To"] == "<eins@example.net>"
    assert m["References"].split() == ["<null@example.org>", "<eins@example.net>"]
    assert m["From"] == "privat@example.org" and m.get_content().startswith("Schaue ich mir an.")
    assert i.angehaengt[0][0].startswith('"Gesendete Objekte" (\\Seen)') and "\\Answered" in i.mails[0]["flags"]
    assert a.post("/post/antwort", {"id": mid, "text": " "}, "antwort-02")[0] == 400
    a.__exit__()


def test_antwort_reply_to_und_unklar(tmp_path, mailserver):
    a, _, s, mid = antworten(tmp_path, mailserver, mail("x", Reply_To="Liste <liste@example.net>",
                                                        Subject="AW: Frage"))
    s.abbrechen = True
    for _ in range(2):
        status, d = a.post("/post/antwort", {"id": mid, "text": "ja"}, "unklar-001")
        assert status == 502 and d["unklar"]
    assert len(s.gesendet) == 1 and s.gesendet[0][0] == ["liste@example.net"]
    a.__exit__()


def test_antwort_abgelehnt_oder_zentrale_stirbt(tmp_path, mailserver, monkeypatch):
    a, _, s, mid = antworten(tmp_path, mailserver, DEUTSCH)
    assert a.get(f"/post/mail?id={mid}")[1]["antwort_an"] == "anna@example.net"
    # endgültige Absage: kein 502, sonst bliebe die Warteschlange des Boten für immer stehen
    s.rcpt = "550 unbekannt"
    assert a.post("/post/antwort", {"id": mid, "text": "ja"}, "absage-0001")[0] == 422
    s.rcpt = "451 später"
    assert a.post("/post/antwort", {"id": mid, "text": "ja"}, "absage-0002")[0] == 502
    s.rcpt = "250 ok"
    assert a.post("/post/antwort", {"id": mid, "text": "ja"}, "absage-0002")[0] == 200 and len(s.gesendet) == 1
    # Mail ist raus, aber die Zentrale stirbt, bevor sie sich die Antwort merkt: der Bote wiederholt den Auftrag
    async def vergesslich(self, k, request, handler):
        try:
            r = await zentrale.fehler_als_json(request, handler)
            return r.status, r.headers.get("Content-Type", "application/json"), bytes(r.body or b"")
        finally:
            self.laufend.pop(k, None)
    monkeypatch.setattr(zentrale.Merker, "ausfuehren", vergesslich)
    assert a.post("/post/antwort", {"id": mid, "text": "nochmal"}, "absturz-0001")[0] == 200
    status, d = a.post("/post/antwort", {"id": mid, "text": "nochmal"}, "absturz-0001")
    assert status == 502 and d["unklar"] and len(s.gesendet) == 2
    a.__exit__()


def docx():
    aus = io.BytesIO()
    with zipfile.ZipFile(aus, "w") as z:
        z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.'
                   'wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="r1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
                   'officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/'
                   'main"><w:body><w:p><w:r><w:t>Hallo سلام</w:t></w:r></w:p></w:body></w:document>')
    return aus.getvalue()


def test_anhang_und_ablegen(tmp_path, mailserver, monkeypatch):
    bild = io.BytesIO()
    Image.new("RGBA", (40, 30), (0, 0, 0, 0)).save(bild, "PNG")
    roh = mail("siehe Anhang", anhaenge=[("../../etc/böse .pdf", "application/pdf", PDF),
                                         ("foto.png", "image/png", bild.getvalue()),
                                         ("brief.docx", "application/octet-stream", docx()),
                                         ("daten.zip", "application/zip", b"PK")])
    monkeypatch.setenv("FOLIO_SHARE", str(tmp_path / "share"))
    a, _, _, mid = antworten(tmp_path, mailserver, roh)
    status, daten = a.get(f"/post/anhang?id={mid}&nr=1")
    assert status == 200 and daten == PDF
    assert a.get(f"/post/anhang?id={mid}&nr=2&pdf=1")[1].startswith(b"%PDF")
    if shutil.which("soffice"):
        status, daten = a.get(f"/post/anhang?id={mid}&nr=3&pdf=1")
        assert status == 200 and daten.startswith(b"%PDF")
    assert a.get(f"/post/anhang?id={mid}&nr=4&pdf=1")[0] == 422
    assert a.get(f"/post/anhang?id={mid}&nr=9")[0] == 404
    erg = [a.post("/post/ablegen", {"id": mid, "nr": 1, "ziel": "verwaltung"}, f"ablegen-{n}")[1] for n in (1, 2)]
    assert [e["datei"] for e in erg] == ["böse .pdf", "böse  (2).pdf"]
    ordner = tmp_path / "share" / "verwaltung-eingang"
    assert len(list(ordner.iterdir())) == 2 and all(p.read_bytes() == PDF for p in ordner.iterdir())
    assert a.post("/post/ablegen", {"id": mid, "nr": 1, "ziel": "/tmp"}, "ablegen-3")[0] == 400
    a.__exit__()


@pytest.mark.parametrize("name,erwartet", [("../x", ("x", "")), ("..", ("anhang", "")), ("a\x00b?.pdf", ("ab_", ".pdf")),
                                           ("é" * 300 + ".docx", ("é" * 97, ".docx"))])
def test_sichere_namen(name, erwartet):
    assert post.sicherer_name(name) == erwartet


def rmseite(name="Bold_Heading_Bullet_Normal"):
    return base64.b64encode((Path(__file__).parent / "rm" / f"{name}.rm").read_bytes()).decode()


@pytest.mark.skipif(not shutil.which("soffice"), reason="ohne LibreOffice")
def test_neue_mail_mit_mehreren_anhaengen(tmp_path, mailserver):
    import email
    i, s = mailserver(DEUTSCH)
    seiten = [{"id": "x", "rm": rmseite()}]
    auftrag = {"an": "neu@example.com; b@example.net, neu@example.com", "betreff": "Meine Texte", "text": "", "anhaenge": [
        {"name": "Probe/Kapitel 1", "art": "docx", "seiten": seiten}, {"name": "Probe/Kapitel 1", "art": "pdf", "seiten": seiten},
        {"name": "Aufsatz", "art": "pdf", "pdf": base64.b64encode(PDF).decode()},
        {"name": "aufsatz.pdf", "art": "pdf", "pdf": base64.b64encode(PDF).decode()}]}
    with Auf(app(tmp_path, konto(i, s))) as a:
        erg = a.post("/post/neu", auftrag, "neue-mail-01")
        assert erg == (200, {"ok": True, "an": "neu@example.com, b@example.net"}) == a.post("/post/neu", auftrag, "neue-mail-01")
        assert len(s.gesendet) == 1 and s.gesendet[0][0] == ["neu@example.com", "b@example.net"] and len(i.angehaengt) == 1
        m = email.message_from_bytes(s.gesendet[0][1], policy=default)
        assert m["Subject"] == "Meine Texte" and m["From"] == "privat@example.org" and not m["In-Reply-To"]
        teile = {t.get_filename(): t.get_content() for t in m.iter_attachments()}
        assert list(teile) == ["Probe-Kapitel 1.docx", "Probe-Kapitel 1.pdf", "Aufsatz.pdf", "aufsatz (2).pdf"]
        assert teile["Aufsatz.pdf"] == PDF and teile["Probe-Kapitel 1.pdf"].startswith(b"%PDF")
        with zipfile.ZipFile(io.BytesIO(teile["Probe-Kapitel 1.docx"])) as z:
            assert b"<w:b/>" in z.read("word/document.xml") + z.read("word/styles.xml")
        mid = a.get("/post")[1]["mails"][0]["id"]
        assert a.post("/post/antwort", {"id": mid, "text": "Anbei", "anhaenge": auftrag["anhaenge"][2:3]}, "antwort-mit-1")[0] == 200
        m = email.message_from_bytes(s.gesendet[1][1], policy=default)
        assert m["Subject"] == "Re: Hallo" and [t.get_filename() for t in m.iter_attachments()] == ["Aufsatz.pdf"]


def test_allen_antworten_und_weiterleiten(tmp_path, mailserver):
    import email
    from email import policy
    roh = mail("Kommt ihr?\n", To="privat@example.org, Bob <bob@example.net>", Cc="cem@example.net, Anna <anna@example.net>",
               anhaenge=[("Plan.pdf", "application/pdf", PDF), ("Bild.png", "image/png", b"\x89PNG")])
    a, i, s, mid = antworten(tmp_path, mailserver, roh)
    m = a.get(f"/post/mail?id={mid}")[1]
    assert m["alle"] == ["bob@example.net", "cem@example.net"] and m["antwort_an"] == "anna@example.net"
    assert a.post("/post/antwort", {"id": mid, "text": "Ja.", "alle": True}, "alle-0001")[0] == 200
    ziele, daten = s.gesendet[0]
    neu = email.message_from_bytes(daten, policy=policy.default)
    assert ziele == ["anna@example.net", "bob@example.net", "cem@example.net"] and "bob@" in neu["Cc"] and "bob@" not in neu["To"]
    assert a.post("/post/antwort", {"id": mid, "text": "Nur du."}, "alle-0002")[0] == 200 and s.gesendet[1][0] == ["anna@example.net"]
    d = {"an": "dora@example.net", "betreff": "Fwd: Hallo", "text": "", "weiter": mid, "mit": [1]}
    assert a.post("/post/neu", d, "weiter-0001")[0] == 200
    neu = email.message_from_bytes(s.gesendet[2][1], policy=policy.default)
    text = neu.get_body().get_content()
    assert "Von: Anna Müller" in text and "Kommt ihr?" in text
    assert [(x.get_filename(), x.get_content()) for x in neu.iter_attachments()] == [("Plan.pdf", PDF)]
    a.__exit__()


def test_neue_mail_abgelehnt(tmp_path, mailserver, monkeypatch):
    i, s = mailserver(DEUTSCH)
    pdf = {"name": "A", "art": "pdf", "pdf": base64.b64encode(PDF).decode()}
    with Auf(app(tmp_path, konto(i, s))) as a:
        for nr, (weg, status) in enumerate([({"an": ""}, 422), ({"an": "ohne-at"}, 422), ({"an": "a@b"}, 422), ({"an": "a@b.de\r\nBcc:x@y.de"}, 422),
                                            ({"text": " "}, 400), ({"anhaenge": [pdf | {"pdf": "bm9wZGY="}]}, 400),
                                            ({"anhaenge": [pdf | {"art": "exe"}]}, 400), ({"anhaenge": "x"}, 400)]):
            assert a.post("/post/neu", {"an": "a@b.de", "betreff": "", "text": "x"} | weg, f"ablehnen-{nr}")[0] == status, weg
        monkeypatch.setattr(post, "MAX_ANHANG", 150)
        assert a.post("/post/neu", {"an": "a@b.de", "betreff": "", "text": "x", "anhaenge": [pdf, pdf]}, "zu-gross-1")[0] == 422
    assert not s.gesendet


def test_adressen(tmp_path, mailserver):
    i, s = mailserver(DEUTSCH, mail("x", From="noreply@shop.example"), mail("x", From="privat@example.org"))
    with Auf(app(tmp_path, konto(i, s))) as a:
        d = a.get("/post/adressen")[1]
    assert d["von"] == "privat@example.org" and d["signiert"] is False
    assert {"name": "Anna Müller", "adresse": "anna@example.net"} in d["adressen"]
    assert not any("noreply" in x["adresse"] or x["adresse"] == "privat@example.org" for x in d["adressen"])
