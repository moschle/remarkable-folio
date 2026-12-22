-- Startet den Abgleich mit dem reMarkable. Eigene App, damit macOS ihr den Zugriff auf Dokumente und Heimnetz erlauben kann.
do shell script "sh ORDNER/abgleich.sh >> ~/Library/Logs/folio.log 2>&1; true"
