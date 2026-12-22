import QtQuick

// Titelzeile einer Seite: Titel links, Nebensache und Symbolknöpfe rechts
Item {
    id: kopf
    required property Stil stil
    property string titel
    property string symbol
    property string neben
    property string lage          // "", "netz", "wartet", "ok", "fehler"
    property var taten: []        // [{ s: Symbol, n: Name, aus: bool }]
    property string gewaehlt
    signal tat(string n)
    signal titelGetippt()

    anchors.left: parent.left
    anchors.right: parent.right
    height: stil.kopf

    Image {
        id: zeichen
        visible: kopf.symbol !== ""
        x: stil.rand
        anchors.verticalCenter: parent.verticalCenter
        source: kopf.symbol ? "qrc:/ark/icons/" + kopf.symbol : ""
        sourceSize.width: 48; sourceSize.height: 48
    }
    Text {
        id: wort
        x: zeichen.visible ? stil.rand + 68 : stil.rand
        width: Math.max(0, rechts.x - x - 32)
        anchors.verticalCenter: parent.verticalCenter
        text: kopf.titel
        elide: Text.ElideRight
        maximumLineCount: 1
        horizontalAlignment: Text.AlignLeft
        textFormat: Text.PlainText
        font.family: stil.schrift(kopf.titel, stil.serif)
        font.pixelSize: 48
        MouseArea { anchors.fill: parent; anchors.margins: -24; onClicked: kopf.titelGetippt() }
    }
    Row {
        id: rechts
        anchors.right: parent.right
        anchors.rightMargin: stil.rand - 20
        anchors.verticalCenter: parent.verticalCenter
        spacing: 8
        Text {
            anchors.verticalCenter: parent.verticalCenter
            visible: text !== ""
            text: kopf.neben
            textFormat: Text.PlainText
            rightPadding: 20
            color: stil.grau
            font.family: stil.schrift(kopf.neben, stil.sans)
            font.pixelSize: 28
        }
        Item {
            visible: kopf.lage !== ""
            width: 60; height: 88
            anchors.verticalCenter: parent.verticalCenter
            Image {
                anchors.verticalCenter: parent.verticalCenter
                source: kopf.lage === "" ? "" : "qrc:/ark/icons/" + (kopf.lage === "netz" ? "wifi_off_alt" : kopf.lage === "wartet" ? "clock" : kopf.lage === "ok" ? "checkmark" : "warning_circle")
                sourceSize.width: 40; sourceSize.height: 40
            }
        }
        Repeater {
            model: kopf.taten
            Knopf {
                required property var modelData
                symbol: modelData.s
                enabled: !modelData.aus
                gewaehlt: kopf.gewaehlt === modelData.n
                onGetippt: kopf.tat(modelData.n)
            }
        }
    }
    Rectangle {
        x: stil.rand
        width: parent.width - 2 * stil.rand
        anchors.bottom: parent.bottom
        height: stil.linie
        color: "black"
    }
}
