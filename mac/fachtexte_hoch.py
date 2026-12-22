#!/usr/bin/env python3
"""Originale einer Leseliste auf den Heimserver legen: unverändert, mit Fußnoten und Seitenzahlen.
Liest ~/.folio/leseliste.tsv (Tabulator, Kopfzeile: datei titel batch status) und die dort genannten PDF/EPUB; löscht nirgends etwas."""
import csv, hashlib, json, os, re, unicodedata
from urllib.parse import quote
from zentrale import ruf

H = os.path.expanduser
QUEUE = os.environ.get('FOLIO_LESELISTE', H('~/.folio/leseliste.tsv'))


def titel(t):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFC', t)).strip()


def dateiname(t, pfad):
    stamm = re.sub(r'[/\\:\x00-\x1f]', ' ', titel(t)).strip('. ')
    while len(stamm.encode()) > 150: stamm = stamm[:-1]
    # Kennung aus dem Pfad: gleiche Titel bleiben unterscheidbar
    return f'{re.sub(" +", " ", stamm).strip()} [{hashlib.sha256(pfad.encode()).hexdigest()[:6]}]{os.path.splitext(pfad)[1].lower()}'


texte, pfade = [], set()
for r in csv.DictReader(open(QUEUE, encoding='utf-8'), delimiter='\t'):
    p = r['datei'] or ''
    if not p.lower().endswith(('.pdf', '.epub')) or p in pfade or not os.path.isfile(p) or '/Verwaltung/' in p: continue
    pfade.add(p)
    texte.append(dict(datei=dateiname(r['titel'], p), titel=titel(r['titel']), gruppe=re.sub(r'^\d+\w? (Neu$)?', '', r['batch'] or ''),
                      stand={'läuft': 'läuft', 'gelesen': 'gelesen'}.get(r['status'], 'offen'), _pfad=p))
da = {t['datei']: t['groesse'] for t in ruf('GET', '/fachtexte')['texte']}
neu = 0
for t in texte:
    if da.get(t['datei']) == os.path.getsize(t['_pfad']): continue
    if os.path.getsize(t['_pfad']) > 60_000_000: print('zu groß:', t['titel']); continue
    try: roh = open(t['_pfad'], 'rb').read()
    except OSError as e: print('nicht lesbar:', t['titel'], e.strerror); continue
    ruf('PUT', '/fachtexte/datei?name=' + quote(t['datei'], safe=''), roh); neu += 1
ruf('PUT', '/fachtexte/liste', json.dumps([{k: v for k, v in t.items() if k[0] != '_'} for t in texte]).encode())
print(f'{len(texte)} Texte, {neu} neu auf dem Server')
