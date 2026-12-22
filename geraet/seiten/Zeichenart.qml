import QtQuick

// Schnelle Zeichenart des Displays unter einem Eingabefeld, solange getippt wird.
// xofm.libs.epaper gibt es nur auf dem Gerät; fehlt es, bleibt die Fläche leer.
Item {
    id: art
    property bool an: false
    property bool geht: true
    property Item flaeche: null

    function tippt() { an = true; ende.restart() }

    onAnChanged: {
        if (an && geht && !flaeche) {
            try {
                flaeche = Qt.createQmlObject('import QtQuick; import xofm.libs.epaper as Epaper; Epaper.ScreenModeItem { anchors.fill: parent; mode: Epaper.ScreenModeItem.Animation }', art, "Zeichenart")
            } catch (e) {
                geht = false
            }
        }
        if (flaeche) flaeche.visible = an
    }
    Timer { id: ende; interval: 1500; onTriggered: art.an = false }
}
