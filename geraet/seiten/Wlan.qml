import QtQuick

// Anmeldeseite eines öffentlichen WLANs (Bahn, Bibliothek), vom Boten in Texte, Felder und Knöpfe zerlegt
FocusScope {
    id: wl
    required property Stil stil
    required property var netz
    property bool aktiv: false
    signal schliessen()

    property string lage: "laden"         // "", "laden", "netz", "fehler", "leer" (verbunden)
    property string satz
    property string name
    property var teile: []
    property var werte: ({})
    property int stelle: -1               // Teil mit dem Tastaturfokus
    property int stand: 0                 // zählt Änderungen an werte
    property int lauf: 0

    onAktivChanged: if (aktiv && (!teile.length || lage !== "")) lade()   // Getipptes überlebt Seitenleiste und Schlaf
    Component.onCompleted: if (aktiv) lade()

    function lade() {
        const n = ++lauf
        teile = []; satz = ""; lage = "laden"
        netz.hole("/wlan/seite", function(s, o) { if (n === lauf) nimm(s, o) }, 35000)
    }
    function nimm(s, o) {
        if (s !== 200 || !o) {
            if (teile.length) { satz = o && o.fehler ? o.fehler : "Keine Antwort."; lage = ""; return }
            lage = "fehler"
            satz = (o && o.fehler ? o.fehler : "Keine Antwort.") + " Der Hotspot vom Telefon geht."
            return
        }
        name = o.name || ""
        satz = ""
        werte = {}
        const t = o.stand === "anmelden" && o.teile ? o.teile : []
        for (const e of t) if (e.art === "haken") werte[e.id] = e.an ? "1" : ""; else if (e.art === "feld" || e.art === "wahl") werte[e.id] = e.wert || ""
        teile = []                        // dieselbe Seite noch einmal: Felder und Haken trotzdem neu aufbauen
        teile = t
        stand++
        rolle.contentY = 0
        lage = o.stand === "offen" ? "leer" : o.stand === "aus" ? "netz" : t.length ? "" : "fehler"
        if (lage === "leer") satz = "Verbunden"
        stelle = -1
        for (let i = 0; i < t.length && stelle < 0; i++) if (t[i].art === "feld") stelle = i
        for (let i = 0; i < t.length && stelle < 0; i++) if (t[i].art === "knopf") stelle = i
        richte()
    }
    function tu(i) {
        if (lage === "laden" || !teile[i]) return
        const n = ++lauf, w = {}
        for (const k in werte) w[k] = werte[k]
        satz = ""; lage = "laden"
        netz.sende("/wlan/tat", { id: teile[i].id, werte: w }, function(s, o) { if (n === lauf) nimm(s, o) }, 45000)
    }
    function setze(id, w) { werte[id] = w; stand++ }
    function weiter(d) {
        const m = teile.length
        for (let k = 1, i = stelle; k <= m; k++) {
            i = (i + d + m) % m
            if (teile[i].art !== "text") { stelle = i; break }
        }
        richte()
    }
    function richte() {
        const z = zeilen.itemAt(stelle)
        if (z && z.eingabe) z.eingabe.forceActiveFocus(); else ohneFeld.forceActiveFocus()
        if (!z) return
        if (z.y < rolle.contentY || z.y + z.height > rolle.contentY + rolle.height)
            rolle.contentY = Math.max(0, Math.min(z.y - 40, rolle.contentHeight - rolle.height))
    }
    // Enter: Knopf und Verweis auslösen, Haken und Wahl umschalten, im Feld zum nächsten Feld oder abschicken
    function enter() {
        const e = teile[stelle]
        if (!e) return
        if (e.art === "knopf" || e.art === "link") tu(stelle)
        else if (e.art === "haken") setze(e.id, werte[e.id] ? "" : "1")
        else if (e.art === "wahl") setze(e.id, "" + ((+werte[e.id] + 1) % e.auswahl.length))
        else for (let i = stelle + 1; i < teile.length; i++) {
            if (teile[i].art === "feld" || teile[i].art === "haken" && !werte[teile[i].id]) { stelle = i; richte(); return }
            if (teile[i].art === "knopf") { tu(i); return }
        }
    }
    function rolleUm(d) { rolle.contentY = Math.max(0, Math.min(rolle.contentY + d * (rolle.height - 80), Math.max(0, rolle.contentHeight - rolle.height))) }

    Keys.onPressed: function(ev) {
        const k = stil.taste(ev)
        ev.accepted = true
        if (k === Qt.Key_Escape) schliessen()
        else if (k === Qt.Key_Tab || k === Qt.Key_Down) weiter(1)
        else if (k === Qt.Key_Backtab || k === Qt.Key_Up) weiter(-1)
        else if (k === Qt.Key_PageDown) rolleUm(1)
        else if (k === Qt.Key_PageUp) rolleUm(-1)
        else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Space) enter()
        else ev.accepted = false
    }

    Item { id: ohneFeld; focus: true }    // hält die Tasten, solange kein Eingabefeld dran ist

    Kopf {
        id: kopf
        stil: wl.stil
        titel: wl.name || "WLAN"
        lage: wl.satz !== "" && wl.lage === "" ? "fehler" : wl.lage === "laden" && wl.teile.length ? "wartet" : ""
        neben: wl.lage === "" ? wl.satz : ""
        eingabe: wl.teile.some(function(t) { return t.art === "feld" }) ? function() {
            if (!wl.teile[wl.stelle] || wl.teile[wl.stelle].art !== "feld") wl.stelle = wl.teile.findIndex(function(t) { return t.art === "feld" })
            wl.richte()
        } : null
        taten: [{ s: "rotate", n: "neu", aus: wl.lage === "laden" }]
        onTat: wl.lade()
    }
    Zustand {
        anchors { left: parent.left; right: parent.right; top: kopf.bottom; bottom: parent.bottom }
        stil: wl.stil
        lage: wl.lage === "laden" && wl.teile.length ? "" : wl.lage
        satz: wl.satz
    }
    Flickable {
        id: rolle
        anchors { left: parent.left; right: parent.right; top: kopf.bottom; bottom: parent.bottom }
        visible: wl.teile.length > 0 && wl.lage !== "leer" && wl.lage !== "netz"
        clip: true
        contentHeight: spalte.height + 80
        boundsBehavior: Flickable.StopAtBounds
        flickDeceleration: 100000
        Column {
            id: spalte
            x: stil.rand
            y: 40
            width: Math.min(rolle.width - 2 * stil.rand, 1200)
            spacing: 28
            Repeater {
                id: zeilen
                model: wl.teile
                delegate: Item {
                    id: zeile
                    required property var modelData
                    required property int index
                    readonly property string art: modelData.art
                    readonly property bool dran: wl.stelle === index
                    readonly property string wert: { wl.stand; return wl.werte[modelData.id] || "" }
                    property alias eingabe: feldLader.item
                    width: spalte.width
                    height: art === "feld" ? 126 : art === "knopf" ? 88 : art === "wahl" ? wahl.height : Math.max(art === "text" ? 0 : 88, wort.height)

                    Text {
                        id: wort
                        visible: zeile.art === "text" || zeile.art === "link" || zeile.art === "haken"
                        x: zeile.art === "haken" ? 68 : 0
                        width: parent.width - x
                        y: zeile.art === "text" ? 0 : Math.round((parent.height - height) / 2)
                        text: visible ? zeile.modelData.text : ""
                        textFormat: Text.PlainText
                        wrapMode: Text.Wrap
                        lineHeight: 1.25
                        font.family: stil.schrift(text, stil.sans)
                        font.pixelSize: stil.text
                        font.underline: zeile.art === "link"
                        font.weight: zeile.art === "link" && zeile.dran ? Font.Bold : Font.Normal
                    }
                    Rectangle {
                        visible: zeile.art === "haken"
                        anchors.verticalCenter: parent.verticalCenter
                        width: 44; height: 44
                        border { color: "black"; width: zeile.dran ? 5 : 2 }
                        Image {
                            visible: zeile.wert !== ""
                            anchors.centerIn: parent
                            source: "qrc:/ark/icons/checkmark"
                            sourceSize.width: 36; sourceSize.height: 36
                        }
                    }
                    Rectangle {
                        visible: zeile.art === "knopf"
                        width: Math.min(parent.width, Math.max(240, aufschrift.implicitWidth + 80)); height: 88
                        border { color: "black"; width: zeile.dran ? 6 : 2 }
                        Text {
                            id: aufschrift
                            anchors.centerIn: parent
                            width: Math.min(implicitWidth, zeile.width - 80)
                            text: zeile.art === "knopf" ? zeile.modelData.text : ""
                            textFormat: Text.PlainText
                            elide: Text.ElideRight
                            font.family: stil.schrift(text, stil.sans); font.pixelSize: stil.text
                        }
                    }
                    Column {
                        id: wahl
                        visible: zeile.art === "wahl"
                        spacing: 8
                        Text {
                            visible: text !== ""
                            text: zeile.art === "wahl" ? zeile.modelData.text : ""
                            textFormat: Text.PlainText
                            color: stil.grau
                            font.family: stil.sans; font.pixelSize: stil.klein
                        }
                        Repeater {
                            model: zeile.art === "wahl" ? zeile.modelData.auswahl : []
                            Item {
                                id: moeglich
                                required property string modelData
                                required property int index
                                width: zeile.width; height: 88
                                Rectangle {
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: 44; height: 44; radius: 22
                                    border { color: "black"; width: zeile.dran ? 5 : 2 }
                                    Rectangle { visible: zeile.wert === "" + moeglich.index; anchors.centerIn: parent; width: 20; height: 20; radius: 10; color: "black" }
                                }
                                Text {
                                    x: 68; width: parent.width - x
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: moeglich.modelData
                                    textFormat: Text.PlainText
                                    elide: Text.ElideRight
                                    font.family: stil.schrift(text, stil.sans); font.pixelSize: stil.text
                                }
                                MouseArea { anchors.fill: parent; onClicked: { wl.stelle = zeile.index; wl.setze(zeile.modelData.id, "" + moeglich.index); wl.richte() } }
                            }
                        }
                    }
                    Text {
                        visible: zeile.art === "feld"
                        text: visible ? zeile.modelData.text : ""
                        textFormat: Text.PlainText
                        color: stil.grau
                        width: parent.width; elide: Text.ElideRight
                        font.family: stil.sans; font.pixelSize: stil.klein
                    }
                    MouseArea {
                        anchors.fill: parent
                        enabled: zeile.art !== "text" && zeile.art !== "wahl"
                        onClicked: { wl.stelle = zeile.index; wl.richte(); if (zeile.art !== "feld") wl.enter() }
                    }
                    Loader {
                        id: feldLader
                        active: zeile.art === "feld"
                        y: 38
                        width: Math.min(parent.width, 800); height: 88
                        sourceComponent: TextInput {
                            verticalAlignment: TextInput.AlignVCenter
                            clip: true
                            echoMode: zeile.modelData.geheim ? TextInput.Password : TextInput.Normal
                            font.family: stil.sans; font.pixelSize: 32
                            cursorDelegate: Rectangle { width: 2; color: "black"; visible: parent.activeFocus }
                            Component.onCompleted: text = zeile.modelData.wert || ""
                            onTextEdited: { wl.werte[zeile.modelData.id] = text; art.tippt() }
                            onActiveFocusChanged: if (activeFocus) wl.stelle = zeile.index
                            Zeichenart { id: art; anchors.fill: parent; ziel: parent }
                            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: parent.activeFocus ? 4 : 2; color: "black" }
                            Keys.onPressed: function(ev) {
                                const k = stil.taste(ev)
                                if (k === Qt.Key_Return || k === Qt.Key_Enter) { wl.enter(); ev.accepted = true }
                            }
                        }
                    }
                }
            }
        }
    }
}
