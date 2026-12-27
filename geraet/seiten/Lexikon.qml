import QtQuick

// Nachschlagen in Fachlexika: Suche, Artikel, Inhalt mit Quellenangabe
FocusScope {
    id: lx
    required property Stil stil
    required property Netz netz
    required property Persisch persisch
    property bool aktiv: false
    signal schliessen()
    signal frage(var dokument)

    property string ansicht: "suche"      // "suche" | "artikel" | "inhalt"
    property var treffer: []
    property string gesucht: ""           // wozu die Treffer gehören, leer: zuletzt gelesen
    property bool hat: false
    property int sel: 0
    property string lage: ""
    property string satz: ""
    property var gestoert: []             // Quellen, die gerade nicht antworten
    property int lauf: 0                  // nur die jüngste Abfrage zählt
    property var nochmal: null            // Abfrage, die das Verlassen der Seite abgebrochen hat

    property var artikel: null
    property var teile: []                // [{ kapitel, titel, absaetze }], lange Kapitel in Stücken
    property int teil: 0
    property int kap: 0

    readonly property int je: Math.max(1, Math.floor((height - stil.kopf - 88 - stil.fuss - (spicker.visible ? spicker.height : 0)) / 112))
    readonly property int seite: Math.floor(sel / je)
    readonly property int seiten: Math.max(1, Math.ceil(treffer.length / je))

    onAktivChanged: if (aktiv) beginne()
    Component.onCompleted: if (aktiv) beginne()

    function beginne() {
        const f = nochmal
        nochmal = null
        if (f) f()
        else if (!hat) suche("")
    }
    function abgebrochen(s, f) {
        if (s !== 0 || netz.aktiv) return false
        lage = ""
        nochmal = f
        return true
    }
    function suche(w) {
        const nr = ++lauf
        lage = "wartet"
        satz = ""
        gestoert = []
        netz.hole("/z/lexikon?q=" + encodeURIComponent(w), function(s, o) {
            if (nr !== lauf || abgebrochen(s, function() { suche(w) })) return
            if (s === 200 && o) {
                hat = true
                gesucht = w
                treffer = o.treffer || []
                sel = 0
                gestoert = o.fehler || []
                lage = ""
            } else klage(s, o)
        }, 45000)
    }
    function klage(s, o) {
        lage = s === 0 || s === 503 ? "netz" : "fehler"
        satz = o && o.fehler ? o.fehler : ""
    }
    function stuecke(a) {
        const r = []
        a.kapitel.forEach(function(k, i) {
            let t = { kapitel: i, titel: k.titel, absaetze: [] }, n = 0
            for (const x of k.absaetze) {
                if (n > 0 && n + x.text.length > 6000) { r.push(t); t = { kapitel: i, titel: "", absaetze: [] }; n = 0 }
                t.absaetze.push(x)
                n += x.text.length
            }
            r.push(t)
        })
        return r
    }
    function oeffne(i) {
        const t = treffer[i]
        if (!t || lage === "wartet") return
        sel = i
        const nr = ++lauf
        lage = "wartet"
        satz = ""
        const p = "lexikon/artikel?id=" + encodeURIComponent(t.id)
        netz.hole("/z/" + p, function(s, o) {
            if (nr !== lauf || abgebrochen(s, function() { oeffne(i) })) return
            if (s === 200 && o) return zeige(o)
            netz.hole("/vorrat/" + p, function(s2, o2) {      // unterwegs ohne Netz: was schon einmal offen war
                if (nr !== lauf) return
                if (s2 === 200 && o2) zeige(o2)
                else klage(s, o)
            }, 5000)
        }, 45000)
    }
    function zeige(o) {
        lage = ""
        artikel = o
        teile = stuecke(o)
        teil = 0
        blatt.amEnde = false
        blatt.seite = 0
        ansicht = "artikel"
        lx.forceActiveFocus()
    }
    function vor() {
        if (blatt.vor()) { blatt.amEnde = false; return }
        if (teil < teile.length - 1) { blatt.amEnde = false; blatt.seite = 0; teil++ }
    }
    function zurueck() {
        if (blatt.zurueck()) return
        if (teil > 0) { blatt.amEnde = true; teil-- }      // das Blatt ordnet sich neu und bleibt am Ende des Kapitels
    }
    function springe(k) {
        for (let i = 0; i < teile.length; i++) if (teile[i].kapitel === k) { blatt.amEnde = false; blatt.seite = 0; teil = i; break }
        ansicht = "artikel"
    }
    function zumInhalt() { kap = teile[teil].kapitel; ansicht = "inhalt" }
    function zurSuche() {
        ansicht = "suche"
        if (gesucht === "" && feld.text.trim() === "") suche("")   // "zuletzt gelesen" auffrischen
        feld.forceActiveFocus()
    }
    function fragen() { if (artikel) frage({ id: "lexikon:" + artikel.id, name: artikel.titel }) }
    function los() {
        const w = feld.text.trim()
        if (w !== gesucht) suche(w)
        else oeffne(sel)
    }
    function waehle(i) { sel = Math.max(0, Math.min(treffer.length - 1, i)) }

    Keys.onPressed: function(ev) {
        const k = stil.taste(ev)
        ev.accepted = true
        if (ansicht === "suche") {
            if (k === Qt.Key_Escape) { if (feld.text !== "") { feld.text = ""; suche("") } else schliessen() }
            else ev.accepted = false
        } else if (ansicht === "artikel") {
            if (k === Qt.Key_Escape || k === Qt.Key_Backspace) zurSuche()
            else if (k === Qt.Key_Right || k === Qt.Key_Down || k === Qt.Key_Space || k === Qt.Key_PageDown) vor()
            else if (k === Qt.Key_Left || k === Qt.Key_Up || k === Qt.Key_PageUp) zurueck()
            else if (k === Qt.Key_I || k === Qt.Key_Tab) zumInhalt()
            else if (k === Qt.Key_C && !stil.strg(ev)) fragen()
            else ev.accepted = false
        } else {
            const n = artikel.kapitel.length
            if (k === Qt.Key_Escape || k === Qt.Key_Backspace || k === Qt.Key_I || k === Qt.Key_Tab) ansicht = "artikel"
            else if (k === Qt.Key_Down) kap = Math.min(n - 1, kap + 1)
            else if (k === Qt.Key_Up) kap = Math.max(0, kap - 1)
            else if (k === Qt.Key_Right || k === Qt.Key_PageDown) kap = Math.min(n - 1, kap + inhalt.je)
            else if (k === Qt.Key_Left || k === Qt.Key_PageUp) kap = Math.max(0, kap - inhalt.je)
            else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Space) springe(kap)
            else ev.accepted = false
        }
    }

    // ---------------------------------------------------------------- Suche
    Item {
        anchors.fill: parent
        visible: lx.ansicht === "suche"
        Kopf {
            stil: lx.stil
            titel: "Lexikon"
            eingabe: function() { feld.forceActiveFocus() }
            neben: lx.lage === "fehler" ? lx.satz : ""
            lage: lx.lage
            taten: [{ s: "chevron_left", n: "vor", aus: lx.seite <= 0 }, { s: "chevron_right", n: "nach", aus: lx.seite >= lx.seiten - 1 }]
            onTat: function(n) { lx.waehle((lx.seite + (n === "vor" ? -1 : 1)) * lx.je) }
        }
        Item {
            id: zeileOben
            x: stil.rand
            y: stil.kopf
            width: parent.width - 2 * stil.rand
            height: 88
            Image { anchors.verticalCenter: parent.verticalCenter; source: "qrc:/ark/icons/lens"; sourceSize.width: 40; sourceSize.height: 40 }
            Item {
                x: 64
                width: parent.width - x - 276
                height: parent.height
                clip: true
                Zeichenart { id: schnell; anchors.fill: parent; ziel: feld }
                TextInput {
                    id: feld
                    anchors.fill: parent
                    focus: lx.ansicht === "suche"
                    verticalAlignment: TextInput.AlignVCenter
                    font.family: stil.schrift(text, stil.sans)
                    font.pixelSize: 32
                    cursorDelegate: Rectangle { width: 2; color: "black"; visible: feld.activeFocus }
                    onTextChanged: { schnell.tippt(); if (lx.lage === "fehler") lx.lage = "" }
                    Keys.onPressed: function(ev) {
                        const k = lx.stil.taste(ev)
                        ev.accepted = true
                        if (!(lx.stil.strg(ev) && ev.key === Qt.Key_P) && lx.persisch.taste(ev, feld)) return
                        if (k === Qt.Key_Return || k === Qt.Key_Enter) lx.los()
                        else if (k === Qt.Key_Down || k === Qt.Key_Tab) lx.waehle(lx.sel + 1)
                        else if (k === Qt.Key_Up || k === Qt.Key_Backtab) lx.waehle(lx.sel - 1)
                        else if (k === Qt.Key_PageDown) lx.waehle((lx.seite + 1) * lx.je)
                        else if (k === Qt.Key_PageUp) lx.waehle((lx.seite - 1) * lx.je)
                        else ev.accepted = false
                    }
                }
            }
            Knopf {
                visible: feld.text !== "" || lx.gesucht !== ""
                anchors.right: parent.right
                anchors.rightMargin: 156
                anchors.verticalCenter: parent.verticalCenter
                symbol: "x"
                onGetippt: { feld.text = ""; lx.suche("") }
            }
            Knopf {
                anchors.right: parent.right
                anchors.rightMargin: 68
                anchors.verticalCenter: parent.verticalCenter
                symbol: "keyboard"
                zusatz: "فا"
                gewaehlt: lx.persisch.an
                onGetippt: { feld.forceActiveFocus(); lx.persisch.schalte() }
            }
            Knopf {
                anchors.right: parent.right
                anchors.rightMargin: -20
                anchors.verticalCenter: parent.verticalCenter
                symbol: "arrow_right"
                enabled: lx.lage !== "wartet" && feld.text.trim() !== ""
                onGetippt: lx.suche(feld.text.trim())
            }
            Rectangle { width: parent.width; height: stil.linie; anchors.bottom: parent.bottom; color: stil.grau }
        }
        Repeater {
            model: lx.treffer.slice(lx.seite * lx.je, (lx.seite + 1) * lx.je)
            Item {
                id: zeile
                required property var modelData
                required property int index
                readonly property int nr: lx.seite * lx.je + index
                y: stil.kopf + 88 + index * 112
                width: lx.width
                height: 112
                Rectangle { visible: lx.sel === zeile.nr; x: stil.rand - 28; y: 22; width: 6; height: parent.height - 44; color: "black" }
                Text {
                    x: stil.rand; y: 16
                    width: parent.width - 2 * stil.rand
                    text: zeile.modelData.titel
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    maximumLineCount: 1
                    horizontalAlignment: Text.AlignLeft
                    font.family: stil.schrift(text, stil.sans)
                    font.pixelSize: 32
                }
                Text {
                    x: stil.rand; y: 62
                    width: parent.width - 2 * stil.rand
                    text: zeile.modelData.quelle + (zeile.modelData.zusatz ? "  ·  " + zeile.modelData.zusatz : "")
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    maximumLineCount: 1
                    horizontalAlignment: Text.AlignLeft
                    color: stil.grau
                    font.family: stil.schrift(text, stil.sans)
                    font.pixelSize: stil.klein
                }
                Rectangle { x: stil.rand; y: parent.height - 2; width: parent.width - 2 * stil.rand; height: stil.linie; color: stil.grau }
                MouseArea { anchors.fill: parent; onClicked: lx.oeffne(zeile.nr) }
            }
        }
        Zustand {
            stil: lx.stil
            anchors.fill: parent
            lage: lx.treffer.length ? "" : !lx.hat && (lx.lage === "netz" || lx.lage === "fehler") ? lx.lage : lx.hat && lx.gesucht !== "" && lx.lage === "" ? "nichts" : ""
            satz: lage === "nichts" ? "Kein Eintrag" : lx.satz
        }
        Row {
            x: stil.rand
            y: parent.height - stil.fuss
            height: stil.fuss
            spacing: 12
            visible: lx.gestoert.length > 0
            Image { anchors.verticalCenter: parent.verticalCenter; source: "qrc:/ark/icons/warning_circle"; sourceSize.width: 32; sourceSize.height: 32 }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: lx.gestoert.join(", ")
                textFormat: Text.PlainText
                color: stil.grau
                font.family: stil.sans; font.pixelSize: stil.klein
            }
        }
        Text {
            anchors.right: parent.right
            anchors.rightMargin: stil.rand
            y: parent.height - stil.fuss
            height: stil.fuss
            verticalAlignment: Text.AlignVCenter
            visible: lx.seiten > 1
            text: (lx.seite + 1) + " / " + lx.seiten
            color: stil.grau
            font.family: stil.sans; font.pixelSize: stil.klein
        }
    }

    Tastatur {
        id: spicker
        visible: lx.persisch.spicker && lx.ansicht === "suche"
        stil: lx.stil
        width: stil.spalte(parent.width - 2 * stil.rand, 1240)
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: stil.fuss
        onGetippt: function(z) { feld.forceActiveFocus(); lx.persisch.setzeEin(feld, z) }
    }

    // ---------------------------------------------------------------- Artikel
    Item {
        anchors.fill: parent
        visible: lx.ansicht === "artikel"
        Kopf {
            stil: lx.stil
            titel: lx.artikel ? lx.artikel.titel : ""
            taten: [{ s: "arrow_left", n: "zu" }, { s: "list", n: "inhalt" }, { s: "notebook_sparkles", n: "claude" }]
            onTat: function(n) {
                if (n === "zu") lx.zurSuche()
                else if (n === "inhalt") lx.zumInhalt()
                else lx.fragen()
            }
        }
        Blatt {
            id: blatt
            x: Math.round((parent.width - width) / 2)
            y: stil.kopf + 40
            width: Math.min(1180, parent.width - 2 * 90)
            height: parent.height - y - stil.fuss - 12
            abstand: 22
            Text {
                visible: lx.teil === 0 && text !== ""
                width: blatt.width
                text: lx.artikel ? [lx.artikel.quelle, lx.artikel.autor, lx.artikel.stand].filter(function(x) { return x }).join("  ·  ") : ""
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                color: stil.grau
                font.family: stil.sans
                font.pixelSize: stil.klein
            }
            Text {
                visible: text !== ""
                width: blatt.width
                text: lx.teile.length ? lx.teile[lx.teil].titel : ""
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                font.family: stil.schrift(text, stil.serif)
                font.pixelSize: 42
            }
            Repeater {
                model: lx.teile.length ? lx.teile[lx.teil].absaetze : []
                Text {
                    required property var modelData
                    readonly property string art: modelData.art
                    readonly property int zh: art === "klein" ? 42 : 52
                    readonly property int ein: art === "li" || art === "klein" ? 40 : art === "zitat" ? 60 : 0
                    width: blatt.width
                    leftPadding: modelData.rtl ? 0 : ein
                    rightPadding: modelData.rtl ? ein : 0
                    text: stil.gerichtet(modelData.text, modelData.rtl)
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    horizontalAlignment: modelData.rtl ? Text.AlignRight : Text.AlignLeft
                    color: art === "klein" ? stil.grau : "black"
                    font.family: modelData.rtl ? stil.persisch : stil.lese
                    font.pixelSize: art === "klein" ? 30 : 36
                    font.weight: art === "h" ? Font.Bold : Font.Normal
                    lineHeight: zh; lineHeightMode: Text.FixedHeight
                }
            }
        }
        MouseArea { y: stil.kopf; width: parent.width / 3; height: parent.height - y; onClicked: lx.zurueck() }
        MouseArea { x: parent.width / 3; y: stil.kopf; width: parent.width - x; height: parent.height - y; onClicked: lx.vor() }
        Text {
            anchors.right: parent.right
            anchors.rightMargin: stil.rand
            y: parent.height - stil.fuss
            height: stil.fuss
            verticalAlignment: Text.AlignVCenter
            // Lange Artikel zählen nach Teilen, kurze nach Seiten
            text: lx.teile.length > 1 ? (lx.teil + 1) + " / " + lx.teile.length : blatt.seiten > 1 ? (blatt.seite + 1) + " / " + blatt.seiten : ""
            color: stil.grau
            font.family: stil.sans
            font.pixelSize: stil.klein
        }
    }

    // ---------------------------------------------------------------- Inhalt und Quellenangabe
    Item {
        id: inhalt
        anchors.fill: parent
        visible: lx.ansicht === "inhalt"
        readonly property int oben: stil.kopf + zitat.height + 72
        readonly property int je: Math.max(1, Math.floor((height - oben - stil.fuss) / 88))
        readonly property int seite: Math.floor(lx.kap / je)
        readonly property int seiten: lx.artikel ? Math.ceil(lx.artikel.kapitel.length / je) : 1
        Kopf {
            stil: lx.stil
            titel: lx.artikel ? lx.artikel.titel : ""
            taten: [{ s: "arrow_left", n: "zu" }].concat(inhalt.seiten > 1 ? [{ s: "chevron_left", n: "vor", aus: inhalt.seite === 0 }, { s: "chevron_right", n: "nach", aus: inhalt.seite >= inhalt.seiten - 1 }] : [])
            onTat: function(n) {
                if (n === "zu") lx.ansicht = "artikel"
                else lx.kap = (inhalt.seite + (n === "vor" ? -1 : 1)) * inhalt.je
            }
        }
        Text {
            anchors.right: parent.right
            anchors.rightMargin: stil.rand
            y: parent.height - stil.fuss
            height: stil.fuss
            verticalAlignment: Text.AlignVCenter
            visible: inhalt.seiten > 1
            text: (inhalt.seite + 1) + " / " + inhalt.seiten
            color: stil.grau
            font.family: stil.sans; font.pixelSize: stil.klein
        }
        Text {
            id: zitat
            x: stil.rand
            y: stil.kopf + 36
            width: Math.min(1400, parent.width - 2 * stil.rand)
            text: lx.artikel ? lx.artikel.zitat : ""
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            font.family: stil.lese
            font.pixelSize: 32
        }
        Rectangle { x: stil.rand; y: inhalt.oben - 2; width: parent.width - 2 * stil.rand; height: stil.linie; color: "black" }
        Repeater {
            model: lx.artikel ? lx.artikel.kapitel.slice(inhalt.seite * inhalt.je, (inhalt.seite + 1) * inhalt.je) : []
            Item {
                id: kz
                required property var modelData
                required property int index
                readonly property int nr: inhalt.seite * inhalt.je + index
                y: inhalt.oben + index * 88
                width: inhalt.width
                height: 88
                Rectangle { visible: lx.kap === kz.nr; x: stil.rand - 28; y: 16; width: 6; height: parent.height - 32; color: "black" }
                Text {
                    x: stil.rand
                    width: parent.width - 2 * stil.rand
                    anchors.verticalCenter: parent.verticalCenter
                    text: kz.modelData.titel || lx.artikel.titel
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    maximumLineCount: 1
                    horizontalAlignment: Text.AlignLeft
                    font.family: stil.schrift(text, stil.sans)
                    font.pixelSize: 32
                }
                Rectangle { x: stil.rand; y: parent.height - 2; width: parent.width - 2 * stil.rand; height: stil.linie; color: stil.grau }
                MouseArea { anchors.fill: parent; onClicked: lx.springe(kz.nr) }
            }
        }
    }
}
