Vorschau der Seiten ohne Gerät (PySide6, offscreen, Software-Zeichnung wie auf dem Gerät).

    python3 zeigen.py <seite> [breite hoehe] [--hoch] [--fall voll|leer|einrichten|fehler] [--ohne-netz] [--ohne-vorrat]
                      [--claude zu|aus|denkt|leer|lang] [--tasten "Down,Return,text:Hallo,Ctrl+Return"]   -> bild_<seite>.png
    python3 zeigen.py alle [teil ...]    alle Zustände quer und hochkant nach bilder/
    python3 zeigen.py pruefen            Tastatur- und Fingerbedienung mit QTest (pruefen.py)

Rahmen.qml stellt die Kopfzeile des Geräts als Attrappe dar (114 px), darunter liegt Folio.qml aus ../geraet/seiten.
attrappe.py spielt den Boten auf 127.0.0.1:8877 mit erfundenen Daten; läuft in zeigen.py mit, allein mit python3 attrappe.py.
Die echten Symbole liegen unter qrc:/ark/icons/<name> (ark.rcc), die Schriften des Geräts unter schriften/.
Fehlt dem Rechner libEGL.so.1, genügt eine Kopie in lib/ (libEGL, libGLdispatch, libOpenGL aus libegl1, libglvnd0, libopengl0);
zeigen.py nimmt den Ordner selbst in LD_LIBRARY_PATH.
