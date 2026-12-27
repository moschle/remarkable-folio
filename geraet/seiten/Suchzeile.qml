import QtQuick

// Suchfeld unter der Titelzeile. Es holt sich den Fokus nicht von selbst, sonst klappte ohne Type Folio
// die Bildschirmtastatur auf; wer auf der Tastatur lostippt, landet über nimm() trotzdem darin.
Item {
    id: sz
    required property Stil stil
    property Persisch persisch: null
    property alias text: feld.text
    readonly property bool tippt: feld.activeFocus
    readonly property bool leer: feld.text === ""
    property bool schliessbar: false      // das Kreuz bleibt auch bei leerem Feld stehen
    property var lenke: null              // function(ev): true, wenn die Seite die Taste nimmt (Pfeile, Blättern)
    signal los()                          // Enter oder Pfeil
    signal zu()                           // Kreuz oder Esc

    x: stil.rand
    y: stil.kopf
    width: parent.width - 2 * stil.rand
    height: 88

    function fasse() { feld.forceActiveFocus() }
    // Getipptes, das bei der Seite ankam
    function nimm(ev) {
        if (stil.strg(ev) || !ev.text || ev.text <= " " || ev.text === "\x7f") return false
        feld.forceActiveFocus()
        feld.insert(feld.length, ev.text)
        return true
    }

    Image { anchors.verticalCenter: parent.verticalCenter; source: "qrc:/ark/icons/lens"; sourceSize.width: 40; sourceSize.height: 40 }
    MouseArea { anchors.fill: parent; onClicked: feld.forceActiveFocus() }
    Item {
        x: 64
        width: parent.width - x - 176
        height: parent.height
        clip: true
        Zeichenart { id: schnell; anchors.fill: parent; ziel: feld }
        TextInput {
            id: feld
            anchors.fill: parent
            verticalAlignment: TextInput.AlignVCenter
            font.family: sz.stil.schrift(text, sz.stil.sans)
            font.pixelSize: 32
            maximumLength: 120
            inputMethodHints: Qt.ImhNoAutoUppercase
            cursorDelegate: Rectangle { width: 2; color: "black"; visible: feld.activeFocus }
            onTextChanged: schnell.tippt()
            Keys.onPressed: function(ev) {
                const k = sz.stil.taste(ev)
                ev.accepted = true
                if (sz.persisch && !(sz.stil.strg(ev) && ev.key === Qt.Key_P) && sz.persisch.taste(ev, feld)) return
                if (k === Qt.Key_Escape) sz.zu()
                else if (k === Qt.Key_Return || k === Qt.Key_Enter) { Qt.inputMethod.hide(); sz.los() }
                else ev.accepted = !!sz.lenke && sz.lenke(ev)
            }
        }
    }
    Knopf {
        visible: !sz.leer || sz.schliessbar
        anchors.right: parent.right
        anchors.rightMargin: 68
        anchors.verticalCenter: parent.verticalCenter
        symbol: "x"
        onGetippt: { Qt.inputMethod.hide(); sz.zu() }
    }
    Knopf {
        anchors.right: parent.right
        anchors.rightMargin: -20
        anchors.verticalCenter: parent.verticalCenter
        symbol: "arrow_right"
        enabled: !sz.leer
        onGetippt: { Qt.inputMethod.hide(); sz.los() }
    }
    Rectangle { width: parent.width; height: sz.stil.linie; anchors.bottom: parent.bottom; color: sz.stil.grau }
}
