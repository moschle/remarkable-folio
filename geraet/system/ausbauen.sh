#!/bin/sh
# Stellt die Originalsoftware wieder her. Texte bleiben unberuehrt.
/home/root/xovi/stock
rm -f /home/root/xovi/exthome/qt-resource-rebuilder/folio.qmd
rm -f /home/root/xovi/services/xochitl.service/folio-zeit.conf
systemctl disable --now folio-start folio-bote 2>/dev/null
rm -f /etc/systemd/system/folio-start.service /etc/systemd/system/folio-bote.service
systemctl daemon-reload
echo ausgebaut
