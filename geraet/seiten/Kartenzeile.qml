import QtQuick

// Eine Zeile einer Anki-Karte: Text, ausgezeichneter Text oder ein von der Zentrale gezeichnetes Bild
Item {
    id: zeile
    required property var modelData
    required property Stil stil
    property bool vorn: false
    readonly property bool gross: !!modelData.gross
    readonly property bool rtl: !!modelData.rtl

    width: parent ? parent.width : 0
    height: modelData.bild ? bild.height : wort.height

    Image {
        id: bild
        visible: !!zeile.modelData.bild
        anchors.horizontalCenter: parent.horizontalCenter
        width: visible ? Math.min(zeile.width, zeile.modelData.b) : 0
        height: visible ? Math.round(width * zeile.modelData.h / zeile.modelData.b) : 0
        source: zeile.modelData.bild || ""
        smooth: true
    }
    Text {
        id: wort
        visible: !zeile.modelData.bild
        width: parent.width
        text: visible ? stil.gerichtet(zeile.modelData.reich || zeile.modelData.text, zeile.rtl) : ""
        textFormat: zeile.modelData.reich ? Text.StyledText : Text.PlainText
        wrapMode: Text.Wrap
        horizontalAlignment: Text.AlignHCenter
        color: zeile.vorn || zeile.gross ? "black" : stil.grau
        font.family: zeile.rtl ? stil.persisch : stil.schrift(zeile.modelData.text, stil.lese)
        font.pixelSize: zeile.vorn ? (zeile.gross ? (zeile.rtl ? 56 : 52) : (zeile.rtl ? 34 : 36))
                                   : (zeile.gross ? (zeile.rtl ? 46 : 44) : (zeile.rtl ? 32 : 34))
        lineHeight: zeile.rtl ? 1.0 : 1.1
    }
}
