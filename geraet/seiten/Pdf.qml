import QtQuick

// Texte vom Gerät als gesetztes PDF. Oben der Stil, darunter die Texte; das PDF landet neben dem Text.
FocusScope {
    id: pdf
    required property Stil stil
    required property Netz netz
    property bool aktiv: false
    signal schliessen()

    readonly property var stile: [{ w: "Aufsatz", n: "aufsatz" }, { w: "Brief", n: "brief" }, { w: "Normseite", n: "normseite" }, { w: "Korrektur", n: "korrektur" }]
    property string gewaehlt: "aufsatz"
    property var texte: []
    property string lage: ""
    property string satz: ""
    property int sel: 0
    property var stand: ({})              // id + Stil -> "laeuft" | "fertig"

    readonly property var treffer: {
        const w = suchzeile.text.toLowerCase().split(/\s+/).filter(function(x) { return x !== "" })
        return texte.filter(function(d) {
            const t = (d.name + " " + d.ordner).toLowerCase()
            return w.every(function(x) { return t.indexOf(x) >= 0 })
        })
    }
    readonly property int reihen: Math.max(1, Math.floor((height - stil.kopf - 88 - stil.fuss) / 104))
    readonly property int seiten: Math.max(1, Math.ceil(treffer.length / reihen))
    readonly property int seite: Math.floor(sel / reihen)
    onTrefferChanged: sel = Math.max(0, Math.min(sel, treffer.length - 1))

    onAktivChanged: if (aktiv) lade()
    Component.onCompleted: if (aktiv) lade()

    function lade() {
        stand = ({})                      // der Text kann seither anders sein
        if (!texte.length) lage = "wartet"
        netz.hole("/dokumente?pdf=1", function(s, o) {
            if (!pdf) return
            if (s === 200 && o) { pdf.texte = o.filter(function(d) { return d.art === "text" }); pdf.lage = "" }
            else if (s !== 0) pdf.lage = "fehler"
        })
    }
    function merke(k, wert) { const s = Object.assign({}, stand); if (wert) s[k] = wert; else delete s[k]; stand = s }
    function setze(i) {
        const d = treffer[i]
        if (!d) return
        sel = i
        const k = d.id + gewaehlt
        if (stand[k]) return
        merke(k, "laeuft")
        lage = ""
        satz = ""
        netz.sende("/satz", { id: d.id, stil: gewaehlt }, function(s, o) {
            if (!pdf) return
            if (s === 200 && o) {
                if (pdf.netz.importeur) pdf.netz.importeur(o.datei, o.ordner || "")
                pdf.satz = o.hinweis || ""
                pdf.lage = o.hinweis ? "fehler" : ""
                pdf.merke(k, "fertig")
            } else {
                pdf.merke(k, "")
                pdf.lage = s === 0 || s === 503 ? "netz" : "fehler"
                pdf.satz = o && o.fehler ? o.fehler : ""
            }
        }, 180000)
    }
    function waehle(i) { sel = Math.max(0, Math.min(treffer.length - 1, i)) }
    function blaettere(n) { const z = (seite + n) * reihen; if (z >= 0 && z < treffer.length) sel = z }
    function wechsle(n) {
        const i = stile.findIndex(function(s) { return s.n === gewaehlt })
        gewaehlt = stile[(i + n + stile.length) % stile.length].n
    }
    function lenke(ev) {
        switch (ev.key) {
        case Qt.Key_Down: waehle(sel + 1); return true
        case Qt.Key_Up: waehle(sel - 1); return true
        case Qt.Key_Tab: wechsle(1); return true
        case Qt.Key_Backtab: wechsle(-1); return true
        case Qt.Key_Right: case Qt.Key_PageDown: blaettere(1); return true
        case Qt.Key_Left: case Qt.Key_PageUp: blaettere(-1); return true
        }
        return false
    }
    function leere() { if (suchzeile.leer) return schliessen(); suchzeile.text = ""; pdf.forceActiveFocus() }

    Keys.onPressed: function(ev) {
        const k = stil.taste(ev)
        ev.accepted = true
        if (k === Qt.Key_Return || k === Qt.Key_Enter) setze(sel)
        else if (k === Qt.Key_Escape) leere()
        else if (ev.key === Qt.Key_F && stil.strg(ev)) suchzeile.fasse()
        else ev.accepted = lenke(ev) || suchzeile.nimm(ev)
    }

    Kopf {
        stil: pdf.stil
        reiter: pdf.stile
        reiterAn: pdf.gewaehlt
        onReiterGetippt: function(n) { pdf.gewaehlt = n }
        eingabe: suchzeile.fasse
        neben: pdf.width > 1500 ? pdf.satz : ""
        lage: pdf.lage
        taten: [{ s: "chevron_left", n: "vor", aus: pdf.seite <= 0 }, { s: "chevron_right", n: "nach", aus: pdf.seite >= pdf.seiten - 1 }]
        onTat: function(n) { pdf.blaettere(n === "vor" ? -1 : 1) }
    }
    Suchzeile {
        id: suchzeile
        stil: pdf.stil
        lenke: pdf.lenke
        onLos: pdf.setze(pdf.sel)
        onZu: pdf.leere()
    }
    Repeater {
        model: pdf.treffer.slice(pdf.seite * pdf.reihen, (pdf.seite + 1) * pdf.reihen)
        Item {
            id: zeile
            required property var modelData
            required property int index
            readonly property int nr: pdf.seite * pdf.reihen + index
            readonly property string wie: pdf.stand[modelData.id + pdf.gewaehlt] || ""
            y: stil.kopf + 88 + index * 104
            width: pdf.width
            height: 104
            Rectangle { visible: pdf.sel === zeile.nr; x: stil.rand - 28; y: 20; width: 6; height: parent.height - 40; color: "black" }
            Text {
                x: stil.rand
                width: neben.x - x - 24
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
                id: neben
                x: parent.width - stil.rand - 72 - width
                width: 380
                anchors.verticalCenter: parent.verticalCenter
                horizontalAlignment: Text.AlignRight
                text: (zeile.modelData.ordner ? zeile.modelData.ordner + "  ·  " : "") + stil.wann(zeile.modelData.geaendert || "")
                textFormat: Text.PlainText
                elide: Text.ElideRight
                maximumLineCount: 1
                color: stil.grau
                font.family: stil.sans
                font.pixelSize: stil.klein
            }
            Image {
                anchors.right: parent.right
                anchors.rightMargin: stil.rand
                anchors.verticalCenter: parent.verticalCenter
                source: "qrc:/ark/icons/" + (zeile.wie === "fertig" ? "checkmark" : zeile.wie ? "clock" : "file_pdf")
                sourceSize.width: 40; sourceSize.height: 40
            }
            Rectangle { x: stil.rand; y: parent.height - 2; width: parent.width - 2 * stil.rand; height: stil.linie; color: stil.grau }
            MouseArea { anchors.fill: parent; onClicked: pdf.setze(zeile.nr) }
        }
    }
    Zustand {
        stil: pdf.stil
        y: stil.kopf
        width: parent.width
        height: parent.height - stil.kopf
        lage: pdf.treffer.length || pdf.lage === "wartet" ? "" : pdf.lage === "fehler" ? "fehler" : "nichts"
    }
    // Hochkant ist neben den vier Stilen kein Platz: der Satz steht dann unten
    Text {
        x: stil.rand
        width: parent.width - 2 * stil.rand - 140
        y: parent.height - stil.fuss
        height: stil.fuss
        verticalAlignment: Text.AlignVCenter
        visible: pdf.width <= 1500
        text: pdf.satz
        textFormat: Text.PlainText
        elide: Text.ElideRight
        color: stil.grau
        font.family: stil.sans; font.pixelSize: stil.klein
    }
    Text {
        anchors.right: parent.right
        anchors.rightMargin: stil.rand
        y: parent.height - stil.fuss
        height: stil.fuss
        verticalAlignment: Text.AlignVCenter
        visible: pdf.seiten > 1
        text: (pdf.seite + 1) + " / " + pdf.seiten
        color: stil.grau
        font.family: stil.sans; font.pixelSize: stil.klein
    }
}
