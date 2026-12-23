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
    property var reiter: []       // [{ w: Wort, n: Name }] statt des Titels
    property string reiterAn
    property var eingabe: null    // function(): setzt den Fokus ins Eingabefeld der Seite
    signal reiterGetippt(string n)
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
    Row {
        x: stil.rand
        height: parent.height
        spacing: 44
        Repeater {
            model: kopf.reiter
            Item {
                id: blatt
                required property var modelData
                width: name.width
                height: parent.height
                Text {
                    id: name
                    anchors.verticalCenter: parent.verticalCenter
                    text: blatt.modelData.w
                    font.family: stil.serif
                    font.pixelSize: 40
                    color: blatt.modelData.n === kopf.reiterAn ? "black" : stil.grau
                }
                Rectangle { visible: blatt.modelData.n === kopf.reiterAn; y: parent.height - 8; width: parent.width; height: 6; color: "black" }
                MouseArea { anchors.fill: parent; anchors.leftMargin: -22; anchors.rightMargin: -22; onClicked: kopf.reiterGetippt(blatt.modelData.n) }
            }
        }
    }
    Text {
        id: wort
        visible: !kopf.reiter.length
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
            width: Math.min(implicitWidth, kopf.width * 0.36)
            elide: Text.ElideRight
            maximumLineCount: 1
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
                zusatz: modelData.z || ""
                onGetippt: kopf.tat(modelData.n)
            }
        }
        Knopf {
            visible: stil.finger && kopf.eingabe !== null
            symbol: stil.offen ? "keyboard_hide" : "keyboard"
            onGetippt: { const auf = !stil.offen; if (auf) kopf.eingabe(); stil.blende(auf) }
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
