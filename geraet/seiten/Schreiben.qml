import QtQuick

// Mail schreiben: neu mit Empfänger und Betreff, oder als Antwort. Anhänge sind Texte und PDFs vom Gerät.
FocusScope {
    id: sch
    required property Stil stil
    required property Netz netz
    required property Persisch persisch
    property string antwortAuf             // id der Mail, leer: neue Mail
    property bool alle: false              // Antwort an alle Beteiligten
    property string weiter                 // id der Mail, die weitergeleitet wird
    property string fach                   // unter diesem Namen liegt der Entwurf
    property string titel
    property string adresse                // Antwort: wohin, neu: von wo
    property bool signiert: false
    property var adressen: []              // [{ name, adresse }], die häufigsten zuerst
    property var anhaenge: []              // [{ id, name, art: "text"|"pdf"|"mail", als: "pdf"|"docx", groesse }], "mail": mit nr aus der weitergeleiteten
    property bool waehlt: false
    property string lage: ""
    property string satz: ""
    signal zu(var entwurf)
    signal verwirf(var entwurf)
    signal getippt(var entwurf)            // der Stand beim Schreiben, damit er einen Neustart übersteht
    property bool bereit: false
    function melde() { if (bereit && lage !== "wartet") getippt(entwurf()) }
    signal hinaus(string wie, string hinweis)

    readonly property bool frisch: antwortAuf === ""
    readonly property bool eng: width < 1500   // hochkant: die Adresse steht unter der Titelzeile, nicht neben sieben Knöpfen
    readonly property var form: /^[^\s@<>,;:"()\[\]]+@[a-z0-9-]+(\.[a-z0-9-]+)+$/i

    function beginne(e) {
        if (e) {
            anfeld.text = e.an
            betrefffeld.text = e.betreff
            feld.text = e.text
            anhaenge = e.anhaenge
        }
        if (frisch && !anfeld.text) anfeld.forceActiveFocus()
        else feld.forceActiveFocus()
        bereit = true
    }
    // Während die Mail hinausgeht, bleibt die Seite stehen: sonst käme die Bestätigung nie an und sie ginge ein zweites Mal hinaus
    function entwurf() { return { fach: fach, an: anfeld.text, betreff: betrefffeld.text, text: feld.text, anhaenge: anhaenge } }
    function schliesse() { if (lage !== "wartet") zu(entwurf()) }
    function klage(t, wohin) { lage = "fehler"; satz = t; if (wohin) wohin.forceActiveFocus() }
    function los() {
        if (lage === "wartet") return
        const ziele = anfeld.text.split(/[\s,;]+/).filter(function(a) { return a !== "" })
        if (frisch) {
            if (!ziele.length) return klage("", anfeld)
            for (const z of ziele) if (!form.test(z)) return klage(z, anfeld)
        }
        if (!feld.text.trim() && !anhaenge.length && !weiter) return klage("", feld)
        lage = "wartet"
        satz = ""
        const o = { text: feld.text.trim(), anhaenge: anhaenge.filter(function(a) { return a.art !== "mail" }).map(function(a) { return { id: a.id, art: a.als } }) }
        o.entwurf = entwurf()   // kommt zurück, falls die Mail später abgelehnt wird
        if (frisch) { o.an = ziele.join(", "); o.betreff = betrefffeld.text.trim() }
        else { o.id = antwortAuf; o.alle = alle }
        if (weiter) {
            o.weiter = weiter
            o.mit = anhaenge.filter(function(a) { return a.art === "mail" }).map(function(a) { return a.nr })
        }
        netz.sende("/post/senden", o, function(s, a) {
            if (!sch) return
            if (s === 200 || s === 202) { sch.lage = ""; sch.hinaus(s === 202 ? "wartet" : "ok", a && a.hinweis ? a.hinweis : "") }
            else if (s === 0 || s === 503) sch.lage = "netz"
            else sch.klage(a && a.fehler ? a.fehler : "")
        }, 420000)   // große Anhänge brauchen unterwegs Minuten
    }
    function nimm(liste) {
        anhaenge = liste
        waehlt = false
        if (frisch && !betrefffeld.text && liste.length) betrefffeld.text = liste[0].name
        feld.forceActiveFocus()
    }
    function waehle() { if (lage !== "wartet") waehlt = true }
    function ohne(i) { if (lage === "wartet") return;  anhaenge = anhaenge.filter(function(_, n) { return n !== i }) }
    function wechsle(i) {
        if (lage === "wartet") return
        anhaenge = anhaenge.map(function(a, n) { return n === i && a.art === "text" ? Object.assign({}, a, { als: a.als === "pdf" ? "docx" : "pdf" }) : a })
    }
    onAnhaengeChanged: { if (lage === "fehler") lage = ""; melde() }

    // Vorschläge zum Wort, das gerade im Empfängerfeld steht
    property int vorwahl: 0
    readonly property string wort: {
        const t = anfeld.text.split(/[\s,;]+/)
        return anfeld.activeFocus ? t[t.length - 1].toLowerCase() : ""
    }
    readonly property var vorschlaege: {
        const w = wort, vorn = [], sonst = []
        if (!w) return []
        for (const a of adressen) {
            if (a.adresse === w) return []
            const n = a.name.toLowerCase()
            if (a.adresse.indexOf(w) === 0 || (" " + n).indexOf(" " + w) >= 0) vorn.push(a)
            else if (a.adresse.indexOf(w) > 0 || n.indexOf(w) >= 0) sonst.push(a)
            if (vorn.length === 5) break
        }
        return vorn.concat(sonst).slice(0, 5)
    }
    onVorschlaegeChanged: vorwahl = 0
    function setzeEin(i) {
        const v = vorschlaege[i]
        if (!v) return false
        anfeld.text = anfeld.text.replace(/[^\s,;]*$/, "") + v.adresse + ", "
        anfeld.cursorPosition = anfeld.text.length
        return true
    }

    Keys.onPressed: function(ev) {
        ev.accepted = true
        if (stil.taste(ev) === Qt.Key_Escape) schliesse()
        else if ((ev.key === Qt.Key_Return || ev.key === Qt.Key_Enter) && stil.strg(ev)) los()
        else if (ev.key === Qt.Key_D && stil.strg(ev)) waehle()
        else ev.accepted = false
    }

    component Feld: Item {
        id: zeile
        property string name
        property alias text: ein.text
        property alias cursorPosition: ein.cursorPosition
        property alias eingabe: ein
        signal weiter()
        width: parent ? parent.width : 0
        height: 88
        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: zeile.name
            color: sch.stil.grau
            font.family: sch.stil.sans
            font.pixelSize: sch.stil.klein
        }
        Item {
            x: 130
            width: parent.width - x
            height: parent.height
            clip: true
            Zeichenart { id: schnell; anchors.fill: parent; ziel: ein }
            TextInput {
                id: ein
                anchors.fill: parent
                focus: true
                readOnly: sch.lage === "wartet"
                verticalAlignment: TextInput.AlignVCenter
                font.family: sch.stil.schrift(text, sch.stil.sans)
                font.pixelSize: 32
                cursorDelegate: Rectangle { width: 2; color: "black"; visible: ein.activeFocus }
                Keys.onPressed: function(ev) { ev.accepted = zeile.name !== "An" && sch.persisch.taste(ev, ein) }
                onTextChanged: { schnell.tippt(); if (sch.lage === "fehler") sch.lage = ""; sch.melde() }
            }
        }
        Rectangle { width: parent.width; height: sch.stil.linie; anchors.bottom: parent.bottom; color: sch.stil.grau }
    }

    Kopf {
        id: oben
        stil: sch.stil
        symbol: sch.signiert ? "calligraphy_pen" : sch.weiter ? "arrow_bend_up_right" : sch.frisch ? "text_edit" : "arrow_bend_up_left"   // Feder: geht mit Signatur hinaus
        titel: sch.titel
        // Hochkant nehmen sieben Knöpfe dem Titel den Platz: die Adresse steht dann als eigene Zeile darunter
        neben: sch.persisch.satz ? sch.persisch.satz : sch.lage === "fehler" && sch.satz ? sch.satz : sch.eng ? "" : sch.adresse
        lage: sch.lage
        gewaehlt: sch.persisch.an ? "tasten" : ""
        eingabe: function() { if (!anzeile.activeFocus && !betreffzeile.activeFocus) feld.forceActiveFocus() }
        taten: [{ s: "arrow_left", n: "zu", aus: sch.lage === "wartet" }, { s: "trashcan", n: "verwirf", aus: sch.lage === "wartet" }, { s: sch.persisch.laeuft ? "clock" : "language", n: "schrift" }, { s: "keyboard", n: "tasten", z: "فا" }, { s: "page_add", n: "anhang", aus: sch.lage === "wartet" }, { s: "send", n: "los", aus: sch.lage === "wartet" }]
        onTat: function(n) {
            if (n === "los") sch.los()
            else if (n === "verwirf") sch.verwirf(sch.entwurf())
            else if (n === "anhang") sch.waehle()
            else if (n === "schrift") { feld.forceActiveFocus(); sch.persisch.wandle(feld) }
            else if (n === "tasten") sch.persisch.schalte()
            else sch.schliesse()
        }
    }
    Column {
        id: angaben
        x: stil.rand
        y: stil.kopf
        width: stil.spalte(parent.width - 2 * stil.rand, 1120)
        Text {
            visible: sch.eng && sch.adresse !== ""
            width: parent.width
            height: 64
            verticalAlignment: Text.AlignVCenter
            text: sch.adresse
            elide: Text.ElideRight
            maximumLineCount: 1
            textFormat: Text.PlainText
            color: stil.grau
            font.family: stil.sans
            font.pixelSize: stil.klein
        }
        FocusScope {
            id: anfeld
            property alias text: anzeile.text
            property alias cursorPosition: anzeile.cursorPosition
            visible: sch.frisch
            width: parent.width
            height: anzeile.height
            Feld { id: anzeile; name: "An" }
            Keys.onPressed: function(ev) {
                const da = sch.vorschlaege.length
                ev.accepted = true
                if (stil.strg(ev)) ev.accepted = false
                else if (da && ev.key === Qt.Key_Down) sch.vorwahl = Math.min(da - 1, sch.vorwahl + 1)
                else if (da && ev.key === Qt.Key_Up) sch.vorwahl = Math.max(0, sch.vorwahl - 1)
                else if (ev.key === Qt.Key_Return || ev.key === Qt.Key_Enter || ev.key === Qt.Key_Tab) { if (!sch.setzeEin(sch.vorwahl)) betrefffeld.forceActiveFocus() }
                else if (ev.key === Qt.Key_Down) betrefffeld.forceActiveFocus()
                else ev.accepted = false
            }
        }
        FocusScope {
            id: betrefffeld
            property alias text: betreffzeile.text
            visible: sch.frisch
            width: parent.width
            height: betreffzeile.height
            Feld { id: betreffzeile; name: "Betreff" }
            Keys.onPressed: function(ev) {
                ev.accepted = true
                if (stil.strg(ev)) ev.accepted = false
                else if (ev.key === Qt.Key_Return || ev.key === Qt.Key_Enter || ev.key === Qt.Key_Tab || ev.key === Qt.Key_Down) feld.forceActiveFocus()
                else if (ev.key === Qt.Key_Backtab || ev.key === Qt.Key_Up) anfeld.forceActiveFocus()
                else ev.accepted = false
            }
        }
        Flow {
            visible: sch.anhaenge.length > 0
            width: parent.width
            topPadding: 20
            spacing: 16
            Repeater {
                model: sch.anhaenge
                Rectangle {
                    id: marke
                    required property var modelData
                    required property int index
                    width: innen.width + 20
                    height: 88
                    radius: 8
                    border.width: 2
                    Row {
                        id: innen
                        x: 20
                        height: parent.height
                        spacing: 14
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            width: Math.min(implicitWidth, 420)
                            text: marke.modelData.name
                            textFormat: Text.PlainText
                            elide: Text.ElideRight
                            maximumLineCount: 1
                            font.family: stil.schrift(text, stil.sans)
                            font.pixelSize: 28
                        }
                        Text {
                            anchors.verticalCenter: parent.verticalCenter
                            text: marke.modelData.art === "mail" ? marke.modelData.als.toUpperCase() : marke.modelData.als === "docx" ? "Word" : "PDF"
                            font.family: stil.sans
                            font.pixelSize: stil.klein
                            font.underline: marke.modelData.art === "text"
                            color: stil.grau
                            MouseArea { x: -14; y: -26; width: parent.width + 20; height: marke.height; onClicked: sch.wechsle(marke.index) }
                        }
                        Knopf { mass: 32; symbol: "x"; onGetippt: sch.ohne(marke.index) }
                    }
                }
            }
        }
    }
    Item {
        id: rahmen
        x: stil.rand
        y: angaben.y + (angaben.height > 0 ? angaben.height : 0) + (sch.frisch || sch.anhaenge.length ? 28 : 40)
        width: angaben.width
        readonly property int zh: Math.max(30, Math.round(feld.cursorRectangle.height))
        height: Math.max(1, Math.floor((parent.height - y - (spicker.visible ? spicker.height + 48 : stil.fuss)) / zh)) * zh
        clip: true
        Zeichenart { id: art; anchors.fill: parent; ziel: feld }
        MouseArea { anchors.fill: parent; onClicked: feld.forceActiveFocus() }
        TextEdit {
            id: feld
            width: parent.width
            y: -Math.floor(cursorRectangle.y / rahmen.height) * rahmen.height
            textFormat: TextEdit.PlainText
            wrapMode: TextEdit.Wrap
            readOnly: sch.lage === "wartet"
            font.family: stil.schrift(text, stil.sans)
            font.pixelSize: 32
            cursorDelegate: Rectangle { width: 2; color: "black"; visible: feld.activeFocus }
            onTextChanged: { art.tippt(); if (sch.lage === "fehler") sch.lage = ""; sch.melde() }
            Keys.onPressed: function(ev) {
                if (sch.persisch.taste(ev, feld)) ev.accepted = true
                else if ((ev.key === Qt.Key_Return || ev.key === Qt.Key_Enter) && stil.strg(ev)) { sch.los(); ev.accepted = true }
                else if (ev.key === Qt.Key_D && stil.strg(ev)) { sch.waehle(); ev.accepted = true }
                else if (sch.frisch && (ev.key === Qt.Key_Backtab || ev.key === Qt.Key_Up && feld.cursorRectangle.y < 1)) { betrefffeld.forceActiveFocus(); ev.accepted = true }
            }
        }
    }
    Tastatur {
        id: spicker
        visible: sch.persisch.spicker && !sch.waehlt
        stil: sch.stil
        width: stil.spalte(parent.width - 2 * stil.rand, 1240)
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 16
        onGetippt: function(z) { feld.forceActiveFocus(); sch.persisch.setzeEin(feld, z) }
    }
    Rectangle {
        visible: sch.vorschlaege.length > 0
        x: angaben.x
        y: angaben.y + 86
        width: angaben.width
        height: sch.vorschlaege.length * 84 + 4
        border.width: 2
        MouseArea { anchors.fill: parent }
        Repeater {
            model: sch.vorschlaege
            Item {
                id: vor
                required property var modelData
                required property int index
                x: 2; y: 2 + index * 84
                width: parent ? parent.width - 4 : 0
                height: 84
                Rectangle { visible: sch.vorwahl === vor.index; y: 14; width: 6; height: parent.height - 28; color: "black" }
                Text {
                    id: wer
                    x: 128
                    width: Math.min(implicitWidth, parent.width * 0.4)
                    anchors.verticalCenter: parent.verticalCenter
                    text: vor.modelData.name
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    maximumLineCount: 1
                    font.family: stil.schrift(text, stil.sans)
                    font.pixelSize: 30
                }
                Text {
                    x: wer.text ? wer.x + wer.width + 24 : 128
                    width: parent.width - x - 20
                    anchors.verticalCenter: parent.verticalCenter
                    text: vor.modelData.adresse
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    color: stil.grau
                    font.family: stil.sans
                    font.pixelSize: stil.klein
                }
                MouseArea { anchors.fill: parent; onClicked: { sch.setzeEin(vor.index); anfeld.forceActiveFocus() } }
            }
        }
    }
    Loader {
        anchors.fill: parent
        active: sch.waehlt
        focus: active
        onLoaded: item.forceActiveFocus()
        sourceComponent: Anhaenge {
            stil: sch.stil
            netz: sch.netz
            gewaehlt: sch.anhaenge
            onFertig: function(liste) { sch.nimm(liste) }
        }
    }
}
