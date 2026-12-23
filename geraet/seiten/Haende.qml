import QtQuick
import "Belegung.js" as Belegung

// Zehn Finger, der gesuchte gefüllt; mit Umschalt auch der kleine Finger der anderen Hand
Row {
    id: haende
    property var ort: null                  // aus Tastatur.ort
    readonly property int finger: !ort ? -1 : ort.reihe === 4 ? 8 : Belegung.reihen[ort.reihe][ort.spalte].finger
    readonly property int halte: !ort || !ort.umschalt ? -1 : ort.reihe === 4 || finger > 3 ? 0 : 7
    readonly property var laengen: [44, 64, 72, 62, 34, 34, 62, 72, 64, 44]
    spacing: 12
    height: 76
    Repeater {
        model: 10
        Item {
            id: einer
            required property int index
            // 0 bis 3 linke Finger, 4 und 5 die Daumen, 6 bis 9 rechte Finger
            readonly property int nr: index < 4 ? index : index < 6 ? 8 : index - 2
            width: index === 5 ? 34 : index === 4 ? 74 : 34
            height: 76
            Rectangle {
                width: 34
                height: haende.laengen[einer.index]
                anchors.bottom: parent.bottom
                radius: 17
                color: einer.nr === haende.finger || einer.nr === haende.halte ? "black" : "white"
                border.width: 2
                border.color: color == "#000000" ? "black" : "#999999"
            }
        }
    }
}
