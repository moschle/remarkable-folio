"""S/MIME-Signatur ausgehender Mails (multipart/signed) mit einer .p12 in /data."""
import os
from base64 import encodebytes
from datetime import UTC, datetime
from email import policy
from uuid import uuid4

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.serialization import Encoding, pkcs7, pkcs12


class Unbrauchbar(Exception):
    """Mit fertigem Satz für den Bildschirm."""


class Signatur:
    def __init__(self, optionen, daten):
        self.datei = daten / "smime.p12"
        self.passwort = str(optionen.get("smime_passwort") or "")
        self.stand = None  # (mtime, Schlüssel, Zertifikat, Kette)

    def lege(self, roh):
        neu = self.datei.with_suffix(".neu")
        with open(os.open(neu, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "wb") as f:
            f.write(roh)
        os.replace(neu, self.datei)

    def lade(self):
        """-> (Schlüssel, Zertifikat, Kette) oder None, solange Datei oder Passwort fehlt."""
        if not self.passwort or not self.datei.exists():
            return None
        zeit = self.datei.stat().st_mtime_ns
        if not self.stand or self.stand[0] != zeit:
            try:
                s, z, k = pkcs12.load_key_and_certificates(self.datei.read_bytes(), self.passwort.encode())
            except ValueError:
                raise Unbrauchbar("Das Passwort der Signatur passt nicht. Nicht gesendet.") from None
            if not s or not z:
                raise Unbrauchbar("In der Signaturdatei fehlt Schlüssel oder Zertifikat. Nicht gesendet.")
            self.stand = (zeit, s, z, k)
        return self.stand[1:]

    def fuer(self, adresse):
        """Dasselbe nur, wenn das Zertifikat auf diese Adresse lautet und gilt."""
        teile = self.lade()
        if not teile or adresse.casefold() not in adressen(teile[1]):
            return None
        jetzt = datetime.now(UTC)
        if not teile[1].not_valid_before_utc <= jetzt <= teile[1].not_valid_after_utc:
            raise Unbrauchbar("Das Signaturzertifikat ist abgelaufen. Nicht gesendet.")
        return teile

    def unterschreibe(self, mail, adresse):
        """EmailMessage (Text, dazu beliebige Anhänge) -> fertige Bytes, oder None ohne Zertifikat für diese Adresse."""
        teile = self.fuer(adresse)
        if not teile:
            return None
        schluessel, zertifikat, kette = teile
        haupt = mail.get_payload(0) if mail.is_multipart() else mail  # Anhänge sind schon base64
        text = haupt.get_content()
        fremd = sum(ord(z) > 127 for z in text) * 3 > len(text)
        haupt.set_content(text, cte="base64" if fremd else "quoted-printable")  # unterwegs darf sich kein Byte ändern
        kopf, _, koerper = mail.as_bytes(policy=policy.SMTP).partition(b"\r\n\r\n")
        aussen, innen, ziel = [], [], None
        for z in kopf.split(b"\r\n"):
            if z[:1] not in b" \t":
                ziel = innen if z.lower().startswith(b"content-") else aussen
            ziel.append(z)
        teil = b"\r\n".join(innen) + b"\r\n\r\n" + koerper
        bau = pkcs7.PKCS7SignatureBuilder().set_data(teil).add_signer(zertifikat, schluessel, hashes.SHA256())
        for k in kette:
            bau = bau.add_certificate(k)
        sig = bau.sign(Encoding.DER, [pkcs7.PKCS7Options.DetachedSignature, pkcs7.PKCS7Options.Binary])
        grenze = b"----=_" + uuid4().hex.encode()
        return b"\r\n".join([
            *(z for z in aussen if not z.lower().startswith(b"mime-version")),
            b"MIME-Version: 1.0",
            b'Content-Type: multipart/signed; protocol="application/pkcs7-signature"; micalg=sha-256;',
            b' boundary="' + grenze + b'"', b"",
            b"--" + grenze, teil,
            b"--" + grenze,
            b'Content-Type: application/pkcs7-signature; name="smime.p7s"',
            b"Content-Transfer-Encoding: base64",
            b'Content-Disposition: attachment; filename="smime.p7s"', b"",
            encodebytes(sig).replace(b"\n", b"\r\n") + b"--" + grenze + b"--", b""])


def adressen(zertifikat):
    try:
        namen = zertifikat.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        erg = {n.casefold() for n in namen.get_values_for_type(x509.RFC822Name)}
    except x509.ExtensionNotFound:
        erg = set()
    return erg | {str(a.value).casefold() for a in zertifikat.subject.get_attributes_for_oid(x509.NameOID.EMAIL_ADDRESS)}
