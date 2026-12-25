import QtQuick

// Nachrichten (Telegram): Liste der Chats, ein Chat mit Eingabe. Archivierte Chats stehen hinter dem Archivsymbol.
FocusScope {
    id: na
    required property Stil stil
    required property Netz netz
    required property Persisch persisch
    property bool aktiv: false
    signal schliessen()

    property string ansicht: "liste"        // "liste" | "chat"
    property var alle: []
    property bool archiv: false
    property bool sucht: false
    readonly property var chats: {          // die Suche geht über alle Chats, auch archivierte
        const w = sucht ? suchzeile.text.toLowerCase().split(/\s+/).filter(function(x) { return x !== "" }) : []
        if (!w.length) return alle.filter(function(c) { return c.archiv === na.archiv })
        const im = function(t) { return w.every(function(x) { return t.toLowerCase().indexOf(x) >= 0 }) }
        const name = alle.filter(function(c) { return im(c.name) })
        return name.concat(alle.filter(function(c) { return !im(c.name) && im(c.name + " " + c.zeile) }))
    }
    property bool hat: false
    property string bild: ""
    property string lage: ""
    property string satz: ""
    property int sel: 0

    property string offen: ""               // id des Chats
    readonly property alias entwurf: feld.text
    property string name: ""
    property var verlauf: []                // neueste Seite vom Server
    property var frueher: []                // davor nachgeladen
    property string vor: ""                 // Marke für noch Älteres
    property string bildChat: ""
    property bool hatChat: false
    property bool laedtAeltere: false
    property bool sendet: false
    property var entwuerfe: ({})            // id -> angefangener Text
    property var gelesen: ({})              // id -> letzte gemeldete Nachricht

    property real version: 0
    property bool wartet: false

    readonly property int je: Math.max(1, Math.floor((height - stil.kopf - stil.fuss - (sucht ? 88 : 0)) / 112))
    readonly property int seite: Math.floor(sel / je)
    readonly property int seiten: Math.max(1, Math.ceil(chats.length / je))

    onAktivChanged: if (aktiv) frisch()
    Component.onCompleted: {
        if (aktiv) frisch()
        netz.entwurf("nachrichten", function(o) { for (const id in o) if (entwuerfe[id] === undefined) entwuerfe[id] = o[id] })
    }
    function frisch() {
        lade()
        if (ansicht === "chat") ladeChat()
    }

    // ---------------------------------------------------------------- Laden
    function lade() {
        if (!hat) lage = "laden"
        netz.lade("nachrichten", bild, function(o, b, live) {
            bild = b
            const id = chats[sel] ? chats[sel].id : ""
            alle = o.chats || []
            const i = chats.findIndex(function(c) { return c.id === id })
            sel = i >= 0 ? i : Math.min(sel, Math.max(0, chats.length - 1))      // der Balken bleibt am Chat, auch wenn die Liste umsortiert
            hat = true
            if (live) version = o.version || 0
        }, function(l, s) {
            lage = l
            satz = s
            if (l === "") warte()
            else if (l !== "einrichten") spaeter.restart()      // nach einem Ausfall von selbst wieder versuchen
        })
    }
    // Eine Abfrage bleibt offen, bis sich etwas ändert; nur solange die Seite zu sehen ist
    function warte() {
        if (!aktiv || wartet) return
        wartet = true
        netz.hole("/z/nachrichten/warten?seit=" + version, function(s, o) {
            wartet = false
            if (!aktiv) return
            if (s !== 200 || !o) { spaeter.restart(); return }
            if (o.neues) { version = o.version; frisch() }
            else warte()
        }, 30000)
    }
    Timer { id: spaeter; interval: 30000; onTriggered: if (na.aktiv) na.frisch() }

    function oeffne(i) {
        const c = chats[i]
        if (!c) return
        sel = i
        offen = c.id
        name = c.name
        verlauf = []
        frueher = []
        vor = ""
        bildChat = ""
        hatChat = false
        blatt.amEnde = true
        lage = ""
        ansicht = "chat"
        feld.text = entwuerfe[offen] || ""
        feld.cursorPosition = feld.text.length
        feld.forceActiveFocus()
        ladeChat()
    }
    function ladeChat() {
        const id = offen
        netz.lade("nachrichten/chat?id=" + encodeURIComponent(id), bildChat, function(o, b, live) {
            if (id !== offen) return
            bildChat = b
            const amSchluss = blatt.seite >= blatt.seiten - 1
            if (!frueher.length) vor = o.vor || ""
            else {
                // Lücke vermeiden: was aus der neuesten Seite herausrutscht, gehört jetzt zum Früheren
                const da = {}
                for (const m of o.nachrichten) da[m.id] = true
                frueher = frueher.concat(verlauf.filter(function(m) { return !da[m.id] && m.id !== "neu" }))
            }
            blatt.amEnde = amSchluss
            verlauf = o.nachrichten || []
            hatChat = true
            if (live) melde()
        }, function(l, s) {
            if (id !== offen) return
            if (!sendet) { lage = l; satz = s }
            if (l === "") melde()
        })
    }
    function melde() {
        if (!aktiv || ansicht !== "chat") return
        for (let i = verlauf.length - 1; i >= 0; i--) {
            const m = verlauf[i]
            if (m.ich) continue
            if (gelesen[offen] !== m.id) {
                gelesen[offen] = m.id
                netz.sende("/z/nachrichten/gelesen", { id: offen, nachricht: m.id })
            }
            return
        }
    }
    function aeltere() {
        if (!vor || laedtAeltere) return
        laedtAeltere = true
        const id = offen, vorher = blatt.seiten
        netz.hole("/z/nachrichten/chat?id=" + encodeURIComponent(id) + "&vor=" + encodeURIComponent(vor), function(s, o) {
            laedtAeltere = false
            if (id !== offen) return
            if (s !== 200 || !o) { lage = s === 0 || s === 503 ? "netz" : "fehler"; return }
            vor = o.vor || ""
            blatt.amEnde = false
            frueher = (o.nachrichten || []).concat(frueher)
            Qt.callLater(function() { blatt.ordne(); blatt.seite = Math.max(0, blatt.seiten - vorher - 1) })
        })
    }
    function zurueck() { if (!blatt.zurueck()) aeltere(); else blatt.amEnde = false }

    // ---------------------------------------------------------------- Schreiben
    function merke() {
        if (!offen || (entwuerfe[offen] || "") === feld.text) return
        if (feld.text) entwuerfe[offen] = feld.text; else delete entwuerfe[offen]
        netz.merkeEntwurf("nachrichten", entwuerfe)
    }
    function zurListe() {
        merke()
        ansicht = "liste"
        lage = ""
        na.forceActiveFocus()
        lade()
    }
    function los() {
        const t = feld.text.trim(), id = offen
        if (!t || sendet || persisch.laeuft) return
        sendet = true
        lage = "wartet"
        netz.sende("/z/nachrichten/senden", { id: id, text: t }, function(s, o) {
            sendet = false
            if (s === 200) {
                delete entwuerfe[id]
                netz.merkeEntwurf("nachrichten", entwuerfe)
                if (id !== offen) return
                feld.text = ""
                lage = ""
                blatt.amEnde = true
                verlauf = verlauf.concat([{ id: o.id || "neu", zeit: stil.iso(new Date()) + "T" + stil.zwei(new Date().getHours()) + ":" + stil.zwei(new Date().getMinutes()), von: "", ich: true, art: "text", text: t, rtl: stil.rtl(t) }])
                bildChat = "x"
                return
            }
            if (id !== offen) return
            lage = s === 0 || s === 503 ? "netz" : "fehler"
            satz = o && o.fehler ? o.fehler : ""
        }, 70000)
    }
    function waehle(i) { sel = Math.max(0, Math.min(chats.length - 1, i)) }
    function zumArchiv(an) { archiv = an; sel = 0 }
    function oeffneSuche() { sucht = true; suchzeile.fasse() }
    function sucheZu() { suchzeile.text = ""; sucht = false; sel = 0; na.forceActiveFocus() }
    function lenke(ev) {
        const k = ev.key
        if (k === Qt.Key_Down || k === Qt.Key_Tab) waehle(sel + 1)
        else if (k === Qt.Key_Up || k === Qt.Key_Backtab) waehle(sel - 1)
        else if (k === Qt.Key_PageDown) { if (seite < seiten - 1) waehle((seite + 1) * je) }
        else if (k === Qt.Key_PageUp) { if (seite > 0) waehle((seite - 1) * je) }
        else return false
        return true
    }

    Keys.onPressed: function(ev) {
        const k = stil.taste(ev)
        ev.accepted = true
        if (ansicht === "chat") {
            if (k === Qt.Key_Escape) zurListe()
            else if (k === Qt.Key_PageUp) zurueck()
            else if (k === Qt.Key_PageDown) blatt.vor()
            else ev.accepted = false
        } else if (k === Qt.Key_Escape) { if (sucht) sucheZu(); else if (archiv) zumArchiv(false); else schliessen() }
        else if (lenke(ev)) return
        else if (ev.key === Qt.Key_F && stil.strg(ev)) oeffneSuche()
        else if (k === Qt.Key_Right) { if (seite < seiten - 1) waehle((seite + 1) * je) }
        else if (k === Qt.Key_Left) { if (seite > 0) waehle((seite - 1) * je) }
        else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Space) oeffne(sel)
        else if (suchzeile.nimm(ev)) sucht = true      // lostippen sucht
        else ev.accepted = false
    }

    // ---------------------------------------------------------------- Liste
    Item {
        anchors.fill: parent
        visible: na.ansicht === "liste"
        Kopf {
            stil: na.stil
            reiter: [{ w: "Nachrichten", n: "offen" }, { w: "Archiv", n: "archiv" }]
            eingabe: na.sucht ? suchzeile.fasse : null
            reiterAn: na.archiv ? "archiv" : "offen"
            onReiterGetippt: function(n) { if (na.sucht) na.sucheZu(); na.zumArchiv(n === "archiv") }
            neben: na.lage === "fehler" ? na.satz : ""
            lage: na.lage === "laden" || na.lage === "einrichten" ? "" : na.lage
            gewaehlt: na.sucht ? "suche" : ""
            taten: [{ s: "lens", n: "suche" }, { s: "chevron_left", n: "vor", aus: na.seite <= 0 }, { s: "chevron_right", n: "nach", aus: na.seite >= na.seiten - 1 }, { s: "rotate", n: "frisch" }]
            onTat: function(n) { if (n === "frisch") na.frisch(); else if (n === "suche") { if (na.sucht) na.sucheZu(); else na.oeffneSuche() } else na.waehle((na.seite + (n === "vor" ? -1 : 1)) * na.je) }
        }
        Suchzeile {
            id: suchzeile
            visible: na.sucht
            stil: na.stil
            persisch: na.persisch
            schliessbar: true
            lenke: na.lenke
            onTextChanged: na.sel = 0
            onLos: na.oeffne(na.sel)
            onZu: na.sucheZu()
        }
        Repeater {
            model: na.chats.slice(na.seite * na.je, (na.seite + 1) * na.je)
            Item {
                id: zeile
                required property var modelData
                required property int index
                readonly property int nr: na.seite * na.je + index
                y: stil.kopf + (na.sucht ? 88 : 0) + index * 112
                width: na.width
                height: 112
                Rectangle { visible: na.sel === zeile.nr; x: stil.rand - 28; y: 22; width: 6; height: parent.height - 44; color: "black" }
                Text {
                    x: stil.rand; y: 14
                    width: rechts.x - x - 32
                    text: zeile.modelData.name
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    maximumLineCount: 1
                    horizontalAlignment: Text.AlignLeft
                    font.family: stil.schrift(text, stil.sans)
                    font.pixelSize: 32
                    font.weight: zeile.modelData.neu > 0 ? Font.Bold : Font.Normal
                }
                Text {
                    x: stil.rand; y: 62
                    width: rechts.x - x - 32
                    text: zeile.modelData.zeile
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    maximumLineCount: 1
                    horizontalAlignment: Text.AlignLeft
                    color: stil.grau
                    font.family: stil.schrift(text, stil.sans)
                    font.pixelSize: stil.klein
                }
                Column {
                    id: rechts
                    anchors.right: parent.right
                    anchors.rightMargin: stil.rand
                    y: 18
                    width: 120
                    spacing: 8
                    Text {
                        width: parent.width
                        horizontalAlignment: Text.AlignRight
                        text: stil.wann(zeile.modelData.zeit)
                        color: stil.grau
                        font.family: stil.sans; font.pixelSize: stil.klein
                    }
                    Rectangle {
                        visible: zeile.modelData.neu > 0
                        anchors.right: parent.right
                        width: Math.max(38, zahl.width + 20); height: 38; radius: 19
                        color: "black"
                        Text { id: zahl; anchors.centerIn: parent; text: zeile.modelData.neu; color: "white"; font.family: stil.sans; font.pixelSize: 24 }
                    }
                }
                Rectangle { x: stil.rand; y: parent.height - 2; width: parent.width - 2 * stil.rand; height: stil.linie; color: stil.grau }
                MouseArea { anchors.fill: parent; onClicked: na.oeffne(zeile.nr) }
            }
        }
        Zustand {
            stil: na.stil
            anchors.fill: parent
            lage: na.chats.length ? "" : na.hat ? (na.lage === "" ? (na.sucht ? "nichts" : "leer") : na.lage) : na.lage
            satz: lage === "nichts" ? "Kein Chat" : na.hat && na.lage === "" ? "" : na.satz
        }
        Text {
            anchors.right: parent.right
            anchors.rightMargin: stil.rand
            y: parent.height - stil.fuss
            height: stil.fuss
            verticalAlignment: Text.AlignVCenter
            visible: na.seiten > 1
            text: (na.seite + 1) + " / " + na.seiten
            color: stil.grau
            font.family: stil.sans; font.pixelSize: stil.klein
        }
    }

    // ---------------------------------------------------------------- Chat
    Item {
        anchors.fill: parent
        visible: na.ansicht === "chat"
        Kopf {
            stil: na.stil
            titel: na.name
            eingabe: function() { feld.forceActiveFocus() }
            neben: na.persisch.satz || (na.lage === "fehler" ? na.satz : "")
            lage: na.laedtAeltere ? "wartet" : na.lage === "laden" || na.lage === "einrichten" ? "" : na.lage
            taten: [{ s: "arrow_left", n: "zu" }]
            onTat: na.zurListe()
        }
        Blatt {
            id: blatt
            x: stil.rand
            y: stil.kopf + 28
            width: stil.spalte(parent.width - 2 * stil.rand, 1240)
            height: unten.y - y - 28
            abstand: 14
            amEnde: true
            Repeater {
                model: na.frueher.concat(na.verlauf)
                Item {
                    id: ein
                    required property var modelData
                    required property int index
                    readonly property var davor: index > 0 ? (index - 1 < na.frueher.length ? na.frueher[index - 1] : na.verlauf[index - 1 - na.frueher.length]) : null
                    readonly property bool ich: modelData.ich
                    // Zeit und Name nur, wo etwas Neues beginnt
                    readonly property bool kopf: !davor || davor.ich !== ich || davor.von !== modelData.von || davor.zeit.substr(0, 13) !== modelData.zeit.substr(0, 13)
                    readonly property string inhalt: modelData.art === "text" || modelData.text ? modelData.text
                        : modelData.art === "sprache" ? "Sprachnachricht" + (modelData.dauer ? "  " + modelData.dauer : "")
                        : modelData.art === "video" ? "Video" + (modelData.dauer ? "  " + modelData.dauer : "")
                        : modelData.art === "gesperrt" ? "Noch nicht lesbar" : modelData.art === "bild" ? "" : "Datei"
                    width: blatt.width
                    height: spalte.height
                    Column {
                        id: spalte
                        x: ein.ich ? parent.width - width : 0
                        width: Math.round(parent.width * 0.74)
                        spacing: 4
                        Text {
                            visible: ein.kopf
                            topPadding: ein.index > 0 ? 14 : 0
                            anchors.right: ein.ich ? parent.right : undefined
                            text: (ein.modelData.von && ein.modelData.von !== na.name ? ein.modelData.von + "  ·  " : "") + (ein.modelData.zeit.substr(0, 10) === stil.iso(new Date()) ? "" : stil.wann(ein.modelData.zeit) + " ") + ein.modelData.zeit.substr(11, 5)
                            textFormat: Text.PlainText
                            color: stil.grau
                            font.family: stil.schrift(ein.modelData.von, stil.sans)
                            font.pixelSize: 24
                        }
                        Image {
                            visible: ein.modelData.art === "bild"
                            anchors.right: ein.ich ? parent.right : undefined
                            width: 560; height: visible ? 420 : 0
                            horizontalAlignment: ein.ich ? Image.AlignRight : Image.AlignLeft
                            fillMode: Image.PreserveAspectFit
                            asynchronous: true
                            source: visible ? na.netz.bote + "/z/nachrichten/bild?id=" + encodeURIComponent(na.offen) + "&nachricht=" + encodeURIComponent(ein.modelData.id) : ""
                            Image { anchors.centerIn: parent; visible: parent.status !== Image.Ready; source: "qrc:/ark/icons/" + (parent.status === Image.Error ? "warning_circle" : "clock"); sourceSize.width: 48; sourceSize.height: 48 }
                        }
                        Text {
                            id: wort
                            visible: text !== ""
                            anchors.right: ein.ich ? parent.right : undefined
                            width: Math.min(implicitWidth, parent.width)
                            text: stil.gerichtet(ein.inhalt, ein.modelData.rtl)
                            textFormat: Text.PlainText
                            wrapMode: Text.Wrap
                            color: ein.modelData.art === "text" || ein.modelData.text ? "black" : stil.grau
                            horizontalAlignment: ein.modelData.rtl ? Text.AlignRight : Text.AlignLeft
                            font.family: ein.modelData.rtl ? stil.persisch : stil.schrift(ein.inhalt, stil.sans)
                            font.pixelSize: 32
                            lineHeight: 46; lineHeightMode: Text.FixedHeight
                        }
                    }
                }
            }
        }
        MouseArea { x: blatt.x; y: blatt.y; width: blatt.width / 3; height: blatt.height; onClicked: na.zurueck() }
        MouseArea { x: blatt.x + blatt.width * 2 / 3; y: blatt.y; width: blatt.width / 3; height: blatt.height; onClicked: blatt.vor() }
        Zustand {
            stil: na.stil
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: blatt.top
            anchors.bottom: blatt.bottom
            lage: na.hatChat ? "" : na.lage === "" ? "laden" : na.lage
            satz: na.satz
        }
        Text {
            anchors.right: parent.right
            anchors.rightMargin: stil.rand
            anchors.bottom: unten.top
            anchors.bottomMargin: 8
            visible: blatt.seiten > 1
            text: (blatt.seite + 1) + " / " + blatt.seiten
            color: stil.grau
            font.family: stil.sans; font.pixelSize: stil.klein
        }
        Item {
            id: unten
            x: stil.rand
            width: parent.width - 2 * stil.rand
            height: Math.max(96, rahmen.height + 44)
            y: parent.height - height - 24 - (spicker.visible ? spicker.height + 20 : 0)
            Rectangle { width: parent.width; height: stil.linie; color: "black" }
            Item {
                id: rahmen
                readonly property int zh: Math.max(30, Math.round(feld.cursorRectangle.height))
                y: 24
                width: parent.width - 280
                height: Math.min(6, Math.max(1, feld.lineCount)) * zh
                clip: true
                Zeichenart { id: art; anchors.fill: parent }
                TextEdit {
                    id: feld
                    width: parent.width
                    y: -Math.floor(cursorRectangle.y / rahmen.height) * rahmen.height
                    focus: na.ansicht === "chat"
                    readOnly: na.sendet
                    textFormat: TextEdit.PlainText
                    wrapMode: TextEdit.Wrap
                    font.family: stil.schrift(text, stil.sans)
                    font.pixelSize: 32
                    cursorDelegate: Rectangle { width: 2; color: "black"; visible: feld.activeFocus }
                    onTextChanged: { art.tippt(); if (na.lage === "fehler") na.lage = ""; if (na.ansicht === "chat") na.merke() }
                    Keys.onPressed: function(ev) {
                        const k = stil.taste(ev)
                        ev.accepted = true
                        if (na.persisch.taste(ev, feld)) return
                        if (k === Qt.Key_Return || k === Qt.Key_Enter) {
                            if (ev.modifiers & Qt.ShiftModifier) feld.insert(feld.cursorPosition, "\n")
                            else na.los()
                        } else if (k === Qt.Key_Up && feld.cursorRectangle.y < 4) na.zurueck()
                        else if (k === Qt.Key_Down && feld.cursorRectangle.y + feld.cursorRectangle.height > feld.contentHeight - 4) blatt.vor()
                        else ev.accepted = false
                    }
                }
            }
            MouseArea { width: parent.width - 280; height: parent.height; z: -1; onClicked: feld.forceActiveFocus() }
            Row {
                anchors.right: parent.right
                anchors.rightMargin: -20
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 4
                Persischknoepfe { persisch: na.persisch; feld: feld }
                Knopf { symbol: "send"; enabled: !na.sendet && !na.persisch.laeuft; onGetippt: na.los() }
            }
        }
        Tastatur {
            id: spicker
            visible: na.persisch.spicker
            stil: na.stil
            width: stil.spalte(parent.width - 2 * stil.rand, 1240)
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 16
            onGetippt: function(z) { feld.forceActiveFocus(); na.persisch.setzeEin(feld, z) }
        }
    }
}
