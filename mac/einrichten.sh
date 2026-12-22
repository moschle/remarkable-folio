#!/bin/sh
# Richtet den Abgleich der Schreibprojekte am Mac ein: kleine App (macOS fragt für sie nach Dokumenten und Heimnetz)
# und ein Start alle drei Minuten. Braucht Python ab 3.10 und den ssh-Schlüssel ~/.ssh/remarkable.
set -e
cd "$(dirname "$0")"
HIER=$(pwd); APP=$HOME/Applications/Folio.app; P=$HOME/Library/LaunchAgents/folio.abgleich.plist
case $HIER in *[\'\"\&\|\ ]*) echo "Bitte einen Ordner ohne Leer- und Sonderzeichen nehmen: $HIER"; exit 1;; esac
PY=   # rmscene braucht Python ab 3.10, das von Apple mitgelieferte ist älter
for p in python3.14 python3.13 python3.12 python3.11 python3.10 /opt/homebrew/bin/python3 /usr/local/bin/python3 python3; do
    p=$(command -v "$p") && "$p" -c 'import sys; sys.exit(sys.version_info < (3, 10))' && { PY=$p; break; }
done
[ -n "$PY" ] || { echo "Python ab 3.10 fehlt. Mit Homebrew: brew install python"; exit 1; }
[ -x ../.venv/bin/python ] || "$PY" -m venv ../.venv
../.venv/bin/pip install -q rmscene==0.8.0
mkdir -p "$HOME/Applications" "$HOME/Library/LaunchAgents"
rm -rf "$APP"; sed "s|ORDNER|$HIER|" folio.applescript | osacompile -o "$APP"
plutil -replace LSUIElement -bool true "$APP/Contents/Info.plist"
plutil -replace CFBundleIdentifier -string folio.abgleich "$APP/Contents/Info.plist"
codesign --force -s - "$APP"
cat > "$P" <<X
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>folio.abgleich</string>
<key>ProgramArguments</key><array><string>/usr/bin/open</string><string>-gjn</string><string>$APP</string></array>
<key>RunAtLoad</key><true/><key>StartInterval</key><integer>180</integer>
</dict></plist>
X
launchctl bootout "gui/$(id -u)/folio.abgleich" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$P"
echo "Eingerichtet. Protokoll: ~/Library/Logs/folio.log"
