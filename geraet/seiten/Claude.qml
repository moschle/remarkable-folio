import QtQuick

FocusScope {
    id: cl
    required property Stil stil
    required property Netz netz
    property bool aktiv: false
    signal schliessen()
    signal zurueck(string ziel)

    property string herkunft: ""           // Bereich, aus dem die Beilage kam: Esc führt einmal dorthin
    property string ansicht: "gespraech"   // "gespraech" | "dokumente"
    property var verlauf: []
    property bool denkt: false
    property bool zu: false
    property int frei: -1
    property string bild: ""
    property bool hat: false
    property string lage: ""
    property string satz: ""
    property var dokument: null            // { id, name }: eigener Text
    property var beilage: null             // { id, name }: Lexikonartikel, gilt nur für dieses Gespräch
    readonly property var dabei: beilage || dokument
    property var dokumente: []
    property string dokLage: ""
    property int dokSel: 0
    property string fokus: "eingabe"       // "eingabe" | "aenderung"
    property int wahl: 0                   // 0 Haken, 1 Kreuz
    property string offene: ""             // jüngste offene Änderung

    onAktivChanged: {
        if (!aktiv) return
        lade()
        if (ansicht === "dokumente" && dokLage !== "") waehleDokument()
    }
    Component.onCompleted: if (aktiv) lade()

    Timer { interval: 2000; repeat: true; running: cl.aktiv && cl.denkt; onTriggered: cl.lade() }

    function lade() {
        if (!hat) lage = "laden"
        netz.lade("claude", bild, function(o, b) { bild = b; setze(o) }, function(l, s) {
            lage = l
            satz = s
            if (l !== "") denkt = false
        })
    }
    function setze(o) {
        const v = o.verlauf || []
        let auf = ""
        for (const e of v) if (e.aenderung && e.aenderung.stand === "offen") auf = e.aenderung.id
        offene = auf
        if (!auf && fokus === "aenderung") fokus = "eingabe"
        denkt = !!o.denkt
        zu = !!o.zu
        frei = o.frei === undefined ? -1 : o.frei
        hat = true
        blatt.amEnde = true
        const kurz = v.slice(-40)          // mehr baut das Gerät bei jeder Antwort nur langsamer auf
        verlauf = denkt ? kurz.concat([{ wer: "claude", text: "…" }]) : kurz
    }
    function lege(d, woher) {
        beilage = d
        herkunft = woher
        ansicht = "gespraech"
        fokus = "eingabe"
    }
    function hinaus() {
        const h = herkunft
        herkunft = ""
        if (h) zurueck(h); else schliessen()
    }
    function frage(t) {
        t = t.trim()
        if (!t || zu || denkt) return false
        const alt = verlauf
        blatt.amEnde = true
        verlauf = alt.concat([{ wer: "ich", text: t }, { wer: "claude", text: "…" }])
        bild = "x"                         // nicht noch einmal den alten Vorrat zeigen
        denkt = true
        lage = ""
        netz.sende("/claude/frage", { text: t, dokument: dabei ? dabei.id : null }, function(s, o) {
            if (s === 200 || s === 202) return
            denkt = false
            verlauf = alt
            lage = s === 0 || s === 503 ? "netz" : "fehler"
            satz = o && o.fehler ? o.fehler : ""
            if (feld.text === "") { feld.text = t; feld.cursorPosition = t.length }
            if (s === 409) lade()
        }, 120000)
        return true
    }
    function entscheide(id, ja) {
        lage = "laden"
        netz.sende(ja ? "/claude/uebernehmen" : "/z/claude/ablehnen", { aenderung: id }, function(s, o) {
            lage = s === 200 || s === 202 ? "" : s === 0 || s === 503 ? "netz" : "fehler"
            satz = o && o.fehler ? o.fehler : ""
            fokus = "eingabe"
            lade()
        }, 120000)
    }
    function leere() {
        beilage = null
        netz.sende("/z/claude/neu", {}, function(s, o) { bild = "x"; lade() })
    }
    function waehleDokument() {
        ansicht = "dokumente"
        dokLage = dokumente.length ? "" : "laden"
        netz.hole("/dokumente", function(s, o) {
            if (s === 200 && o) {
                dokumente = o
                dokLage = ""
                let i = 0
                if (dokument && !beilage) for (let j = 0; j < o.length; j++) if (o[j].id === dokument.id) i = j + 1
                dokSel = i
            } else dokLage = s === 0 || s === 503 ? "netz" : "fehler"
        })
    }

    function tab() {
        if (fokus === "eingabe" && offene) { fokus = "aenderung"; wahl = 0 }
        else fokus = "eingabe"
    }

    // Wortweiser Vergleich: liefert die neue Fassung, Neues unterstrichen
    function vergleich(alt, neu) {
        const a = alt.split(/\s+/), b = neu.split(/\s+/), n = a.length, m = b.length
        if (n * m > 40000) return stil.rein(neu)
        const t = []
        for (let i = 0; i <= n; i++) { t.push(new Array(m + 1)); t[i][m] = 0 }
        for (let j = 0; j <= m; j++) t[n][j] = 0
        for (let i = n - 1; i >= 0; i--)
            for (let j = m - 1; j >= 0; j--)
                t[i][j] = a[i] === b[j] ? t[i + 1][j + 1] + 1 : Math.max(t[i + 1][j], t[i][j + 1])
        const rb = []
        let i = 0, j = 0
        while (i < n || j < m) {
            if (i < n && j < m && a[i] === b[j]) { rb.push(stil.rein(b[j])); i++; j++ }
            else if (j < m && (i >= n || t[i][j + 1] >= t[i + 1][j])) { rb.push("<u>" + stil.rein(b[j]) + "</u>"); j++ }
            else i++
        }
        return rb.join(" ").replace(/<\/u> <u>/g, " ")
    }

    // ---------------------------------------------------------------- Gespräch
    Item {
        anchors.fill: parent
        visible: cl.ansicht === "gespraech"

        Kopf {
            stil: cl.stil
            titel: "Claude"
            neben: cl.lage === "fehler" && cl.satz ? cl.satz : (cl.dabei ? cl.dabei.name : "") + (cl.dabei && cl.frei >= 0 && !cl.zu ? "  ·  " : "") + (cl.frei >= 0 && !cl.zu ? cl.frei + " min" : "")
            lage: cl.lage === "laden" ? (cl.hat ? "" : "wartet") : cl.lage === "einrichten" ? "" : cl.lage
            taten: [{ s: "document", n: "dok" }, { s: "plus", n: "neu", aus: cl.verlauf.length === 0 }]
            onTat: function(n) { if (n === "dok") cl.waehleDokument(); else cl.leere() }
        }
        Blatt {
            id: blatt
            x: stil.rand
            y: stil.kopf + 36
            width: Math.min(1240, parent.width - 2 * stil.rand)
            height: unten.y - y - 28
            abstand: 30
            amEnde: true
            Repeater {
                model: cl.verlauf
                Item {
                    id: ein
                    required property var modelData
                    readonly property bool ich: modelData.wer === "ich"
                    readonly property var ae: modelData.aenderung || null
                    readonly property int zh: ae ? 0 : ich ? 44 : 50
                    width: blatt.width
                    height: ae ? vorschlag.height : wort.height
                    Text {
                        id: wort
                        visible: !ein.ae
                        readonly property int breit: ein.ich ? Math.round(ein.width * 0.72) : Math.min(ein.width, 1100)
                        x: ein.ich ? ein.width - width : 0
                        width: ein.ich ? Math.min(implicitWidth, breit) : breit
                        text: ein.ae ? "" : stil.gerichtet(ein.modelData.text, ein.modelData.rtl)
                        textFormat: Text.PlainText
                        wrapMode: Text.Wrap
                        horizontalAlignment: ein.modelData.rtl ? Text.AlignRight : Text.AlignLeft
                        font.family: ein.modelData.rtl ? stil.persisch : stil.schrift(text, ein.ich ? stil.sans : stil.lese)
                        font.pixelSize: ein.ich ? 32 : 36
                        lineHeight: ein.zh || 50; lineHeightMode: Text.FixedHeight
                    }
                    Loader {
                        id: vorschlag
                        active: !!ein.ae
                        width: ein.width
                        sourceComponent: Item {
                            id: vs
                            readonly property string neu: cl.vergleich(ein.ae.alt || "", ein.ae.neu || "")
                            readonly property bool dran: cl.fokus === "aenderung" && cl.offene === ein.ae.id
                            height: Math.max(88, saetze.height) + 56
                            Rectangle { width: parent.width; height: stil.linie; color: stil.grau }
                            Rectangle { y: parent.height - 2; width: parent.width; height: stil.linie; color: stil.grau }
                            Column {
                                id: saetze
                                y: 28
                                width: Math.min(parent.width - 260, 1000)
                                spacing: 10
                                Text {
                                    width: parent.width
                                    text: ein.ae.alt || ""
                                    textFormat: Text.PlainText
                                    font.strikeout: true
                                    wrapMode: Text.Wrap
                                    color: stil.grau
                                    horizontalAlignment: stil.rtl(ein.ae.alt) ? Text.AlignRight : Text.AlignLeft
                                    font.family: stil.schrift(ein.ae.alt, stil.lese)
                                    font.pixelSize: 34
                                    lineHeight: 46; lineHeightMode: Text.FixedHeight
                                }
                                Text {
                                    width: parent.width
                                    text: vs.neu
                                    textFormat: Text.StyledText
                                    wrapMode: Text.Wrap
                                    horizontalAlignment: stil.rtl(ein.ae.neu) ? Text.AlignRight : Text.AlignLeft
                                    font.family: stil.schrift(ein.ae.neu, stil.lese)
                                    font.pixelSize: 36
                                    lineHeight: 50; lineHeightMode: Text.FixedHeight
                                }
                            }
                            Row {
                                visible: ein.ae.stand === "offen"
                                anchors.right: parent.right
                                y: 28
                                spacing: 24
                                Knopf { kreis: true; symbol: "checkmark"; gewaehlt: vs.dran && cl.wahl === 0; onGetippt: cl.entscheide(ein.ae.id, true) }
                                Knopf { kreis: true; symbol: "x"; gewaehlt: vs.dran && cl.wahl === 1; onGetippt: cl.entscheide(ein.ae.id, false) }
                            }
                            Image {
                                visible: ein.ae.stand !== "offen"
                                anchors.right: parent.right
                                anchors.rightMargin: 20
                                y: 48
                                source: "qrc:/ark/icons/" + (ein.ae.stand === "ja" ? "checkmark" : "x")
                                sourceSize.width: 48; sourceSize.height: 48
                            }
                        }
                    }
                }
            }
        }
        MouseArea {
            x: blatt.x; y: blatt.y; width: 200; height: blatt.height
            onClicked: blatt.zurueck()
        }
        Zustand {
            stil: cl.stil
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: blatt.top
            anchors.bottom: blatt.bottom
            lage: cl.lage === "einrichten" ? "einrichten" : cl.verlauf.length === 0 && (cl.lage === "netz" || cl.lage === "fehler") && !cl.hat ? cl.lage : ""
            satz: cl.satz
        }
        Text {
            anchors.right: parent.right
            anchors.rightMargin: stil.rand
            anchors.bottom: unten.top
            anchors.bottomMargin: 14
            visible: blatt.seiten > 1
            text: (blatt.seite + 1) + " / " + blatt.seiten
            color: stil.grau
            font.family: stil.sans; font.pixelSize: stil.klein
        }

        Item {
            id: unten
            x: stil.rand
            width: parent.width - 2 * stil.rand
            visible: cl.lage !== "einrichten"
            height: cl.zu ? 96 : Math.max(96, rahmen.height + 44)
            y: parent.height - height - 24
            Rectangle { width: parent.width; height: stil.linie; color: "black" }
            Row {
                visible: cl.zu
                y: 2
                height: parent.height - 2
                spacing: 20
                Image { anchors.verticalCenter: parent.verticalCenter; source: "qrc:/ark/icons/clock"; sourceSize.width: 40; sourceSize.height: 40 }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: cl.frei === 0 ? "morgen wieder" : "ab 8 Uhr"
                    color: stil.grau
                    font.family: stil.sans; font.pixelSize: stil.text
                }
            }
            Item {
                id: rahmen
                visible: !cl.zu
                readonly property int zh: Math.max(30, Math.round(feld.cursorRectangle.height))
                y: 24
                width: parent.width - 100
                height: Math.min(6, Math.max(1, feld.lineCount)) * zh
                clip: true
                Zeichenart { id: art; anchors.fill: parent }
                TextEdit {
                    id: feld
                    width: parent.width
                    y: -Math.floor(cursorRectangle.y / rahmen.height) * rahmen.height
                    focus: cl.fokus === "eingabe" && cl.ansicht === "gespraech" && !cl.zu
                    textFormat: TextEdit.PlainText
                    wrapMode: TextEdit.Wrap
                    font.family: stil.schrift(text, stil.sans)
                    font.pixelSize: 32
                    cursorDelegate: Rectangle { width: 2; color: "black"; visible: feld.activeFocus }
                    onTextChanged: art.tippt()
                    Keys.onPressed: function(ev) {
                        const k = stil.taste(ev)
                        if (k === Qt.Key_Return || k === Qt.Key_Enter) {
                            if (ev.modifiers & Qt.ShiftModifier) feld.insert(feld.cursorPosition, "\n")
                            else if (cl.frage(feld.text)) feld.text = ""
                            ev.accepted = true
                        } else if (k === Qt.Key_Tab || k === Qt.Key_Backtab) { cl.tab(); ev.accepted = true }
                        else if (k === Qt.Key_D && stil.strg(ev)) { cl.waehleDokument(); ev.accepted = true }
                        else if (k === Qt.Key_PageUp) { blatt.zurueck(); ev.accepted = true }
                        else if (k === Qt.Key_PageDown) { blatt.vor(); ev.accepted = true }
                        else if (k === Qt.Key_Up && feld.cursorRectangle.y < 4) { blatt.zurueck(); ev.accepted = true }
                        else if (k === Qt.Key_Down && feld.cursorRectangle.y + feld.cursorRectangle.height > feld.contentHeight - 4) { blatt.vor(); ev.accepted = true }
                    }
                }
            }
            Knopf {
                visible: !cl.zu
                anchors.right: parent.right
                anchors.rightMargin: -20
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 4
                symbol: "arrow_up"
                enabled: !cl.denkt
                onGetippt: if (cl.frage(feld.text)) feld.text = ""
            }
            MouseArea {
                visible: !cl.zu
                width: parent.width - 100; height: parent.height
                onClicked: { cl.fokus = "eingabe"; feld.forceActiveFocus() }
                z: -1
            }
        }
    }

    Keys.onPressed: function(ev) {
        if (ansicht !== "gespraech") return
        ev.accepted = true
        const k = stil.taste(ev)
        if (k === Qt.Key_PageUp) blatt.zurueck()
        else if (k === Qt.Key_PageDown) blatt.vor()
        else if (k === Qt.Key_Tab || k === Qt.Key_Backtab) tab()
        else if (fokus === "aenderung") {
            if (k === Qt.Key_Left || k === Qt.Key_Right) wahl = 1 - wahl
            else if (k === Qt.Key_Return || k === Qt.Key_Enter) entscheide(offene, wahl === 0)
            else if (k === Qt.Key_Escape) fokus = "eingabe"
            else if (ev.text > " " && !stil.strg(ev)) { fokus = "eingabe"; feld.forceActiveFocus(); feld.insert(feld.cursorPosition, ev.text) }
            else ev.accepted = false
        } else if (k === Qt.Key_Escape) hinaus()
        else if (k === Qt.Key_D && stil.strg(ev)) waehleDokument()
        else if (zu && (k === Qt.Key_Up || k === Qt.Key_Left)) blatt.zurueck()
        else if (zu && (k === Qt.Key_Down || k === Qt.Key_Right || k === Qt.Key_Space)) blatt.vor()
        else ev.accepted = false
    }

    // ---------------------------------------------------------------- Auswahl des Textes
    Loader {
        anchors.fill: parent
        active: cl.ansicht === "dokumente"
        focus: active
        sourceComponent: FocusScope {
            id: dv
            focus: true
            readonly property int je: Math.max(1, Math.floor((height - stil.kopf - stil.fuss) / 104))
            readonly property var alle: [{ id: "", name: "" }].concat(cl.dokumente)
            readonly property int seite: Math.floor(cl.dokSel / je)
            readonly property int seiten: Math.ceil(alle.length / je)
            function nimm(i) {
                const d = alle[i]
                if (!d) return
                cl.beilage = null
                cl.dokument = d.id ? { id: d.id, name: d.name } : null
                cl.ansicht = "gespraech"
            }
            function geh(n) { cl.dokSel = Math.max(0, Math.min(alle.length - 1, cl.dokSel + n)) }
            Keys.onPressed: function(ev) {
                ev.accepted = true
                switch (stil.taste(ev)) {
                case Qt.Key_Escape: case Qt.Key_Backspace: cl.ansicht = "gespraech"; break
                case Qt.Key_Down: case Qt.Key_Tab: geh(1); break
                case Qt.Key_Up: case Qt.Key_Backtab: geh(-1); break
                case Qt.Key_Left: case Qt.Key_PageUp: geh(-je); break
                case Qt.Key_Right: case Qt.Key_PageDown: geh(je); break
                case Qt.Key_Return: case Qt.Key_Enter: case Qt.Key_Space: nimm(cl.dokSel); break
                default: ev.accepted = false
                }
            }
            Kopf {
                stil: cl.stil
                symbol: "document"
                titel: cl.dabei ? cl.dabei.name : "Claude"
                lage: cl.dokLage === "laden" ? "wartet" : cl.dokLage
                taten: [{ s: "arrow_left", n: "zu" }, { s: "chevron_left", n: "vor", aus: dv.seite === 0 }, { s: "chevron_right", n: "nach", aus: dv.seite >= dv.seiten - 1 }]
                onTat: function(n) {
                    if (n === "vor") dv.geh(-dv.je)
                    else if (n === "nach") dv.geh(dv.je)
                    else cl.ansicht = "gespraech"
                }
            }
            Item {
                id: liste
                y: stil.kopf
                width: parent.width
                height: parent.height - stil.kopf - stil.fuss
                readonly property int reihe: 104
                Repeater {
                    model: dv.alle.slice(dv.seite * dv.je, dv.seite * dv.je + dv.je)
                    Item {
                        id: zeile
                        required property var modelData
                        required property int index
                        readonly property int nr: dv.seite * dv.je + index
                        y: index * liste.reihe
                        width: liste.width
                        height: liste.reihe
                        Rectangle { visible: cl.dokSel === zeile.nr; x: stil.rand - 28; y: 22; width: 6; height: parent.height - 44; color: "black" }
                        Image {
                            x: stil.rand
                            anchors.verticalCenter: parent.verticalCenter
                            source: "qrc:/ark/icons/" + (zeile.modelData.id ? "notebook" : "x")
                            sourceSize.width: 40; sourceSize.height: 40
                        }
                        Text {
                            x: stil.rand + 64
                            width: parent.width - 2 * stil.rand - 64 - 520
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
                            anchors.right: parent.right
                            anchors.rightMargin: stil.rand
                            width: 500
                            anchors.verticalCenter: parent.verticalCenter
                            horizontalAlignment: Text.AlignRight
                            elide: Text.ElideLeft
                            text: zeile.modelData.id ? (zeile.modelData.ordner ? zeile.modelData.ordner + "  ·  " : "") + stil.wann(zeile.modelData.geaendert || "") : ""
                            textFormat: Text.PlainText
                            color: stil.grau
                            font.family: stil.sans
                            font.pixelSize: stil.klein
                        }
                        Rectangle { x: stil.rand; y: parent.height - 2; width: parent.width - 2 * stil.rand; height: stil.linie; color: stil.grau }
                        MouseArea { anchors.fill: parent; onClicked: dv.nimm(zeile.nr) }
                    }
                }
            }
            Text {
                anchors.right: parent.right
                anchors.rightMargin: stil.rand
                y: parent.height - stil.fuss
                height: stil.fuss
                verticalAlignment: Text.AlignVCenter
                visible: dv.seiten > 1
                text: (dv.seite + 1) + " / " + dv.seiten
                color: stil.grau
                font.family: stil.sans; font.pixelSize: stil.klein
            }
        }
    }
}
