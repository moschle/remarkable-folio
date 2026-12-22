#!/usr/bin/env python3
"""Legt eine .p12 für die S/MIME-Signatur in die Zentrale. Aufruf: signatur.py zertifikat.p12
Das Passwort dazu gehört in die Optionen der App in Home Assistant. Ohne Datei: zeigt den Stand."""
import sys
from zentrale import ruf

if len(sys.argv) > 1: ruf('PUT', '/post/zertifikat', open(sys.argv[1], 'rb').read())
s = ruf('GET', '/post/zertifikat')
print('Signiert wird für', ', '.join(s['adressen']), 'bis', s['bis']) if s['adressen'] else print('Die Datei liegt bereit.' if s['datei'] else 'Keine Datei.', 'Passwort ist eingetragen.' if s['passwort'] else 'Das Passwort fehlt noch in den Optionen.')
