"""Verbindung vom Mac zur Zentrale auf dem Heimserver."""
import http.client, json, os, ssl

H = os.path.expanduser
KEY = open(H('~/.folio/schluessel')).read().strip()
TLS = ssl.create_default_context(cafile=H('~/.folio/zentrale.crt'))


class Zentrale(http.client.HTTPSConnection):
    """Adresse im Heimnetz, Zertifikat auf den festen Namen."""
    def connect(self):
        http.client.HTTPConnection.connect(self)
        self.sock = TLS.wrap_socket(self.sock, server_hostname='zentrale.folio')


def ruf(art, pfad, daten=None):
    c = Zentrale(open(H('~/.folio/adresse')).read().strip(), 8788, timeout=120)
    c.request(art, pfad, daten, {'Authorization': f'Bearer {KEY}', 'Content-Type': 'application/octet-stream'})
    a = c.getresponse(); d = a.read(); c.close()
    if a.status != 200: raise SystemExit(f'{art} {pfad[:60]}: {a.status} {d[:200].decode(errors="replace")}')
    return json.loads(d)
