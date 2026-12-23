#!/bin/sh
# Einbau und Aktualisierung. Autostart erst mit: einbauen.sh autostart
set -e
F=/home/root/folio
chmod 755 $F/bote $F/tunnel $F/start.sh $F/einbauen.sh; chmod 600 $F/bote.json
mkdir -p /home/root/xovi/services/xochitl.service
cp $F/folio.qmd $F/folio-links.qmd $F/folio-notizseiten.qmd /home/root/xovi/exthome/qt-resource-rebuilder/
cp $F/folio-zeit.conf /home/root/xovi/services/xochitl.service/folio-zeit.conf
cp $F/folio-bote.service $F/folio-start.service $F/folio-tunnel.socket $F/folio-tunnel.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable folio-bote 2>/dev/null; systemctl restart folio-bote
systemctl stop folio-tunnel.service 2>/dev/null; systemctl enable --now folio-tunnel.socket 2>/dev/null
[ "$1" = autostart ] && systemctl enable folio-start 2>/dev/null
echo eingebaut
