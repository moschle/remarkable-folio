#!/bin/sh
# Bereitet alles auf deinem Rechner vor: Schlüssel und Zertifikat für die Verbindung zwischen reMarkable und
# Heimserver, dann das Paket fürs Gerät. Braucht Go und openssl. Aufruf: ./einrichten.sh ADRESSE_DES_HEIMSERVERS
set -e
[ -n "$1" ] || { echo "Aufruf: $0 ADRESSE_DES_HEIMSERVERS"; exit 1; }
cd "$(dirname "$0")"
D=${FOLIO_DATEN:-$HOME/.folio}
umask 077
mkdir -p "$D"
printf '%s\n' "$1" > "$D/adresse"
[ -e "$D/schluessel" ] || openssl rand -hex 24 > "$D/schluessel"
if [ ! -e "$D/tls.pem" ]; then
    openssl req -x509 -newkey rsa:2048 -nodes -days 3650 -subj /CN=zentrale.folio \
        -addext subjectAltName=DNS:zentrale.folio -keyout "$D/k.pem" -out "$D/zentrale.crt" 2>/dev/null
    cat "$D/k.pem" "$D/zentrale.crt" > "$D/tls.pem"; rm "$D/k.pem"
fi
cp "$D/tls.pem" zentrale/tls.pem
rm -rf paket; mkdir -p paket/seiten
(cd geraet/bote && CGO_ENABLED=0 GOOS=linux GOARCH=arm GOARM=7 go build -trimpath -ldflags "-s -w" -o ../../paket/bote .)
# Tailscale für unterwegs, ohne die Teile, die hier niemand braucht
T=$(echo aws kube ssh drive taildrop capture webclient serve relayserver tpm wakeonlan dbus acme appconnectors clientupdate doctor posture tailnetlock completion bird tap | sed 's/\([a-z]*\)/ts_omit_\1/g;s/ /,/g')
(cd geraet/tunnel && CGO_ENABLED=0 GOOS=linux GOARCH=arm GOARM=7 go build -tags "$T" -trimpath -ldflags "-s -w" -o ../../paket/tunnel .)
cp geraet/seiten/* paket/seiten/; cp geraet/system/* geraet/qmd/folio.qmd "$D/zentrale.crt" paket/
printf '{"zentrale":"https://%s:8788","schluessel":"%s","zertifikat":"/home/root/folio/zentrale.crt"}\n' \
    "$1" "$(cat "$D/schluessel")" > paket/bote.json
echo "Fertig. Der Schlüssel für die App-Optionen in Home Assistant steht in $D/schluessel."
