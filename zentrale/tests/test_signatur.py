import asyncio
import contextlib
import email
import subprocess
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.policy import default
from unittest.mock import Mock

import pytest
from aiohttp.test_utils import TestClient, TestServer
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import BestAvailableEncryption, Encoding, pkcs12

import app as zentrale
import post
import signatur
from conftest import SCHLUESSEL

ICH = "robin@example.org"


def p12(passwort=b"geheim", tage=30, adresse=ICH):
    s = rsa.generate_private_key(65537, 2048)
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "Robin")])
    jetzt = datetime.now(UTC)
    z = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(s.public_key()).serial_number(7)
         .not_valid_before(jetzt - timedelta(days=60)).not_valid_after(jetzt + timedelta(days=tage))
         .add_extension(x509.SubjectAlternativeName([x509.RFC822Name(adresse)]), False).sign(s, hashes.SHA256()))
    return pkcs12.serialize_key_and_certificates(b"x", s, z, None, BestAvailableEncryption(passwort)), z


def neu(text):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"], m["Message-ID"] = ICH, "a@example.net", "Re: Grüße aus Kōbe " + "lang " * 20, "<1@example.org>"
    m.set_content(text)
    return m


@pytest.mark.parametrize("text", ["Hallo,\n\nFrom hier. Leerzeichen am Ende  \n.\nGrüße\n" + "x" * 1200, "سلام، برنامهٔ شب یلدا", "ä"])
def test_unterschrift(tmp_path, text):
    roh, z = p12()
    s = signatur.Signatur({"smime_passwort": "geheim"}, tmp_path)
    assert s.unterschreibe(neu(text), ICH) is None
    s.lege(roh)
    assert s.datei.stat().st_mode & 0o777 == 0o600
    assert s.unterschreibe(neu(text), "andere@example.org") is None
    fertig = s.unterschreibe(neu(text), ICH.upper())
    fertig.decode("ascii")
    assert max(map(len, fertig.split(b"\r\n"))) <= 998 and b"\n" not in fertig.replace(b"\r\n", b"")
    m = email.message_from_bytes(fertig, policy=default)
    assert m["Subject"] == neu("")["Subject"] and m["Message-ID"] == "<1@example.org>" and m.get_content_type() == "multipart/signed"
    assert m.get_payload(0).get_content().replace("\r\n", "\n").rstrip("\n") == text.rstrip("\n")
    (tmp_path / "m.eml").write_bytes(fertig)
    (tmp_path / "z.pem").write_bytes(z.public_bytes(Encoding.PEM))
    pruefen = ["openssl", "cms", "-verify", "-in", tmp_path / "m.eml", "-CAfile", tmp_path / "z.pem", "-purpose", "any", "-out", "/dev/null"]
    r = subprocess.run(pruefen, capture_output=True)
    assert r.returncode == 0, r.stderr
    (tmp_path / "m.eml").write_bytes(fertig.replace(m.get_payload(0).get_payload()[:4].encode(), b"QQQQ", 1))
    assert subprocess.run(pruefen, capture_output=True).returncode != 0


def test_unterschrift_mit_anhaengen(tmp_path):
    roh, z = p12()
    s = signatur.Signatur({"smime_passwort": "geheim"}, tmp_path)
    s.lege(roh)
    m = neu("Anbei zwei Texte.\nGrüße")
    m.add_attachment(b"%PDF-1.4 x" * 300, maintype="application", subtype="pdf", filename="Übersicht برنامه.pdf")
    m.add_attachment(b"PK" * 300, maintype="application", subtype="msword", filename="b.docx")
    fertig = s.unterschreibe(m, ICH)
    innen = email.message_from_bytes(fertig, policy=default).get_payload(0)
    assert [a.get_filename() for a in innen.iter_attachments()] == ["Übersicht برنامه.pdf", "b.docx"]
    assert innen.get_body().get_content().replace("\r\n", "\n") == "Anbei zwei Texte.\nGrüße\n"
    (tmp_path / "m.eml").write_bytes(fertig)
    (tmp_path / "z.pem").write_bytes(z.public_bytes(Encoding.PEM))
    r = subprocess.run(["openssl", "cms", "-verify", "-in", tmp_path / "m.eml", "-CAfile", tmp_path / "z.pem", "-purpose", "any",
                        "-out", "/dev/null"], capture_output=True)
    assert r.returncode == 0, r.stderr


def test_unbrauchbar(tmp_path):
    s = signatur.Signatur({"smime_passwort": "falsch"}, tmp_path)
    s.lege(p12()[0])
    with pytest.raises(signatur.Unbrauchbar, match="Passwort"):
        s.fuer(ICH)
    s = signatur.Signatur({"smime_passwort": "geheim"}, tmp_path)
    s.lege(p12(tage=-1)[0])
    with pytest.raises(signatur.Unbrauchbar, match="abgelaufen"):
        s.fuer(ICH)
    assert signatur.Signatur({}, tmp_path).fuer(ICH) is None


def test_versand(tmp_path, monkeypatch):
    """Unterschrieben gehen genau diese Bytes hinaus und in den Gesendet-Ordner; mit falschem Passwort gar nichts."""
    raus = []

    class Smtp:
        def __init__(self, *a, **k): pass
        def login(self, *a): pass
        def quit(self): pass
        def sendmail(self, von, an, roh): raus.append((von, an, roh))
        def send_message(self, *a, **k): raus.append("ohne")
    monkeypatch.setattr(post.smtplib, "SMTP_SSL", Smtp)
    k = {"id": "k", "name": "P", "adresse": ICH, "benutzer": "x", "passwort": "x", "smtp": "s", "smtp_port": 465, "imap": "i"}
    p = post.Post({}, tmp_path)
    an = EmailMessage()
    an["From"], an["Subject"], an["Message-ID"] = "a@example.net", "Frage", "<f@example.net>"
    monkeypatch.setattr(p, "holen", lambda mid: (k, an, None, None))
    kopien = []
    monkeypatch.setattr(post, "imap", lambda *a, **k: contextlib.nullcontext(Mock()))
    monkeypatch.setattr(p, "finden", lambda mid: (k, "eingang", 1, 1))
    monkeypatch.setattr(p, "kopie", lambda k, m, neu: kopien.append(neu))
    p.signatur = signatur.Signatur({"smime_passwort": "geheim"}, tmp_path)
    p.antwort("x", "Ja")
    assert raus == ["ohne"] and not p.signiert(k)
    p.signatur.lege(p12()[0])
    assert p.signiert(k)
    p.antwort("x", "Ja")
    assert raus[1][:2] == (ICH, ["a@example.net"]) and raus[1][2] is kopien[1] and b"smime.p7s" in raus[1][2]
    p.signatur = signatur.Signatur({"smime_passwort": "falsch"}, tmp_path)
    with pytest.raises(post.Fehler):
        p.antwort("x", "Ja")
    assert len(raus) == 2 and not p.signiert(k)


def test_hochladen(tmp_path):
    async def ablauf(c):
        assert (await c.put("/post/zertifikat", data=b"nix")).status == 400
        assert (await c.put("/post/zertifikat", data=p12()[0])).status == 200
        return await (await c.get("/post/zertifikat")).json()

    async def lauf():
        app = zentrale.baue_app({"schluessel": SCHLUESSEL, "smime_passwort": "geheim"}, tmp_path, ["post"])
        async with TestClient(TestServer(app), headers={"Authorization": f"Bearer {SCHLUESSEL}"}) as c:
            return await ablauf(c)
    d = asyncio.run(lauf())
    assert d["datei"] and d["adressen"] == [ICH] and len(d["bis"]) == 10
