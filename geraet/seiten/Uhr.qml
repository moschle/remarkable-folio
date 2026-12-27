import QtQuick

// Kleine Uhr in der Kopfzeile des Geräts. Zeichnet einmal in der Minute nur sich selbst neu und wartet, solange getippt wird.
Text {
    id: uhr
    property bool wach: true
    readonly property bool laeuft: wach && visible
    function stelle() {
        const d = new Date()
        text = d.getHours() + ":" + (d.getMinutes() < 10 ? "0" : "") + d.getMinutes()
        takt.interval = 60200 - d.getTime() % 60000
        takt.restart()
    }
    function getippt() {
        for (let p = uhr.parent; p; p = p.parent) if (p.folioTaste !== undefined) return p.folioTaste
        return 0
    }
    onLaeuftChanged: if (laeuft) stelle(); else takt.stop()
    Component.onCompleted: if (laeuft) stelle()
    Timer {
        id: takt
        objectName: "takt"
        onTriggered: {
            if (Math.abs(Date.now() - uhr.getippt()) > 4000) return uhr.stelle()
            interval = 3000
            restart()
        }
    }
    width: 120                            // feste Breite: 9:59 und 10:00 zeichnen dieselbe Fläche
    horizontalAlignment: Text.AlignHCenter
    textFormat: Text.PlainText
    font.family: "reMarkable Sans"
    font.pixelSize: 30
}
