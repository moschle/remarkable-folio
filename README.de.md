# folio: Mail, Kalender, Anki und Claude auf dem reMarkable 2

*English: [README.md](README.md)*

folio ergänzt die Seitenleiste des reMarkable 2 um Mail, Kalender, Anki-Karten, ein Wörterbuch und Claude. Es ist für das
Type Folio gemacht und geht auch mit dem Finger. Es gibt keinen eigenen Starter, und geschrieben wird weiter im Editor von reMarkable.

**Vorweg:** Nötig sind SSH-Zugang, [xovi](https://github.com/asivery/xovi) und ein Home-Assistant-Server. Getestet ist es auf
einem reMarkable 2 mit Software **3.29.0.153**, und außer mir hat es noch niemand eingebaut.

<table>
<tr><td width="50%"><img src="bilder/kalender_quer.png" alt="Kalender, Woche"><br><sub>Kalender, Woche</sub></td><td width="50%"><img src="bilder/monat_quer.png" alt="Kalender, Monat"><br><sub>Kalender, Monat</sub></td></tr>
<tr><td width="50%"><img src="bilder/anki_quer.png" alt="Anki-Stapel"><br><sub>Anki-Stapel</sub></td><td width="50%"><img src="bilder/anki_karte_quer.png" alt="Anki-Karte mit Bild, Formel und Tabelle"><br><sub>Anki-Karte mit Bild, Formel und Tabelle</sub></td></tr>
<tr><td width="50%"><img src="bilder/claude_quer.png" alt="Claude schlägt eine Änderung im Notizbuch vor"><br><sub>Claude schlägt eine Änderung im Notizbuch vor</sub></td><td width="50%"><img src="bilder/tippen_quer.png" alt="Tippen üben"><br><sub>Tippen üben</sub></td></tr>
</table>

*Vorschau am Rechner mit erfundenen Daten.*

## Was es kann

**Mail**
- mehrere IMAP-Konten in einer Liste, mit Suche
- lesen, antworten, allen antworten, weiterleiten und neu schreiben, auf Wunsch mit S/MIME signiert
- Notizbücher als PDF oder Word anhängen, PDFs samt Handschrift

**Kalender**
- Woche und Monat aus Home Assistant, Suche
- Termine eintragen
- ändern und löschen über CalDAV, wenn der Kalenderserver in den Optionen steht; Serientermine bleiben unberührt

**Anki**
- Stapel auf dem Gerät lernen, Abgleich mit AnkiWeb
- Karten mit Bildern, Formeln und Tabellen; zurückstellen und aussetzen
- lernt ohne Netz weiter, mit Vorrat für 14 Tage und höchstens 1500 Karten
- kein Ton, dort steht ♪

**Claude**
- Fragen zum geöffneten Notizbuch oder zu einem PDF, samt Markierungen und Handschrift
- schlägt Änderungen am Notizbuch vor und übernimmt sie erst nach deinem Ja
- läuft über die kostenpflichtige API, Gesendetes geht an Anthropic

**Lesen und nachschlagen**
- langer Druck auf ein Wort in PDF oder E-Book öffnet das Wörterbuch: Englisch, Französisch und Latein nach Deutsch, Persisch
  nach Englisch, deutsche Worterklärungen; in Scans ohne erkannten Text geht es nicht
- auf Wunsch mit Wörterbuch auf dem Gerät, dann geht das Nachschlagen auch ohne Netz
- das Wort als Anki-Karte ablegen
- Suche in freien Fachlexika, mit Quellenangabe zum Zitieren
- Links in PDFs reagieren auch auf Tipps knapp daneben, die Seitenübersicht zeigt auf Wunsch nur Seiten mit Notizen
- ein PDF neben dem Notizbuch öffnen, in dem du schreibst (quer)

**Schreiben**
- Markdown-Dateien aus einem Obsidian-Ordner und Notizbücher auf dem Gerät in beide Richtungen abgleichen (nur Mac)
- getippten Text als PDF setzen, mit Markdown und vier festen Stilen: Aufsatz, Brief, Normseite, Korrektur
- Notizbücher im Ordner „Schreiben“ alle 20 Minuten als Markdown auf den Heimserver sichern, frühere Fassungen bleiben
- Persisch tippen mit eingeblendeter Tastatur, oder Umschrift durch Claude in persische Schrift wandeln
- Zehnfingerkurs für die deutsche und die persische Belegung, ohne Netz

**Außerdem**
- eine kleine Uhr in der Kopfzeile
- Telegram und andere Chats über einen eigenen [Matrix-Gateway](https://github.com/moschle/kuckuck/tree/main/server/mp02-gateway); ohne ihn bleibt der Eintrag leer
- Anmeldung in öffentlichen WLANs, etwa in Bibliotheken und bei der Bahn, sofern die Seite ohne JavaScript geht
- Liste der PDFs auf dem Heimserver, geladen wird bei Bedarf

Ohne Netz zeigen die Seiten den letzten Stand, auch die Texte der neuesten Mails. Antworten und gelernte Karten warten in einer Schlange.

## Voraussetzungen

- reMarkable 2 mit Software 3.29.0.153 und ssh-Zugang
- darauf [xovi](https://github.com/asivery/xovi) mit
  [qt-resource-rebuilder](https://github.com/asivery/rm-xovi-extensions) in `/home/root/xovi`
- Home Assistant OS auf amd64, mit Zugriff auf den Ordner für lokale Apps (Add-ons)
- ein Rechner mit Go und openssl; für den Abgleich der Texte ein Mac mit Python ab 3.10

## Einbau

Die Skripte für Gerät und Mac sind an einem Versuchsaufbau durchgelaufen, auch der Weg zurück, aber noch bei niemand anderem. Lies sie, bevor du sie startest.

1. `./einrichten.sh 192.0.2.10` mit der Adresse deines Home Assistant. Das erzeugt Schlüssel, Zertifikat und das Paket.
2. Den Ordner `zentrale` als `remarkable_zentrale` in den Ordner für lokale Apps kopieren, in Home Assistant
   installieren und in den Optionen den Schlüssel aus `~/.folio/schluessel`, Kalender und Konten eintragen.
3. `./aufspielen.sh` spielt das Paket über USB auf und setzt die Einträge ein. Erst wenn alles läuft:
   `./aufspielen.sh autostart`.
4. Für die Texte am Mac: `mac/einrichten.sh`.
5. Auf Wunsch signierte Antworten: `python3 mac/signatur.py zertifikat.p12`, dann ihr Passwort in den Optionen der App eintragen.
6. Auf Wunsch das Wörterbuch für unterwegs: den Auszug des deutschen Wiktionary von
   [kaikki.org](https://kaikki.org/dictionary/downloads/de/) laden, `zentrale/fremdwoerter.db` wie im `zentrale/Dockerfile` bauen,
   `simplemma` installieren und `python3 zentrale/werkzeug/taschenwoerterbuch.py de-extract.jsonl.gz woerter.dat` starten.
   Die Datei kommt nach `/home/root/folio/woerter.dat`. Ohne sie braucht das Nachschlagen Netz.

**Zurück zum Original:** auf dem Gerät `/home/root/folio/ausbauen.sh`. Bleibt die Oberfläche nach dem Start nicht stabil,
geht folio von selbst zurück und schaltet seinen Autostart ab.

## Gut zu wissen

- **Auf eigene Gefahr.** Sichere deine Dokumente vorher. Auf jeder anderen Softwareversion bleibt am Gerät alles, wie es ist.
  Nach einem Systemupdate muss folio neu eingebaut und oft angepasst werden.
- folio blendet „Filter“, „Favoriten“, „Tags“, „Import“ und „Papierkorb“ in der Seitenleiste aus. Der Papierkorb ist dann nur noch
  über die App von reMarkable erreichbar. Wer das nicht will, nimmt die Zeilen mit `visible: false` aus `geraet/qmd/folio.qmd`.
- Ordner mit den Namen „Verwaltung“, „Verwaltungsunterlagen“ und „Unterlagen“ sind für Claude gesperrt.
- Oberfläche und Tastenbelegung sind deutsch.
- Von unterwegs geht es über [Tailscale](https://tailscale.com): Home Assistant muss in deinem Tailnet sein, dann auf dem Gerät
  einmal `/home/root/folio/tunnel anmelden NAME_DES_HEIMSERVERS` starten und den Link öffnen.
- Neue Notizbücher aus dem Obsidian-Abgleich brauchen einen Neustart der Oberfläche. Er kommt nur nach zehn Minuten ohne Benutzung.
- Nur in der Vorschau oder mit Probedaten geprüft: Nachrichten senden, die Tastenkürzel für Persisch, Anki-Karten mit Bild und
  das Bauen der Wörterbücher im Dockerfile.

## Aufbau

    Seiten (QML in xochitl)  →  Bote (Go, auf dem Gerät)  →  Zentrale (Python, Home Assistant)

Passwörter und Schlüssel für Mail, Claude und Anki liegen in den Optionen der Home-Assistant-App. Das Gerät kennt nur den
Schlüssel zum Server. Schriften und Symbole nimmt folio vom Gerät, sie liegen nicht in diesem Repository. Die Schnittstelle steht
in [VERTRAG.md](VERTRAG.md).

## Rückmeldung

Wenn du es ausprobierst, schreib bitte ein [Issue](https://github.com/moschle/remarkable-folio/issues), auch wenn alles klappt.

## Spenden

folio ist kostenlos und bleibt es. Wer mag: [Liberapay](https://liberapay.com/moschle) · [Ko-fi](https://ko-fi.com/moschle)

## Lizenz

[AGPL-3.0](LICENSE), weil die Zentrale das Paket [anki](https://github.com/ankitects/anki) benutzt. Fremde Teile:
[THIRD_PARTY.md](THIRD_PARTY.md). Entstanden mit Claude Code.
Kein Produkt von reMarkable, Anthropic oder Anki, von keinem davon unterstützt.
