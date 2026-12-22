#!/bin/sh
# Läuft alle drei Minuten über Folio.app: Schreibprojekte immer, die Leseliste stündlich.
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
cd "$(dirname "$0")" || exit
python=/usr/bin/python3
$python schreiben.py
[ -n "$(find .stuendlich -mmin -60 2>/dev/null)" ] && exit
touch .stuendlich
[ -e ~/.folio/leseliste.tsv ] && $python fachtexte_hoch.py > fachtexte.log 2>&1
exit 0
