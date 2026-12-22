#!/bin/sh
# Setzt die Seiten in xochitl ein. Nur auf der geprueften Softwareversion, sonst bleibt alles original.
# Bleibt xochitl danach nicht stabil, geht es zurueck auf das Original und der Autostart schaltet sich ab.
F=/home/root/folio
V=3.29.0.153
sag() { echo "$(date '+%F %T') $*" | tee -a $F/start.log; }
abstuerze() { systemctl show xochitl -p NRestarts --value; }   # nur Neustarts nach Abstürzen, nicht die gewollten vom Abgleich

[ -e $F/aus ] && { sag "ausgeschaltet"; exit 0; }
grep -q "^IMG_VERSION=\"$V\"" /etc/os-release || { sag "andere Softwareversion, bleibe beim Original"; exit 0; }
n=$(cat $F/versuche 2>/dev/null || echo 0)
if [ "$n" -ge 2 ]; then
    touch $F/aus; sag "zweimal nicht stabil, ausgeschaltet"; exit 0
fi
echo $((n + 1)) > $F/versuche; sync
# Ausschalten während der Prüfung zählt nicht als Fehlversuch, außer es gab schon einen Absturz
trap '[ "$(abstuerze)" -le "${a:-0}" ] && echo $n > $F/versuche; exit 0' TERM
[ "$1" = boot ] && sleep 15
systemctl reset-failed xochitl
/home/root/xovi/start
a=$(abstuerze)
i=0; while [ $i -lt 24 ]; do sleep 5; i=$((i + 1)); done   # kurze Schritte, damit das Ausschalten nicht wartet
if [ "$(abstuerze)" -le "$a" ] && systemctl is-active -q xochitl && systemctl show xochitl -p Environment | grep -q xovi; then
    echo 0 > $F/versuche; sag "laeuft"
else
    /home/root/xovi/stock; touch $F/aus; sag "nicht stabil, zurueck auf Original"
fi
