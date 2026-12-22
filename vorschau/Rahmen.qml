import QtQuick
import "../geraet/seiten"

// Nur Vorschau: die Kopfzeile des Geräts als Attrappe, darunter die Fläche der Seiten.
Rectangle {
    id: rahmen
    color: "white"
    property alias folio: folio
    property int zu: 0
    readonly property int kopf: 114

    Image { x: 40; y: 33; source: "qrc:/ark/icons/burger"; sourceSize.width: 48; sourceSize.height: 48 }
    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        y: 36
        text: "reMarkable"
        font.family: "reMarkable Sans"; font.pixelSize: 34; font.weight: Font.Medium
    }
    Row {
        anchors.right: parent.right; anchors.rightMargin: 32
        y: 37; spacing: 16
        Image { source: "qrc:/ark/icons/wifi_3"; sourceSize.width: 40; sourceSize.height: 40 }
        Image { source: "qrc:/ark/icons/battery_full"; sourceSize.width: 40; sourceSize.height: 40 }
    }
    Folio {
        id: folio
        objectName: "folio"
        y: rahmen.kopf
        width: parent.width
        height: parent.height - rahmen.kopf
        focus: true
        onSchliessen: rahmen.zu++
    }
}
