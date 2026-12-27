import QtQuick

// Auswahl der Anhänge: Texte (als PDF oder Word) und PDFs vom Gerät, mehrere zugleich. Tippen sucht.
FocusScope {
    id: wahl
    required property Stil stil
    required property Netz netz
    property var gewaehlt: []
    property var alle: []
    property int sel: 0
    property string lage: "wartet"
    signal fertig(var liste)
    property var vorher: []

    readonly property int hoechstens: 18 * 1048576
    readonly property int je: Math.max(1, Math.floor((height - stil.kopf - 88 - stil.fuss) / 104))
    readonly property int seite: Math.floor(sel / je)
    readonly property int seiten: Math.max(1, Math.ceil(treffer.length / je))
    readonly property var treffer: {
        const w = suche.text.toLowerCase().split(/\s+/).filter(function(x) { return x !== "" })
        return w.length ? alle.filter(function(d) {
            const t = (d.name + " " + d.ordner).toLowerCase()
            return w.every(function(x) { return t.indexOf(x) >= 0 })
        }) : alle
    }
    readonly property real summe: gewaehlt.reduce(function(s, a) { return s + (a.groesse || 0) }, 0)
    onTrefferChanged: sel = 0

    Component.onCompleted: { vorher = gewaehlt; lade() }
    function lade() {
        lage = "wartet"
        netz.hole("/dokumente?pdf=1", function(s, o) {
            if (!wahl) return
            if (s === 200 && o) { wahl.alle = o; wahl.lage = "" }
            else wahl.lage = "fehler"
        })
    }
    Connections {
        target: wahl.netz
        function onAktivChanged() { if (wahl.netz.aktiv && wahl.lage !== "") wahl.lade() }
    }

    function mb(n) { return n >= 1048576 ? (n / 1048576).toFixed(1).replace(".", ",") + " MB" : Math.max(1, Math.round(n / 1024)) + " kB" }
    function stelle(id) { return gewaehlt.findIndex(function(a) { return a.id === id }) }
    function geh(n) { sel = Math.max(0, Math.min(treffer.length - 1, sel + n)) }
    function schalte(i) {
        const d = treffer[i]
        if (!d) return
        sel = i
        gewaehlt = stelle(d.id) >= 0 ? gewaehlt.filter(function(a) { return a.id !== d.id })
                                     : gewaehlt.concat([{ id: d.id, name: d.name, art: d.art, als: "pdf", groesse: d.groesse || 0 }])
    }
    // Texte: PDF oder Word
    function wechsle(i) {
        const d = treffer[i]
        if (!d || d.art !== "text") return
        if (stelle(d.id) < 0) schalte(i)
        sel = i
        gewaehlt = gewaehlt.map(function(a) { return a.id === d.id ? Object.assign({}, a, { als: a.als === "pdf" ? "docx" : "pdf" }) : a })
    }

    Rectangle { anchors.fill: parent; color: "white" }
    MouseArea { anchors.fill: parent }
    Kopf {
        stil: wahl.stil
        symbol: "page_add"
        eingabe: function() { suche.forceActiveFocus() }
        titel: wahl.gewaehlt.length ? wahl.gewaehlt.length + " gewählt" : "Anhänge"
        neben: wahl.summe > 0 ? wahl.mb(wahl.summe) + (wahl.summe > wahl.hoechstens ? " / 18 MB" : "") : ""
        lage: wahl.summe > wahl.hoechstens ? "fehler" : wahl.lage
        taten: [{ s: "arrow_left", n: "zu" }, { s: "chevron_left", n: "vor", aus: wahl.seite === 0 }, { s: "chevron_right", n: "nach", aus: wahl.seite >= wahl.seiten - 1 }, { s: "checkmark", n: "fertig" }]
        onTat: function(n) {
            if (n === "vor") wahl.geh(-wahl.je)
            else if (n === "nach") wahl.geh(wahl.je)
            else wahl.fertig(n === "zu" ? wahl.vorher : wahl.gewaehlt)
        }
    }
    Item {
        x: stil.rand
        y: stil.kopf
        width: parent.width - 2 * stil.rand
        height: 88
        Image { anchors.verticalCenter: parent.verticalCenter; source: "qrc:/ark/icons/lens"; sourceSize.width: 40; sourceSize.height: 40 }
        Zeichenart { id: art; anchors.fill: parent; ziel: suche }
        TextInput {
            id: suche
            focus: true
            x: 64
            width: parent.width - x
            height: parent.height
            clip: true
            verticalAlignment: TextInput.AlignVCenter
            font.family: stil.schrift(text, stil.sans)
            font.pixelSize: 32
            cursorDelegate: Rectangle { width: 2; color: "black" }
            onTextChanged: art.tippt()
            Keys.onPressed: function(ev) {
                ev.accepted = true
                const k = stil.taste(ev)
                if (k === Qt.Key_Escape) wahl.fertig(wahl.vorher)
                else if ((k === Qt.Key_Return || k === Qt.Key_Enter) && stil.strg(ev)) wahl.fertig(wahl.gewaehlt)
                else if (k === Qt.Key_Return || k === Qt.Key_Enter) wahl.schalte(wahl.sel)
                else if (k === Qt.Key_Down || k === Qt.Key_Tab) wahl.geh(1)
                else if (k === Qt.Key_Up || k === Qt.Key_Backtab) wahl.geh(-1)
                else if (k === Qt.Key_PageDown) wahl.geh(wahl.je)
                else if (k === Qt.Key_PageUp) wahl.geh(-wahl.je)
                else if (k === Qt.Key_Left || k === Qt.Key_Right) wahl.wechsle(wahl.sel)
                else ev.accepted = false
            }
        }
        Rectangle { width: parent.width; height: stil.linie; anchors.bottom: parent.bottom; color: stil.grau }
    }
    Zustand {
        stil: wahl.stil
        anchors.fill: parent
        lage: wahl.lage === "fehler" ? "fehler" : wahl.lage === "" && !wahl.treffer.length ? "nichts" : ""
    }
    Item {
        y: stil.kopf + 88
        width: parent.width
        height: wahl.je * 104
        Repeater {
            model: wahl.treffer.slice(wahl.seite * wahl.je, (wahl.seite + 1) * wahl.je)
            Item {
                id: zeile
                required property var modelData
                required property int index
                readonly property int nr: wahl.seite * wahl.je + index
                readonly property var drin: wahl.gewaehlt.find(function(a) { return a.id === modelData.id })
                y: index * 104
                width: parent ? parent.width : 0
                height: 104
                Rectangle { visible: wahl.sel === zeile.nr; x: stil.rand - 28; y: 20; width: 6; height: parent.height - 40; color: "black" }
                MouseArea { anchors.fill: parent; onClicked: wahl.schalte(zeile.nr) }
                Image {
                    x: stil.rand
                    anchors.verticalCenter: parent.verticalCenter
                    source: "qrc:/ark/icons/" + (zeile.drin ? "checkbox_checked" : "checkbox_unchecked")
                    sourceSize.width: 40; sourceSize.height: 40
                }
                Image {
                    x: stil.rand + 64
                    anchors.verticalCenter: parent.verticalCenter
                    source: "qrc:/ark/icons/" + (zeile.modelData.art === "pdf" ? "file_pdf" : "notebook")
                    sourceSize.width: 40; sourceSize.height: 40
                }
                Text {
                    x: stil.rand + 128
                    width: format.x - x - 420
                    anchors.verticalCenter: parent.verticalCenter
                    text: zeile.modelData.name
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    maximumLineCount: 1
                    horizontalAlignment: Text.AlignLeft
                    font.family: stil.schrift(text, stil.sans)
                    font.pixelSize: 32
                }
                Text {
                    x: format.x - width - 24
                    width: 380
                    anchors.verticalCenter: parent.verticalCenter
                    horizontalAlignment: Text.AlignRight
                    elide: Text.ElideRight
                    maximumLineCount: 1
                    text: (zeile.modelData.ordner ? zeile.modelData.ordner + "  ·  " : "") + (zeile.modelData.art === "pdf" ? wahl.mb(zeile.modelData.groesse || 0) : stil.wann(zeile.modelData.geaendert || ""))
                    textFormat: Text.PlainText
                    color: stil.grau
                    font.family: stil.sans
                    font.pixelSize: stil.klein
                }
                Item {
                    id: format
                    x: parent.width - stil.rand - width
                    width: 110
                    height: parent.height
                    Text {
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        visible: !!zeile.drin
                        text: zeile.drin && zeile.drin.als === "docx" ? "Word" : "PDF"
                        font.family: stil.sans
                        font.pixelSize: 28
                        font.underline: zeile.modelData.art === "text"
                    }
                    MouseArea { anchors.fill: parent; enabled: zeile.modelData.art === "text"; onClicked: wahl.wechsle(zeile.nr) }
                }
                Rectangle { x: stil.rand; y: parent.height - 2; width: parent.width - 2 * stil.rand; height: stil.linie; color: stil.grau }
            }
        }
    }
    Text {
        anchors.right: parent.right
        anchors.rightMargin: stil.rand
        y: parent.height - stil.fuss
        height: stil.fuss
        verticalAlignment: Text.AlignVCenter
        visible: wahl.seiten > 1
        text: (wahl.seite + 1) + " / " + wahl.seiten
        color: stil.grau
        font.family: stil.sans; font.pixelSize: stil.klein
    }
}
