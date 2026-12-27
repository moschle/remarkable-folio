# Folio: Aufbau und Schnittstelle

Ziel: reMarkable 2 (Software 3.29.0.153) mit Type Folio als Hauptgerät. Die Bereiche sind echte Einträge in der
originalen Seitenleiste: Kalender, Mail, Nachrichten, Claude, Anki, Fachtexte, Lexikon, PDF, Tippen. Texte entstehen nur im Original.

    Seiten (QML in xochitl)  ->  Bote (Go, auf dem Gerät, 127.0.0.1:8877)  ->  Zentrale (Python, Heimserver, :8788)

- Seiten: nur Darstellung. Sprechen nur mit dem Boten (XMLHttpRequest).
- Bote: Vorrat (Cache), Warteschlange ohne Netz, Zugriff auf Dokumente, Sicherungen. Kennt den Schlüssel der Zentrale.
- Tunnel (geraet/tunnel, 127.0.0.1:8878): Tailscale für unterwegs. Der Bote nimmt ihn, wenn der Heimserver nach 1,5 s nicht direkt antwortet; systemd startet ihn dann, nach 5 Minuten Ruhe endet er.
- Zentrale: Home-Assistant-App (amd64, Docker). Kalender, IMAP/SMTP, Claude, Anki. Alle Zugangsdaten nur dort, in den App-Optionen.

## Allgemein
JSON, UTF-8, Zeiten lokal Europe/Berlin als 2026-12-23T09:00, Tage als 2026-12-23.
Fehler: HTTP 4xx/5xx mit {"fehler": "kurzer deutscher Satz"}. Nicht eingerichtet: 409 {"fehler": "...", "einrichten": true}.
Zentrale: jede Route außer GET /gesund braucht "Authorization: Bearer <schluessel>" (>= 24 Zeichen, zeitkonstanter Vergleich).
Jeder POST trägt den Kopf "X-Kennung: <uuid>". Die Zentrale merkt sich Kennung+Antwort 7 Tage und führt nichts doppelt aus.
Bleibt ein Auftrag ohne Antwort, schickt die Seite denselben Auftrag (Pfad und Inhalt gleich) zehn Minuten lang mit derselben Kennung.

## Bote für die Seiten
GET  /z/<pfad>?...            live von der Zentrale, Antwort wird als Vorrat gespeichert. Zentrale nicht erreichbar: 503.
GET  /vorrat/<pfad>?...       letzter gespeicherter Stand, sofort; 204 wenn keiner. Kopf X-Stand: Zeitpunkt.
POST /z/<pfad>                weiterreichen. Ohne Netz: Pfade kalender, post/antwort, post/neu, post/gelesen, post/verschieben, anki/antwort,
                              anki/weglegen, wort/karte kommen in die Warteschlange -> 202 {"wartet": true}. Andere -> 503.
                              Antwortet die Zentrale mit 502 (ihr Ziel fällt aus), bleiben nur die Aufträge dieses Bereichs liegen
                              (kalender, post, anki, wort), die anderen gehen weiter hinaus. anki/zurueck streicht zuerst die jüngste
                              noch wartende Antwort (200), ist sie gerade unterwegs: 423. wort/claude, claude/frage, claude/uebernehmen,
                              claude/bereit gehen nie über /z (404), nur über die eigenen Routen mit Ordnerprüfung.
GET  /stand                   {"netz": bool, "wartet": n}
GET  /wlan                    {"stand": "offen"|"anmelden"|"aus"}, höchstens alle 20 s eine Anfrage ins Netz
GET  /wlan/seite              {"stand","name","titel","teile":[{"art":"text"|"feld"|"haken"|"wahl"|"knopf"|"link","text","id","geheim","wert","an","auswahl"}]}, die Anmeldeseite von vorn
POST /wlan/tat {"id","werte":{"id":"wert"}} -> Formular abschicken oder Verweis folgen, Antwort wie /wlan/seite
GET  /tippen, POST /tippen     Stand der Tippübungen (daten/tippen.json, nur auf dem Gerät): {"sprache","tasten","de":{"lektion","weit","z":{Zeichen:[Fehler,ms,Anschläge]}},"fa":{...}}
GET  /dokumente               [{"id","name","ordner","geaendert"}] für Claude: PDFs und beschriebene Notizbücher, zuletzt benutzte zuerst, max. 500, ohne gesperrte Ordner (auch darunter), mit "art":"text"|"pdf"
GET  /dokumente?pdf=1         dasselbe samt PDFs, max. 500: dazu "art":"text"|"pdf", "groesse" (Bytes, nur PDF)
POST /post/senden             {"an","betreff"} oder {"id"} (Antwort), {"text","anhaenge":[{"id","art":"pdf"|"docx"}]}; Bote hängt Seiten und PDFs an
                              und gibt den Auftrag an post/neu bzw. post/antwort; ohne Netz 202. Zusammen höchstens 18 MB, nichts aus Verwaltung/Unterlagen
POST /claude/frage            {"text","dokument": id|null} Bote hängt die Seiten an und reicht an die Zentrale weiter
POST /claude/bereit           {"dokument": id} schickt ein ausgewähltes PDF schon vorab zur Zentrale, 403 aus gesperrten Ordnern
GET  /notizseiten?id=         [Seitenkennung] beschriebene Seiten, für die Seitenübersicht des Originals (folio-notizseiten.qmd)
POST /claude/uebernehmen      {"aenderung": id} Bote sichert, holt die neue Fassung von der Zentrale, schreibt sie -> {"ok":true}
POST /ablegen                 {"mail": id, "anhang": nr, "ziel": "remarkable"|"fachtexte"|"verwaltung"}

## Zentrale
GET  /gesund -> "ok"
GET  /bereiche -> {"kalender":true,"post":bool,"claude":bool,"anki":bool} (eingerichtet?)

### Kalender (Home Assistant Core API über http://supervisor/core/api, Token SUPERVISOR_TOKEN)
GET  /kalender?von=&bis= -> {"stand","termine":[{"titel","ort","notiz","kalender","von","bis","ganz"}],"fehler":["Name"],"kalender":["Privat","Uni",...]}
     Gelesen werden nur die Kalender aus den Optionen.
     ganztägig: von/bis nur Tage, bis = letzter Tag einschließlich. Doppelte (gleiche Zeit+Titel) nur einmal. Sortiert, ganztägige zuerst.
POST /kalender {"titel","von","bis","ganz","kalender"} -> calendar.create_event. {"ok":true}.

POST /kalender/loeschen {"kalender","titel","von","bis","ganz"}; POST /kalender/aendern {"alt":{...},"neu":{"titel","von","bis","ganz","ort","notiz"}}
     direkt am Kalenderserver (caldav.py, Optionen kalender_caldav_adresse/_name/_passwort; ohne sie 409 einrichten). Gefunden wird über
     Kalender, Titel und Beginn; genau ein Termin muss passen. Serientermine: 422. Woanders geändert: 409. In der Terminansicht: Stift (E) ändert, Papierkorb (D, zweimal) löscht; ohne Netz geht beides nicht.

### Post (IMAP/SMTP, mehrere Konten, KI-frei)
GET  /post?seite=1[&ordner=gesendet|papierkorb] -> {"stand","mails":[{"id","konto","von","adresse","betreff","zeit","neu":bool,"anhang":bool}],"seiten":n,"fehler":[konto]} 9 je Seite, neueste zuerst nach Ankunft, ohne ordner der Posteingang
GET  /post/mail?id= -> {"id","konto","von","adresse","antwort_an","an","betreff","signiert":bool,"zeit","absaetze":[{"text","rtl":bool}],"frueher":[{"text","rtl"}],"anhaenge":[{"nr","name","art","groesse","seiten"}]}
     antwort_an: wohin eine Antwort wirklich geht (Reply-To, sonst From); das zeigt die Antwortseite vor dem Senden.
     text ist reiner Text; Signaturen, Werbung, Zitatköpfe und Zählpixel weg; zitierter Verlauf in "frueher".
POST /post/gelesen {"id"}
POST /post/verschieben {"id","ziel":"papierkorb"|"zurueck"} -> auf dem Server verschoben, {"ok":true}; auch wenn die Mail schon weg ist
POST /post/antwort {"id","text"} -> Antwort an den Absender mit In-Reply-To/References, Kopie in Gesendet. {"ok":true,"an":adresse}
     502 = Ausfall, der Bote versucht es wieder; 502 mit "unklar":true = vielleicht gesendet, wird nie von selbst wiederholt
     (auch wenn die Zentrale mitten im Versand neu gestartet ist); 422 = der Mailserver lehnt endgültig ab, kein neuer Versuch.
     Beide Wege nehmen "anhaenge":[{"name","art":"pdf"|"docx","seiten":[{"id","rm"}]} oder {"name","art":"pdf","pdf":base64}]; Texte setzt LibreOffice (anlage.py).
POST /post/neu {"an":"a@x.example, b@y.example","betreff","text","anhaenge"} -> wie post/antwort; Absender ist das Konto mit Signatur, sonst das erste
GET  /post/adressen -> {"von","signiert","adressen":[{"name","adresse"}]} aus den letzten 2000 Mails je Ordner (Gesendet, Eingang), häufigste zuerst
GET  /post/anhang?id=&nr=&pdf=1 -> Bytes; Word/Bilder mit pdf=1 als PDF
GET  /post/zertifikat -> {"datei":bool,"passwort":bool,"adressen":[...],"bis":"2027-06-30"}; PUT /post/zertifikat (Bytes der .p12)
     Antworten aus einem Konto, auf dessen Adresse das Zertifikat lautet, gehen mit S/MIME-Signatur hinaus. Passt das Passwort nicht oder ist es abgelaufen: 409, nichts gesendet
POST /post/ablegen {"id","nr","ziel":"fachtexte"|"verwaltung"} -> nach /share/fachtexte bzw. /share/verwaltung-eingang

### Claude
GET  /claude -> {"verlauf":[eintrag],"denkt":bool,"frei":minuten,"zu":bool}
     eintrag = {"wer":"ich"|"claude","text","rtl"} oder {"wer":"claude","aenderung":{"id","alt","neu","stand":"offen"|"ja"|"nein"}}
POST /claude/frage {"text","dokument":{"id","name","seiten":[{"id","rm":base64}]}|null} -> 202 sofort, Antwort entsteht im Hintergrund, Seite fragt GET /claude alle 2 s
POST /claude/uebernehmen {"aenderung","seite":{"id","rm":base64}} -> {"rm":base64} oder 409 wenn der alte Satz nicht mehr genau einmal da ist
POST /claude/ablehnen {"aenderung"}
POST /claude/neu -> Verlauf leeren (archivieren)
Claude-Zeit: Minuten je Tag und Uhrzeiten in den Optionen.

### Anki (Paket anki, eigene Sammlung, AnkiWeb-Abgleich)
GET  /anki -> {"stapel":[{"id","name","kurz","ebene","kinder","zu","neu","lernen","wiederholen"}],"stand"} Zahlen samt Unterstapeln; Stapel "Archiv" fehlen
POST /anki/klappen {"stapel","zu":bool} -> {"ok":true}
GET  /anki/karten?stapel= -> {"stapel","karten":[{"id","frage":[zeile],"antwort":[zeile],"stufen":["1 Min.","10 Min.","2 T.","4 T."]}],"rest":n} bis 100 fällige
     zeile = {"text","rtl":bool,"gross":bool}
POST /anki/antwort {"karte","note":1..4,"zeit":iso} -> {"ok":true}
POST /anki/zurueck -> letzte Antwort zurücknehmen
POST /anki/abgleich -> AnkiWeb-Abgleich, {"ok":true,"stand"}. Voller Abgleich nötig: 409, nie von selbst hochladen oder überschreiben.

### Fachtexte (Originale, /share/fachtexte)
GET  /fachtexte -> {"texte":[{"id","datei","titel","gruppe","stand":"läuft"|"offen"|"gelesen"|"","art","groesse"}]}
GET  /fachtexte/datei?id= -> Bytes
PUT  /claude/mempalace (SQLite-Auszug vom Mac: texte(text, bereich, quelle))
PUT  /fachtexte/datei?name= (Bytes), PUT /fachtexte/liste [{"datei","titel","gruppe","stand"}] in Lesereihenfolge: nur der Mac
Bote: POST /fachtexte/laden {"id","titel"} -> {"ok","datei","ordner","name"}; GET /fachtexte/geladen -> Namen in der Bibliothek

### Lexikon (lexikon.py)
GET  /lexikon?q= -> {"treffer":[{"id","titel","quelle","zusatz"}],"fehler":[quelle]}; ohne q: zuletzt gelesen. DWDS, Docupedia, Stanford (SEP), Open Encyclopedia of Anthropology; Wikipedia nur ohne Treffer in den Fachlexika. Deutsche Wörter finden englische Artikel über den englischen Titel des Wikipedia-Artikels.
GET  /lexikon/artikel?id= -> {"id","titel","autor","stand","quelle","sprache","url","zitat","kapitel":[{"titel","absaetze":[{"art":"p"|"h"|"li"|"klein"|"zitat","text","rtl"}]}]}
     id = "sep:name" | "oea:name" | "docupedia:name" | "dwds:wort" | "wiki:Titel". Titellisten 30 Tage, Artikel 60 Tage in /data/lexikon.
POST /claude/frage mit "dokument":{"id":"lexikon:<id>"}: Artikel als Material, nicht änderbar. Der Bote reicht solche ids unverändert durch.
Encyclopaedia Iranica fehlt: die Seite weist automatische Abrufe mit einer Bot-Prüfung ab.

Persisch im Lexikon (woerterbuch.json.gz aus Wiktionary/kaikki.org, CC BY-SA, gebaut mit werkzeug/woerterbuch.py): ids "fa:", "fade:" (deutsches Stichwort), "fac:" (Claude auf Antippen, als ohne Quelle gekennzeichnet, gespeichert). Persische Suchwörter fragen nur Persisch.

### Persisch (persisch.py)
POST /persisch {"text"} -> {"text"}: Umschrift in persische Schrift durch Claude, höchstens 4000 Zeichen. Nur der Entwurf geht hinaus.
Seiten: Persisch.qml (eine Instanz in Folio.qml), Belegung.js (ISIRI 9147), Tastatur.qml (Spicker). Strg+Leertaste Belegung, Strg+K Spicker, Strg+P wandeln und zurück, Umschalt+Leertaste Halbabstand.

### Nachrichten (nachrichten.py, Server mp02-gateway aus github.com/moschle/kuckuck)
Optionen nachrichten_adresse, nachrichten_schluessel; der Schlüssel öffnet alle Chats lesend und schreibend.
GET  /nachrichten -> {"version","chats":[{"id","name","dienst","zeile","zeit","neu","archiv"}]}
GET  /nachrichten/chat?id=&vor= -> {"nachrichten":[{"id","zeit","von","ich","art","text","rtl","dauer"?}],"vor"}; art = text|sprache|ton|bild|video|datei|gesperrt
GET  /nachrichten/warten?seit= -> {"version","neues"}, bleibt bis 18 s offen
GET  /nachrichten/bild?id=&nachricht= -> graues JPEG
POST /nachrichten/senden {"id","text"}; POST /nachrichten/gelesen {"id","nachricht"}
Der Bote merkt sich warten, bild und ältere Seiten nicht. Senden kommt nie in die Warteschlange.

### Anhänge: Ordner und Handschrift (tinte.py)
Mailanhänge wählt man selbst, deshalb gelten die gesperrten Ordner (Unterlagen, Verwaltung) dort nicht. Für Claude bleiben sie gesperrt.
Zu jedem PDF schickt der Bote "blaetter":[{"pdf":n|-1,"rm":base64?}] in der Reihenfolge des Geräts. Die Zentrale zeichnet Striche und Markierungen ein (227 Einheiten je Zoll, x ab Seitenmitte, y von oben); ohne Zeichnung bleibt das PDF bytegleich. Klappt das Einzeichnen nicht, geht die Mail nicht hinaus (422).

### Texte sichern (texte.py, Bote sichern.go)
POST /texte {"id","name","seiten":[{"id","rm":base64}]} -> {"ok":true,"datei"} | {"ok":true,"leer":true}; 422 unlesbar
Der Bote schickt alle 20 Minuten jedes Notizbuch unter "Schreiben", dessen Seiten sich geändert haben (daten/texte.json), nichts aus
gesperrten Ordnern. Die Zentrale schreibt /share/schreiben/<Name>.md; jede frühere Fassung bleibt in .verlauf/<id>/. Nur diese Richtung.
Mail: Der Bote holt die ersten drei Seiten des Eingangs samt den Texten ihrer Mails in den Vorrat (ohne sie als gelesen zu melden).

### Tippen (Tippen.qml, Uebung.js, Kursdaten.js, Haende.qml; Belegung.js und Tastatur.qml gemeinsam mit dem Spicker)
Zehnfingerkurs ohne Netz. Jede Lektion bringt wenige neue Zeichen; Wörter mit schwachen Zeichen kommen öfter. Weiter geht es ab 95 % Genauigkeit.
Kursdaten.js baut geraet/kurs/bauen.py aus KTouch (deutsch, Markus Frisch, GPL-2.0-or-later) und Pilla (persisch, Amin Moniry, MIT).

### Alltagsgriffe
GET /post?...&suche= durchsucht Kopf und Text auf dem Server. POST /post/verschieben nimmt "ids" (Liste). Senden: "alle":true antwortet allen, "weiter":id mit "mit":[Nummern] leitet samt Anhängen weiter. Mail-JSON: "alle", "eigene".
GET /claude/archiv?suche=, POST /claude/oeffnen {"id"}, POST /claude/weglegen {"id","zurueck"} (Papierkorb, nichts wird endgültig gelöscht). GET /kalender?suche= ein Jahr zurück und voraus.
Suchzeile.qml ist das gemeinsame Suchfeld. Kopf.eingabe setzt den Fokus ins Feld; ohne Type Folio zeigt die Titelzeile damit den Knopf für die Bildschirmtastatur. Folio.tastatur rückt die Seiten darüber.

### Nachschlagen (nachschlag.py, Nachschlag.qml)
Langer Druck auf ein Wort. In PDFs und E-Books über die Auswahl des Originals (folio.qmd: SceneViewGestures, DeviceSceneView, PdfTextSelectionHandler), in Mail, Nachrichten, Claude und Lexikon über Folio.qml. Mail ohne Claude.
POST /wort {"wort","umfeld"} -> {"wort","zusatz","zeilen":[{"text","rtl"}],"quelle","sprache","gesucht","satz","gestoert","claude"}; umfeld = Text ringsum mit Zeilenumbrüchen. Persisch: Wiktionary; Deutsch: DWDS, dann Wikipedia; Englisch, Französisch, Latein: FreeDict (fremdwoerter.db, gebaut mit werkzeug/fremdwoerter.py im Dockerfile). Kein Treffer: zeilen leer.
POST /wort/claude {"wort","umfeld"} -> wie /wort, dazu "karte" (kurze Bedeutung). Der Bote nimmt es unter /wort/claude mit "dokument" an und lässt gesperrte Ordner nicht durch (403).
POST /wort/karte {"wort","bedeutung","satz","werk"} -> {"ok","neu":bool}; Persisch nach "Persisch", alles andere nach "Nachgeschlagen", Marke "nachgeschlagen". Ohne Netz wartet die Karte (202).

## Bilder, PDFs, Monat
Anki: Kartenseiten mit Bildern, Formeln, Tabellen oder verdeckten Bildteilen zeichnet die Zentrale (karten.py): zeile bekommt "bild" (data-URL), "b", "h"; "text" bleibt dabei. "reich": Auszeichnung als StyledText (b, i, u). "statt":true an der Karte: die Rückseite enthält die Frage schon. Eine Abfrage zeichnet höchstens 9 Sekunden, dann kommen weniger Karten. Bilder holt der Medienabgleich nach jedem Abgleich. Eine Karte, die nur Ton hat, zeigt ♪.
POST /anki/weglegen {"karte","art":"aussetzen"|"zurueckstellen"}; /anki/zurueck nimmt auch das zurück. Tasten wie in Anki: @ und -.
Claude mit PDF: GET /claude/pdf?stand= -> {"da":bool}, PUT /claude/pdf?stand= (rohe Bytes, höchstens 60 MB, die letzten 10 bleiben unter /data/claude-pdf). stand = <id>_<Größe>-<Zeit>, hex.
POST /claude/frage mit "dokument":{"id","name","pdf":stand,"hier":aufgeschlagene Seite ab 1,"blaetter":[{"pdf","rm","weg"}]}. Text und Markierungen gehen als Text mit, Handschrift holt sich Claude als Bild (seite_ansehen). PDFs sind nicht änderbar.
Kalender: Monatsansicht (Monat.qml) fragt 42 Tage. Zeiträume über 14 Tage kommen aus dem gemerkten Vorrat, live überlasten sie Home Assistant. Taste M.
qmd: folio-links.qmd und folio-notizseiten.qmd stammen aus xovi-qmd-extensions (Mitchell Scott, GPL-3.0-only).

## Entwürfe, Sperre, Übernehmen, mehrtägige Termine

Bote:
GET  /entwuerfe               {"post":{fach:entwurf},"claude":{"text"},"nachrichten":{chat:text}} aus daten/entwuerfe.json, überlebt Neustarts
POST /entwuerfe               {"bereich","inhalt"} legt den Entwurf eines Bereichs ab, "inhalt": null löscht ihn. Die Seiten schreiben 2 s nach dem letzten Tastendruck.
POST /claude/uebernehmen      fragt die Zentrale mit "probe": true, schreibt die Seite und meldet erst danach /claude/uebernommen; scheitert die Meldung, wartet sie in der Schlange.
Gesperrt für Claude sind Ordner, deren Name "verwaltung" oder "unterlagen" enthält (ohne Groß/Klein), samt allem darunter. Dokumente, die nur so heißen, sind es nicht.

Zentrale:
POST /claude/uebernehmen      mit "probe": true bleibt der Vorschlag offen
POST /claude/uebernommen      {"aenderung"} -> der Vorschlag gilt als übernommen
GET  /claude                  dazu "von": erste Stunde des Tages, ab der Claude antwortet
GET  /lexikon                 "zuletzt" kommt aus gelesen.json (geöffnete Einträge), nicht mehr aus Nachgeschlagenem
POST /kalender                "ganz": true mit "bis" später als "von" legt einen mehrtägigen Termin an (bis einschließlich)
/post/adressen hält 30 Min. vor; eine Mail an sich selbst kommt aus dem Papierkorb in den Eingang zurück.

Seiten: In der Mailliste löscht nur D oder Entf, die Rücktaste nicht mehr. Kalender: Esc oder der Pfeil am Suchtreffer führt in dieselbe Trefferliste zurück.

## Anki und Nachschlagen ohne Netz

Anki (geraet/bote/anki.go): Der Bote holt alle 20 Minuten und nach dem Nachsenden einen Plan für 14 Tage, höchstens 1500 Karten, und legt die
Kartenseiten einzeln unter daten/anki/karten ab. /vorrat/anki und /vorrat/anki/karten rechnet er daraus und aus den Antworten seit dem Plan:
Tagesgrenzen, Lernschritte, Geschwister, Zurücknehmen, Tageswechsel. Die Antwort trägt "geraet": true. Was erst in Tagen wiederkommt, rechnet nur die
Zentrale; bis zum nächsten Plan bleibt die Karte weg. Solange Anki-Antworten warten, gibt es keinen neuen Plan und /z/anki antwortet nach 4 s mit 503.
GET  /anki/plan               {"bis": Tageswechsel (Unixzeit),"stand","stapel":[wie /anki, dazu "neu_heute","wdh_heute","neu_tag","wdh_tag","frei","lern":[s],"wieder":[s],"vergraben":[neu,wdh,lern]}],
                              "karten":[{"id","stapel","notiz","art":0 neu|1 lernen|2 wiederholen,"ab","nochmal","rest","f": Fassung,"stufen"?}]}
GET  /anki/inhalt?ids=1,2     {"karten":{id: Karte ohne "stufen" | null}}, höchstens 60; was in der Zeit nicht zu schaffen war, fehlt
POST /anki/antwort            kommt sie über 5 Minuten zu spät an, zählt die Frist ab "zeit"

Nachschlagen (geraet/bote/woerter.go): POST /z/wort beantwortet ohne Netz, bei einem Ausfall oder nach 5 s Warten das Wörterbuch auf dem Gerät,
/home/root/folio/woerter.dat (eigene Datei, nicht in geraet.tgz; fehlt sie, bleibt es bei 503). Deutsch aus dem deutschen Wiktionary, Englisch,
Französisch, Latein aus FreeDict, Persisch aus Wiktionary. Ohne DWDS, Wikipedia und Claude. Steht das Wort nicht darin: 503.
Gebaut mit zentrale/werkzeug/taschenwoerterbuch.py, geprüft mit FOLIO_WOERTER=... go test.
vorschau/ohne_netz.py prüft Zentrale, Bote und Seite zusammen, mit und ohne Netz.

## PDF aus Markdown (satz.py, satz.css, Pdf.qml)
Getippter Text eines Notizbuchs wird Markdown (rmtext.lies) und mit WeasyPrint gesetzt, ohne KI. Jede Zeile am Gerät ist ein Absatz, Umschalt+Enter bricht im Absatz um.
Stile: aufsatz (A4, EB Garamond, Überschriften Inter oder Forma, wenn die Schrift da ist), brief (DIN 5008 Form B), normseite (30 Zeilen zu 60 Anschlägen), korrektur (so groß wie das Display, rechts Rand für den Stift). Jeder Stil ist ein Abschnitt in satz.css.
Markdown: Überschriften, *kursiv*, **fett**, Listen, > Zitat, Tabellen, ---, Fußnoten [^1] mit [^1]: Text. Fußnoten stehen am Seitenfuß; fehlt ein Gegenstück, bleibt der Text stehen und "hinweis" nennt es.
Kopfangaben in den ersten Zeilen (An, Von, Betreff, Datum, Titel, Untertitel, Autor, Sprache) oder als YAML-Kopf. Absender im Brief: Von, sonst die Option "absender" (Teile durch Komma).
POST /satz {"name","stil","seiten":[{"id","rm"}]} -> {"pdf":base64,"stil":"Aufsatz","hinweis"}. Bote: POST /satz {"id","stil"} -> {"ok","datei","ordner","name","hinweis"}; das PDF kommt in den Ordner des Textes, der Name trägt Stil und Uhrzeit, ein altes PDF wird nie ersetzt.
