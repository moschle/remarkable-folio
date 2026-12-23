import asyncio
import re
import socketserver
import ssl
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).parent.parent))

SCHLUESSEL = "test-schluessel-0123456789abcdef"


@pytest.fixture(scope="session")
def zertifikat(tmp_path_factory):
    d = tmp_path_factory.mktemp("tls")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj",
                    "/CN=localhost", "-addext", "subjectAltName=DNS:localhost", "-keyout", d / "k.pem",
                    "-out", d / "c.pem"], check=True, capture_output=True)
    return d / "c.pem", d / "k.pem"


class Server(socketserver.ThreadingTCPServer):
    daemon_threads = True

    def __init__(self, handler, zert, sofort_tls=True):
        self.sofort_tls = sofort_tls
        super().__init__(("127.0.0.1", 0), handler)
        self.kontext = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.kontext.load_cert_chain(*zert)
        self.port = self.server_address[1]
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def get_request(self):
        s, a = super().get_request()
        if self.sofort_tls:
            s = self.kontext.wrap_socket(s, server_side=True, do_handshake_on_connect=False)
        return s, a

    def handle_error(self, request, client_address):
        pass


class Zeilen(socketserver.StreamRequestHandler):
    def sag(self, *teile):
        self.wfile.write(b"".join(t.encode() if isinstance(t, str) else t for t in teile) + b"\r\n")


class Imap(Zeilen):
    def handle(self):
        srv = self.server
        self.sag("* OK bereit")
        while zeile := self.rfile.readline():
            tag, befehl, *rest = zeile.decode().rstrip("\r\n").split(" ", 2)
            rest = rest[0] if rest else ""
            befehl, uid = befehl.upper(), False
            if befehl == "UID":
                befehl, rest = rest.split(" ", 1)
                uid = True
            srv.befehle.append(f"{befehl} {rest}" if befehl != "LOGIN" else "LOGIN")
            if befehl == "CAPABILITY":
                self.sag(f"* CAPABILITY IMAP4rev1{srv.kann}")
            elif befehl == "LOGIN" and "falsch" in rest:
                self.sag(tag, " NO nein")
                continue
            elif befehl in ("SELECT", "EXAMINE"):
                offen = "Papierkorb" if "Papierkorb" in rest else "INBOX"
                self.mails = srv.papierkorb if offen == "Papierkorb" else srv.mails
                self.sag(f"* {len(self.mails)} EXISTS")
                self.sag("* OK [UIDVALIDITY 7] ok")
            elif befehl == "LIST":
                self.sag('* LIST (\\HasNoChildren) "/" "INBOX"')
                self.sag('* LIST (\\HasNoChildren \\Sent) "/" "Gesendete Objekte"')
                self.sag('* LIST (\\HasNoChildren \\Trash) "/" "Papierkorb"')
            elif befehl == "FETCH":
                menge, was = rest.split(" ", 1)
                von, _, bis = menge.partition(":")
                for nr, m in enumerate(self.mails, 1):
                    treffer = str(m["uid"]) in menge.split(",") if uid else bis == "*" or int(von) <= nr <= int(bis or von)
                    if not treffer:
                        continue
                    kopf = f"* {nr} FETCH (UID {m['uid']}"
                    if "RFC822.SIZE" in was:
                        self.sag(kopf, f" RFC822.SIZE {len(m['roh'])})")
                        continue
                    kopf += f' FLAGS ({" ".join(m["flags"])}) INTERNALDATE "{m["datum"]}"'
                    if "BODY" not in was:
                        self.sag(kopf, ")")
                        continue
                    if "HEADER.FIELDS" in was:
                        anhang = b"attachment" in m["roh"]
                        kopf += ' BODYSTRUCTURE ' + ('(("text" "plain")("application" "pdf" ("name" {5}\r\na.pdf)'
                                                    ' NIL) "mixed")' if anhang else '("text" "plain")')
                        daten = m["roh"].split(b"\r\n\r\n")[0] + b"\r\n\r\n"
                        name = re.search(r"HEADER\.FIELDS \([^)]*\)", was)[0].join(("BODY[", "]"))
                    else:
                        daten, name = m["roh"], "BODY[]"
                    self.sag(kopf, f" {name} {{{len(daten)}}}")
                    self.wfile.write(daten + b")\r\n")
            elif befehl == "SEARCH":
                laenge = int(re.search(r"\{(\d+)\}$", rest)[1])
                self.sag("+ weiter")
                wort = self.rfile.read(laenge).decode().casefold()
                self.rfile.readline()
                self.sag("* SEARCH " + " ".join(str(m["uid"]) for m in self.mails
                                                if wort in m["roh"].decode("utf-8", "replace").casefold()))
            elif befehl == "STORE":
                nr, _, flags = rest.split(" ", 2)
                for m in self.mails:
                    if m["uid"] == int(nr):
                        m["flags"] |= set(re.findall(r"\\\w+", flags))
            elif befehl in ("MOVE", "COPY"):
                nr, ziel = rest.split(" ", 1)
                for m in [m for m in self.mails if m["uid"] == int(nr)]:
                    nach = srv.papierkorb if "Papierkorb" in ziel else srv.mails
                    nach.append(m | {"uid": 100 + len(srv.befehle), "flags": set(m["flags"])})
                    if befehl == "MOVE":
                        self.mails.remove(m)
            elif befehl == "APPEND":
                laenge = int(re.search(r"\{(\d+)\}$", rest)[1])
                self.sag("+ weiter")
                srv.angehaengt.append((rest, self.rfile.read(laenge)))
                self.rfile.readline()
            elif befehl == "LOGOUT":
                self.sag("* BYE")
                self.sag(tag, " OK")
                return
            self.sag(tag, " OK fertig")


class Smtp(Zeilen):
    def handle(self):
        srv = self.server
        self.sag("220 localhost")
        ziele = []
        while zeile := self.rfile.readline():
            b = zeile.decode().strip()
            if b.upper() == "STARTTLS":
                self.sag("220 los")
                self.connection = srv.kontext.wrap_socket(self.connection, server_side=True)
                self.rfile, self.wfile = self.connection.makefile("rb"), self.connection.makefile("wb", 0)
            elif b[:4].upper() == "EHLO":
                self.sag("250-localhost")
                self.sag("250-STARTTLS")
                self.sag("250 AUTH PLAIN")
            elif b[:4].upper() == "AUTH":
                self.sag("235 ok")
            elif b[:4].upper() == "RCPT":
                ziele.append(b.split(":", 1)[1].strip("<> "))
                self.sag(getattr(srv, "rcpt", "250 ok"))
            elif b.upper() == "DATA":
                self.sag("354 los")
                daten = b""
                while (z := self.rfile.readline()) != b".\r\n":
                    daten += z
                srv.gesendet.append((ziele, daten))
                if srv.abbrechen:
                    return
                self.sag("250 ok")
            elif b[:4].upper() == "QUIT":
                self.sag("221 tschüss")
                return
            else:
                self.sag("250 ok")


@pytest.fixture
def mailserver(zertifikat, monkeypatch):
    monkeypatch.setenv("SSL_CERT_FILE", str(zertifikat[0]))
    server = []

    def neu(*mails):
        i, s = Server(Imap, zertifikat), Server(Smtp, zertifikat, sofort_tls=False)
        i.mails = [{"uid": n + 1, "roh": roh, "flags": set(), "datum": f"{n + 1:02d}-Dec-2026 10:00:00 +0100"}
                   for n, roh in enumerate(mails)]
        i.papierkorb, i.kann = [], " MOVE UIDPLUS"
        i.befehle, i.angehaengt, s.gesendet, s.abbrechen = [], [], [], False
        server.extend([i, s])
        return i, s

    yield neu
    for x in server:
        x.shutdown()
        x.server_close()


def konto(i, s, name="Privat", **mehr):
    return {"name": name, "adresse": f"{name.lower()}@example.org", "benutzer": name.lower(), "passwort": "geheim",
            "imap": f"localhost:{i.port}", "smtp": "localhost", "smtp_port": s.port, **mehr}


class Auf:
    """App im eigenen Ereignisschleifen-Lauf, ohne pytest-asyncio."""

    def __init__(self, app):
        self.app = app

    def __enter__(self):
        self.schleife = asyncio.new_event_loop()
        self.client = self.lauf(self._start())
        return self

    async def _start(self):
        c = TestClient(TestServer(self.app))
        await c.start_server()
        return c

    def lauf(self, koro):
        return self.schleife.run_until_complete(koro)

    def __exit__(self, *_):
        self.lauf(self.client.close())
        self.schleife.close()

    async def anfrage(self, methode, pfad, kennung=None, schluessel=SCHLUESSEL, **kw):
        kopf = {"Authorization": f"Bearer {schluessel}"}
        if kennung:
            kopf["X-Kennung"] = kennung
        async with self.client.request(methode, pfad, headers=kopf, **kw) as r:
            roh = await r.read()
            return r.status, (await r.json() if r.content_type == "application/json" else roh), r.headers

    def get(self, pfad, **kw):
        return self.lauf(self.anfrage("GET", pfad, **kw))[:2]

    def post(self, pfad, json, kennung="kennung-00000001", **kw):
        return self.lauf(self.anfrage("POST", pfad, kennung, json=json, **kw))[:2]
