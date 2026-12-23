# folio: Mail, Kalender, Claude und Anki in der Seitenleiste des reMarkable 2

*English: [README.md](README.md)*

Acht Einträge in der **originalen** Seitenleiste: Kalender, Mail, Nachrichten, Claude, Anki, Fachtexte, Lexikon, Tippen. Kein Starter, kein zweites
System, bedienbar mit dem Type Folio. Geschrieben wird weiter im Editor von reMarkable. Schriften und Symbole nimmt
folio vom Gerät, sie liegen nicht in diesem Repository.

> **Auf eigene Gefahr.** Getestet auf genau einem Gerät: reMarkable 2, Software **3.29.0.153**. Auf jeder anderen Version
> bleibt alles original, nach einem Systemupdate muss folio neu eingebaut und oft angepasst werden. Sichere deine
> Dokumente vorher. Kein Produkt von reMarkable, Anthropic oder Anki, von keinem davon unterstützt.

![Kalender](bilder/kalender_quer.png)
![Monatsansicht](bilder/monat_quer.png)
![Claude](bilder/claude_quer.png)
![Anki](bilder/anki_quer.png)
![Anki-Karte mit Bild, Formel und Tabelle](bilder/anki_karte_quer.png)
![Tippen üben](bilder/tippen_quer.png)
![WLAN-Anmeldung](bilder/wlan_quer.png)

*Vorschau am Rechner mit erfundenen Daten.*

## Was es kann

| | |
|---|---|
| **Kalender** | Woche und Monat aus Home Assistant, Suche, neue Termine eintragen; ändern und löschen geht nicht |
| **Mail** | mehrere IMAP-Konten in einer Liste, suchen, lesen, antworten, allen antworten, weiterleiten und neu schreiben (auf Wunsch mit S/MIME-Signatur), Notizbücher als PDF oder Word und PDFs samt Handschrift anhängen, in den Papierkorb legen, Anhänge ablegen |
| **Claude** | Gespräch über das geöffnete Notizbuch oder ein PDF samt Markierungen und Handschrift; Änderungen am Notizbuch schlägt es nur vor, übernommen wird erst nach deinem Ja; frühere Gespräche lassen sich suchen |
| **Anki** | Stapel als Baum zum Einklappen, Karten lernen, auch mit Bildern, Formeln und Tabellen, zurückstellen und aussetzen, Abgleich mit AnkiWeb |
| **Lexikon** | Suche in freien Fachlexika mit Quellenangabe zum Zitieren, Wikipedia nur als gekennzeichneter Rückfall; zu jedem Artikel lässt sich Claude fragen |
| **Nachschlagen** | langer Druck auf ein Wort in PDFs, E-Books und den eigenen Seiten: Englisch, Französisch, Latein (FreeDict), Persisch (Wiktionary, Bedeutungen englisch), Deutsch (DWDS, Wikipedia); auf Wunsch Claude; das Wort lässt sich als Anki-Karte ablegen. In Scans ohne erkannten Text geht es nicht |
| **Nachrichten** | Telegram und andere über einen eigenen [mp02-gateway](https://github.com/moschle/kuckuck/tree/main/server/mp02-gateway) (Matrix): Chats lesen, Bilder ansehen, Text schreiben. Ohne diesen Server bleibt der Eintrag leer |
| **Tippen** | Zehnfingerkurs für die deutsche und die persische Belegung, ohne Netz |
| **Persisch schreiben** | persische Belegung mit eingeblendeter Tastatur, Umschrift in persische Schrift durch Claude; in Mail, Nachrichten und Claude |
| **PDFs lesen** | Links reagieren auch auf Tipps knapp daneben; die Seitenübersicht zeigt auf Wunsch nur Seiten mit Notizen |
| **WLAN-Anmeldung** | erscheint nur vor einer Anmeldeseite (Bibliotheken, Bahn): Text, Felder und Knöpfe ohne Browser; Seiten, die nur aus JavaScript bestehen, gehen nicht |
| **PDF neben dem Text** | ein PDF rechts neben dem Notizbuch, in dem du schreibst (quer, neu) |
| **Fachtexte** | Liste der PDF auf dem Heimserver, geladen wird bei Bedarf |
| **Schreiben** (Mac) | Markdown aus einem Obsidian-Ordner und Notizbücher auf dem Gerät in beide Richtungen |

Die Einträge „Filter“, „Favoriten“, „Tags“, „Import“ und „Papierkorb“ blendet folio in der Seitenleiste aus. Der Papierkorb ist dann nur
noch über die App von reMarkable erreichbar. Wer das nicht will, nimmt die Zeilen mit `visible: false` aus `geraet/qmd/folio.qmd`.

Ohne Netz zeigen die Seiten den letzten Stand; Antworten und Karten warten in einer Schlange.

## Aufbau

    Seiten (QML in xochitl)  →  Bote (Go, auf dem Gerät)  →  Zentrale (Python, Home Assistant)

Zugangsdaten für Mail, Claude und Anki liegen nur in den Optionen der Home-Assistant-App. Das Gerät kennt nur den
Schlüssel zur Zentrale. Die Schnittstelle steht in [VERTRAG.md](VERTRAG.md).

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

**Zurück zum Original:** auf dem Gerät `/home/root/folio/ausbauen.sh`. Bleibt die Oberfläche nach dem Start nicht stabil,
geht folio von selbst zurück und schaltet seinen Autostart ab.

## Gut zu wissen

- Claude läuft über die API und kostet je nach Nutzung. Gesendete Texte gehen an Anthropic. Ordner mit den Namen
  „Verwaltung“, „Verwaltungsunterlagen“ und „Unterlagen“ sind für Claude gesperrt.
- Die Oberfläche ist auf Deutsch, die Tastenbelegung ebenfalls.
- Nur in der Vorschau oder mit Probedaten geprüft: Nachrichten senden, die Tastenkürzel für Persisch, Anki-Karten mit Bild, und das Bauen der Wörterbücher im Dockerfile.
- Ton in Anki-Karten spielt das Gerät nicht ab, dort steht ♪.
- Von unterwegs geht es über [Tailscale](https://tailscale.com): Home Assistant muss in deinem Tailnet sein, dann auf dem Gerät einmal
  `/home/root/folio/tunnel anmelden NAME_DES_HEIMSERVERS` starten und den Link öffnen. Ohne das gehen die Bereiche nur im Heimnetz.
- Neue Notizbücher aus dem Abgleich brauchen einen Neustart der Oberfläche. Er kommt nur, wenn zehn Minuten niemand
  das Gerät benutzt hat.

## Spenden

folio ist kostenlos und bleibt es. Wer mag: [Liberapay](https://liberapay.com/moschle) · [Ko-fi](https://ko-fi.com/moschle)

## Lizenz

[AGPL-3.0](LICENSE), weil die Zentrale das Paket [anki](https://github.com/ankitects/anki) benutzt. Fremde Teile:
[THIRD_PARTY.md](THIRD_PARTY.md). Entstanden mit Claude Code.
