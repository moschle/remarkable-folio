import QtQuick
import "Belegung.js" as Belegung

// Die Tasten des Type Folio mit deutscher oder persischer Belegung. Groß: die Taste allein, oben links: mit Umschalt.
Item {
    id: tt
    required property Stil stil
    property string sprache: "fa"
    property string ziel                    // hervorgehobenes Zeichen
    readonly property bool fa: sprache === "fa"
    readonly property var ort: ziel ? Belegung.wo(ziel, sprache) : null
    readonly property real t: width / Belegung.breite
    readonly property int zeile: Math.round(t * 0.92)
    signal getippt(string zeichen)          // Fingertipp auf eine Taste; "\b" löscht das Zeichen davor
    // Ohne Type Folio ist der Spicker die Tastatur: Umschalt rastet für ein Zeichen ein, rechts unten wird gelöscht
    property bool tippbar: true           // false: nur Schaubild (Tippen üben)
    property bool hoch: false
    onVisibleChanged: hoch = false
    height: 5 * zeile

    component Kappe: Rectangle {
        property bool dran: false
        readonly property color tinte: dran ? "white" : "black"
        height: tt.zeile - 8
        radius: 8
        color: dran ? "black" : "white"
        border.width: 2
        border.color: dran ? "black" : "#999999"
    }

    Repeater {
        model: 4
        Item {
            id: reihe
            required property int index
            readonly property int nr: index
            y: nr * tt.zeile
            Repeater {
                model: Belegung.reihen[reihe.nr]
                Kappe {
                    id: taste
                    required property var modelData
                    required property int index
                    readonly property string haupt: tt.fa ? modelData.fa : modelData.de.toUpperCase() === "SS" ? "ß" : modelData.de.toUpperCase()
                    readonly property string oben: tt.fa ? modelData.faU : /[a-zäöü]/.test(modelData.de) ? "" : modelData.deU
                    readonly property bool zeichen: /[\u064b-\u0654\u0670]/.test(oben)     // Vokalzeichen brauchen einen Träger
                    x: (Belegung.versatz[reihe.nr] + index) * tt.t + 4
                    width: tt.t - 8
                    dran: !!tt.ort && tt.ort.reihe === reihe.nr && tt.ort.spalte === index
                    Text {
                        anchors.horizontalCenter: parent.horizontalCenter
                        anchors.horizontalCenterOffset: tt.fa ? 8 : 0
                        anchors.verticalCenter: parent.verticalCenter
                        anchors.verticalCenterOffset: tt.fa ? -2 : 0
                        text: taste.haupt
                        textFormat: Text.PlainText
                        color: taste.tinte
                        font.family: tt.fa ? tt.stil.persisch : tt.stil.sans
                        font.pixelSize: Math.round(tt.t * (tt.fa ? 0.42 : 0.34))
                    }
                    Text {
                        x: 9; y: tt.fa ? 0 : 5
                        text: taste.oben === Belegung.HALB || taste.oben === "﷼" ? "" : taste.zeichen ? "ـ" + taste.oben : taste.oben
                        textFormat: Text.PlainText
                        color: taste.dran ? "white" : tt.stil.grau
                        font.family: tt.fa ? tt.stil.persisch : tt.stil.sans
                        font.pixelSize: Math.round(tt.t * 0.23)
                    }
                    Text {                      // die aufgedruckte Taste, damit man sie findet
                        visible: tt.fa && /[a-zäöüß]/.test(taste.modelData.de)
                        x: 10
                        anchors.bottom: parent.bottom
                        anchors.bottomMargin: 5
                        text: taste.modelData.de
                        textFormat: Text.PlainText
                        color: taste.dran ? "white" : tt.stil.grau
                        font.family: tt.stil.sans
                        font.pixelSize: Math.round(tt.t * 0.19)
                    }
                    Rectangle {                 // Fühlleisten auf F und J
                        visible: taste.modelData.de === "f" || taste.modelData.de === "j"
                        anchors.horizontalCenter: parent.horizontalCenter
                        anchors.bottom: parent.bottom
                        anchors.bottomMargin: 6
                        width: Math.round(tt.t * 0.22); height: 3
                        color: taste.tinte
                    }
                    MouseArea {
                        anchors.fill: parent
                        enabled: tt.tippbar
                        onClicked: {
                            const m = taste.modelData
                            const z = tt.hoch ? (tt.fa ? m.faU : /[a-zäöü]/.test(m.de) ? m.de.toUpperCase() : m.deU) : tt.fa ? m.fa : m.de
                            tt.hoch = false
                            if (z) tt.getippt(z)
                        }
                    }
                }
            }
        }
    }
    Kappe {                                     // Umschalt links und rechts
        x: 4; y: 3 * tt.zeile
        width: 1.25 * tt.t - 8
        dran: tt.hoch || (!!tt.ort && tt.ort.umschalt && !(tt.ort.reihe < 4 && Belegung.reihen[tt.ort.reihe][tt.ort.spalte].finger < 4))
        Image { anchors.centerIn: parent; visible: !parent.dran; source: "qrc:/ark/icons/arrow_up"; sourceSize.width: 32; sourceSize.height: 32 }
        MouseArea { anchors.fill: parent; enabled: tt.tippbar; onClicked: tt.hoch = !tt.hoch }
    }
    Kappe {
        x: 12.25 * tt.t + 4; y: 3 * tt.zeile
        width: 2.75 * tt.t - 8
        dran: tt.hoch || (!!tt.ort && tt.ort.umschalt && tt.ort.reihe < 4 && Belegung.reihen[tt.ort.reihe][tt.ort.spalte].finger < 4)
        Image { anchors.centerIn: parent; visible: !parent.dran; source: "qrc:/ark/icons/arrow_up"; sourceSize.width: 32; sourceSize.height: 32 }
        MouseArea { anchors.fill: parent; enabled: tt.tippbar; onClicked: tt.hoch = !tt.hoch }
    }
    Kappe {
        x: 4 * tt.t + 4; y: 4 * tt.zeile
        width: 6 * tt.t - 8
        dran: !!tt.ort && tt.ort.reihe === 4
        Row {                                   // Umschalt und Leertaste: Halbabstand
            visible: tt.fa
            anchors.centerIn: parent
            spacing: 8
            Image { anchors.verticalCenter: parent.verticalCenter; visible: !parent.parent.dran; source: "qrc:/ark/icons/arrow_up"; sourceSize.width: 24; sourceSize.height: 24 }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: "نیم‌فاصله"
                color: parent.parent.dran ? "white" : tt.stil.grau
                font.family: tt.stil.persisch
                font.pixelSize: Math.round(tt.t * 0.23)
            }
        }
        MouseArea { anchors.fill: parent; enabled: tt.tippbar; onClicked: { const z = tt.hoch && tt.fa ? Belegung.HALB : " "; tt.hoch = false; tt.getippt(z) } }
    }
    Kappe {                                     // Löschen: nur ohne Type Folio, mit Tasten gibt es die Rücktaste
        visible: tt.stil.finger
        x: 10.5 * tt.t + 4; y: 4 * tt.zeile
        width: 2 * tt.t - 8
        Image { anchors.centerIn: parent; source: "qrc:/ark/icons/arrow_left"; sourceSize.width: 36; sourceSize.height: 36 }
        MouseArea { anchors.fill: parent; enabled: tt.tippbar; onClicked: { tt.hoch = false; tt.getippt("\b") } }
    }
}
