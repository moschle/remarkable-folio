#!/bin/sh
# Spielt das Paket auf das reMarkable und setzt die Einträge in die Seitenleiste. Aufruf: ./aufspielen.sh [ADRESSE] [autostart]
# Ohne "autostart" ist nach dem nächsten Neustart wieder alles original. Zurück: ssh root@... /home/root/folio/ausbauen.sh
set -e
cd "$(dirname "$0")/paket"
H=${1:-10.11.99.1}
[ "$H" = autostart ] && { H=10.11.99.1; set -- "$H" autostart; }
ssh "root@$H" 'grep -q "IMG_VERSION=\"3.29.0.153\"" /etc/os-release' || { echo "Andere Softwareversion als 3.29.0.153. Nichts geändert."; exit 1; }
ssh "root@$H" 'test -x /home/root/xovi/start && test -d /home/root/xovi/exthome/qt-resource-rebuilder' ||
    { echo "Auf dem Gerät fehlen xovi oder qt-resource-rebuilder. Nichts geändert."; exit 1; }
COPYFILE_DISABLE=1 tar cf - . | ssh "root@$H" "mkdir -p /home/root/folio && cd /home/root/folio && rm -rf seiten && tar xf - && chown -R root:root . && sh ./einbauen.sh $2"
echo "Die Oberfläche startet neu. Die Prüfung danach dauert zwei Minuten."
ssh "root@$H" /home/root/folio/start.sh
