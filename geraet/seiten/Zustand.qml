import QtQuick

// Ein Symbol, höchstens eine Zeile
Item {
    id: zustand
    required property Stil stil
    property string lage      // "", "laden", "netz", "einrichten", "fehler", "leer", "zu"
    property string satz
    visible: lage !== ""
    Column {
        anchors.centerIn: parent
        spacing: 20
        Image {
            anchors.horizontalCenter: parent.horizontalCenter
            source: zustand.lage === "" ? "" : "qrc:/ark/icons/" + ({ laden: "clock", netz: "wifi_off_alt", einrichten: "cog", fehler: "warning_circle", leer: "checkmark", nichts: "lens", zu: "clock", tasten: "keyboard" }[zustand.lage] || "information_circle")
            sourceSize.width: 64; sourceSize.height: 64
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: text !== ""
            width: Math.min(implicitWidth, zustand.width - 2 * stil.rand)
            text: zustand.satz
            textFormat: Text.PlainText
            elide: Text.ElideRight
            maximumLineCount: 1
            color: stil.grau
            font.family: stil.sans
            font.pixelSize: stil.text
        }
    }
}
