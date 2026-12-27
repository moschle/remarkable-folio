import QtQuick

// Schnelle Zeichenart des Displays für eine kleine Fläche, in der getippt wird: ohne Blitzen, nur Schwarz und Weiß.
// Jeder Wechsel der Zeichenart zeichnet die ganze Fläche neu. Deshalb bleibt sie wie in den Feldern des Originals an,
// solange das Feld den Fokus hat (ziel) oder die Seite es sagt (halten), und wechselt nicht in jeder Tipppause.
// xofm.libs.epaper gibt es nur auf dem Gerät; fehlt es, bleibt die Fläche leer.
Item {
    id: art
    property Item ziel: null
    property bool halten: false
    readonly property bool an: halten || (ziel !== null && ziel.activeFocus)
    property bool geht: true
    property Item flaeche: null

    // Merkt oben am Navigator, wann zuletzt getippt wurde: die Uhr wartet auf eine Pause
    function tippt() {
        for (let p = art.parent; p; p = p.parent) if (p.folioTaste !== undefined) { p.folioTaste = Date.now(); return }
    }

    onAnChanged: stelle()
    Component.onCompleted: stelle()
    function stelle() {
        if (an && geht && !flaeche) {
            try {
                flaeche = Qt.createQmlObject('import QtQuick; import xofm.libs.epaper as Epaper; Epaper.ScreenModeItem { anchors.fill: parent; mode: Epaper.ScreenModeItem.Animation }', art, "Zeichenart")
            } catch (e) {
                geht = false
            }
        }
        if (flaeche) flaeche.visible = an
    }
}
