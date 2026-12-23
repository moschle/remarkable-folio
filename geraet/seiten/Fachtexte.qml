import QtQuick

// Die Originale auf dem Heimserver. Tippen sucht, Enter lädt in die Bibliothek.
FocusScope {
    id: ft
    required property Stil stil
    required property Netz netz
    property bool aktiv: false
    signal schliessen()

    property var texte: []
    property string bild: ""
    property bool hat: false
    property string lage: ""
    property string satz: ""
    readonly property alias suche: suchzeile.text
    property int sel: 0
    property var da: ({})                 // Name in der Bibliothek -> true
    property var laeuft: ({})             // id -> true
    property int takt: 0                  // Zähler, damit Bindungen auf da und laeuft neu rechnen

    readonly property var treffer: {
        const w = schlicht(suche).split(" ").filter(function(x) { return x !== "" })
        return texte.filter(function(t) {
            const s = schlicht(t.titel + " " + t.gruppe)
            return w.every(function(x) { return s.indexOf(x) >= 0 })
        })
    }
    readonly property int reihen: Math.max(1, Math.floor((height - stil.kopf - 88 - stil.fuss) / 112))
    readonly property int seiten: Math.max(1, Math.ceil(treffer.length / reihen))
    readonly property int seite: Math.floor(sel / reihen)

    onAktivChanged: if (aktiv) lade()
    Component.onCompleted: if (aktiv) lade()
    onSucheChanged: sel = 0

    function schlicht(s) { return (s || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "") }
    // Wie dateiname() im Boten: unter diesem Namen steht der Text in der Bibliothek
    function name(t) {
        const n = t.titel.replace(/[\/\\:%?#\x00-\x1f]/g, " ").replace(/\s+/g, " ").replace(/^[. ]+|[. ]+$/g, "")
        return Array.from(n).slice(0, 80).join("")
    }
    function lade() {
        if (!hat) lage = "laden"
        netz.hole("/fachtexte/geladen", function(s, o) {
            if (s !== 200 || !o) return
            const d = {}
            for (const n of o) d[n] = true
            da = d
            takt++
        })
        netz.lade("fachtexte", bild, function(o, b) {
            bild = b
            texte = o.texte || []
            hat = true
            if (sel >= treffer.length) sel = 0
        }, function(l, s) {
            lage = l === "" && texte.length === 0 ? "leer" : l
            satz = s
        })
    }
    function hole(i) {
        const t = treffer[i]
        if (!t) return
        sel = i
        if (da[name(t)] || laeuft[t.id]) return
        laeuft[t.id] = true
        takt++
        lage = ""
        netz.sende("/fachtexte/laden", { id: t.id, titel: t.titel }, function(s, o) {
            delete laeuft[t.id]
            if (s === 200 && o) {
                if (netz.importeur) netz.importeur(o.datei, o.ordner || "")
                da[name(t)] = true
            } else {
                lage = s === 0 || s === 503 ? "netz" : "fehler"
                satz = o && o.fehler ? o.fehler : ""
            }
            takt++
        }, 180000)
    }
    function waehle(i) { sel = Math.max(0, Math.min(treffer.length - 1, i)) }

    function lenke(ev) {
        switch (ev.key) {
        case Qt.Key_Down: case Qt.Key_Tab: waehle(sel + 1); return true
        case Qt.Key_Up: case Qt.Key_Backtab: waehle(sel - 1); return true
        case Qt.Key_Right: case Qt.Key_PageDown: waehle((seite + 1) * reihen < treffer.length ? (seite + 1) * reihen : sel); return true
        case Qt.Key_Left: case Qt.Key_PageUp: waehle((seite - 1) * reihen); return true
        }
        return false
    }
    function leere() { if (suche === "") return schliessen(); suchzeile.text = ""; ft.forceActiveFocus() }

    Keys.onPressed: function(ev) {
        const k = stil.taste(ev)
        ev.accepted = true
        if (k === Qt.Key_Return || k === Qt.Key_Enter) hole(sel)
        else if (k === Qt.Key_Escape) leere()
        else if (ev.key === Qt.Key_F && stil.strg(ev)) suchzeile.fasse()
        else ev.accepted = lenke(ev) || suchzeile.nimm(ev)
    }

    Kopf {
        stil: ft.stil
        titel: "Fachtexte"
        eingabe: suchzeile.fasse
        neben: ft.lage === "fehler" && ft.hat ? ft.satz : ""
        lage: ft.lage === "laden" ? "wartet" : ft.lage === "netz" ? "netz" : ft.lage === "fehler" && ft.hat ? "fehler" : ""
        taten: [{ s: "chevron_left", n: "vor", aus: ft.seite <= 0 }, { s: "chevron_right", n: "nach", aus: ft.seite >= ft.seiten - 1 }]
        onTat: function(n) {
            ft.waehle((ft.seite + (n === "vor" ? -1 : 1)) * ft.reihen)
        }
    }
    Suchzeile {
        id: suchzeile
        stil: ft.stil
        lenke: ft.lenke
        onLos: ft.hole(ft.sel)
        onZu: ft.leere()
    }
    Repeater {
        model: ft.treffer.slice(ft.seite * ft.reihen, (ft.seite + 1) * ft.reihen)
        Item {
            id: zeile
            required property var modelData
            required property int index
            readonly property int nr: ft.seite * ft.reihen + index
            readonly property bool fertig: ft.takt >= 0 && !!ft.da[ft.name(modelData)]
            y: stil.kopf + 88 + index * 112
            width: ft.width
            height: 112
            Rectangle { visible: ft.sel === zeile.nr; x: stil.rand - 28; y: 22; width: 6; height: parent.height - 44; color: "black" }
            Text {
                x: stil.rand
                y: 16
                width: parent.width - 2 * stil.rand - 100
                text: zeile.modelData.titel
                textFormat: Text.PlainText
                elide: Text.ElideRight
                maximumLineCount: 1
                horizontalAlignment: Text.AlignLeft
                font.family: stil.schrift(text, stil.sans)
                font.pixelSize: 32
                font.weight: zeile.modelData.stand === "läuft" ? Font.Bold : Font.Normal
            }
            Text {
                x: stil.rand
                y: 62
                width: parent.width - 2 * stil.rand - 100
                text: [zeile.modelData.gruppe, (zeile.modelData.groesse / 1048576).toFixed(1).replace(".", ",") + " MB", zeile.modelData.stand === "gelesen" ? "gelesen" : ""].filter(function(x) { return x }).join("  ·  ")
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
                source: "qrc:/ark/icons/" + (zeile.fertig ? "checkmark" : ft.takt >= 0 && ft.laeuft[zeile.modelData.id] ? "clock" : "cloud_download")
                sourceSize.width: 40; sourceSize.height: 40
            }
            Rectangle { x: stil.rand; y: parent.height - 2; width: parent.width - 2 * stil.rand; height: stil.linie; color: stil.grau }
            MouseArea { anchors.fill: parent; onClicked: ft.hole(zeile.nr) }
        }
    }
    Zustand {
        stil: ft.stil
        y: stil.kopf
        width: parent.width
        height: parent.height - stil.kopf
        lage: ft.texte.length > 0 ? (ft.treffer.length ? "" : "nichts") : ft.lage === "laden" ? "" : ft.lage
        satz: lage === "nichts" ? "Kein Text" : ft.lage === "leer" ? "" : ft.satz
    }
    Text {
        anchors.right: parent.right
        anchors.rightMargin: stil.rand
        y: parent.height - stil.fuss
        height: stil.fuss
        verticalAlignment: Text.AlignVCenter
        visible: ft.seiten > 1
        text: (ft.seite + 1) + " / " + ft.seiten
        color: stil.grau
        font.family: stil.sans; font.pixelSize: stil.klein
    }
}
