import QtQuick

// Symbolknopf, Tippfläche 88 px wie IconButton im Original
Item {
    id: knopf
    property string symbol
    property int mass: 48
    property string zusatz                // ein Wort unter dem Symbol, wo zwei gleiche nebeneinanderstehen
    property bool kreis: false
    property bool gewaehlt: false
    signal getippt()
    width: 88
    height: 88
    opacity: enabled ? 1 : 0.35

    Rectangle {
        visible: knopf.kreis
        anchors.centerIn: parent
        width: 80; height: 80; radius: 40
        color: "white"
        border.color: "black"
        border.width: knopf.gewaehlt ? 5 : 2
    }
    Image {
        anchors.centerIn: parent
        source: knopf.symbol ? "qrc:/ark/icons/" + knopf.symbol : ""
        sourceSize.width: knopf.mass
        sourceSize.height: knopf.mass
    }
    Text {
        visible: knopf.zusatz !== ""
        anchors.horizontalCenter: parent.horizontalCenter
        y: 62
        text: knopf.zusatz
        font.family: "reMarkable Sans"
        font.pixelSize: 22
    }
    Rectangle {
        visible: knopf.gewaehlt && !knopf.kreis
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        width: 48; height: 4
        color: "black"
    }
    MouseArea { anchors.fill: parent; onClicked: knopf.getippt() }
}
