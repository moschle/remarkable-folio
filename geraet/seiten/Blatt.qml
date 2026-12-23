import QtQuick

// Blättern statt Scrollen: zeigt eine Spalte seitenweise, Umbruch nur zwischen Zeilen.
// Kinder mit "zh" (feste Zeilenhöhe) dürfen zwischen Zeilen getrennt werden, alle anderen bleiben ganz.
Item {
    id: blatt
    default property alias inhalt: spalte.data
    property alias abstand: spalte.spacing
    property int seite: 0
    property var anfaenge: [0]
    property var enden: [0]
    readonly property int seiten: anfaenge.length
    property bool amEnde: false       // nach neuem Inhalt auf der letzten Seite bleiben
    clip: true

    onHeightChanged: ordne()
    onWidthChanged: ordne()

    property bool haftet: false       // Gespräch: wer wieder auf der letzten Seite steht, bleibt bei neuem Inhalt am Ende
    function vor() { if (seite < seiten - 1) { seite++; if (haftet && seite === seiten - 1) amEnde = true; return true } return false }
    // Wer zurückblättert, bleibt dort, auch wenn sich danach die Höhe ändert (Tastatur, zweite Zeile im Feld)
    function zurueck() { if (seite > 0) { amEnde = false; seite--; return true } return false }

    function ordne() {
        const h = height
        if (h <= 0) return
        const a = [0], e = []
        let start = 0, unten = 0
        const k = spalte.children
        for (let i = 0; i < k.length; i++) {
            const c = k[i]
            if (!c.visible || c.height <= 0 || c.width <= 0) continue
            const zh = c.zh || 0
            const n = zh > 0 ? Math.max(1, Math.round(c.height / zh)) : 1
            const hh = zh > 0 ? zh : c.height
            for (let j = 0; j < n; j++) {
                const oben = c.y + j * hh
                if (oben + hh - start > h && oben > start) { e.push(unten); a.push(oben); start = oben }
                unten = oben + hh
            }
        }
        e.push(unten)
        anfaenge = a
        enden = e
        if (amEnde || seite > a.length - 1) seite = a.length - 1
    }

    Column {
        id: spalte
        width: parent.width
        y: -blatt.anfaenge[Math.min(blatt.seite, blatt.seiten - 1)]
        onPositioningComplete: blatt.ordne()
    }
    Rectangle {
        // deckt die angeschnittene Zeile der nächsten Seite ab
        readonly property int i: Math.min(blatt.seite, blatt.seiten - 1)
        y: blatt.enden[i] - blatt.anfaenge[i]
        width: parent.width
        height: Math.max(0, parent.height - y)
        color: "white"
    }
}
