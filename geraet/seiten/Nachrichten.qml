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
    property var verlauf: []                // alles Bekannte dieses Chats, alt nach neu
    property string vor: ""                 // Marke für noch Älteres
    property bool neuesUnten: false         // Neues ist da, wird aber erst auf der letzten Seite gezeigt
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
    // Im Chat nur den Chat: die Liste dahinter lädt, wenn sie wieder zu sehen ist
    function frisch() { if (ansicht === "chat") ladeChat(); else lade() }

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
        zeilen.clear()
        vor = ""
        bildChat = ""
        hatChat = false
        neuesUnten = false
        rolle.merk = 0
        rolle.amEnde = true
        lage = ""
        ansicht = "chat"
        feld.text = entwuerfe[offen] || ""
        feld.cursorPosition = feld.text.length
        feld.forceActiveFocus()
        ladeChat()
    }
    // Fügt die neueste Seite an das Bekannte an. true: kein Anschluss (oder erster Stand), der Verlauf beginnt neu.
    function nimm(neu) {
        const da = {}, texte = {}
        for (const m of neu) { da[m.id] = true; if (m.ich) texte[m.text] = true }
        // eben Gesendetes bleibt stehen, auch wenn diese Antwort noch von vorher stammt
        const eben = verlauf.filter(function(m) { return m.eben && Date.now() - m.eben < 60000 && !da[m.id] && !(m.id === "neu" && texte[m.text]) })
        const alt = verlauf.filter(function(m) { return !m.eben })
        const i0 = alt.findIndex(function(m) { return da[m.id] })
        verlauf = (i0 < 0 ? [] : alt.slice(0, i0)).concat(neu, eben)
        return i0 < 0
    }
    function minuten(z) { return z ? new Date(+z.substr(0, 4), +z.substr(5, 2) - 1, +z.substr(8, 2), +z.substr(11, 2), +z.substr(14, 2)).getTime() / 60000 : 0 }
    readonly property var monate: ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
    function tagwort(z) {
        const t = z.substr(0, 10), jetzt = new Date(), g = new Date(jetzt.getFullYear(), jetzt.getMonth(), jetzt.getDate() - 1)
        if (t === stil.iso(jetzt)) return "Heute"
        if (t === stil.iso(g)) return "Gestern"
        const d = stil.tag(t)
        return ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"][d.getDay()] + "., " + d.getDate() + ". " + monate[d.getMonth()] + (d.getFullYear() !== jetzt.getFullYear() ? " " + d.getFullYear() : "")
    }
    // Bringt die Zeilen auf den Stand des Verlaufs und fasst dabei nur an, was sich geändert hat:
    // unveränderte Nachrichten behalten ihre Fläche und werden nicht neu gezeichnet.
    function zeige() {
        const l = verlauf, r = []
        for (let i = 0; i < l.length; i++) {
            const m = l[i], d = i > 0 ? l[i - 1] : null, n = i + 1 < l.length ? l[i + 1] : null
            const tag = !d || d.zeit.substr(0, 10) !== m.zeit.substr(0, 10)
            const eng = !tag && d.ich === m.ich && d.von === m.von && minuten(m.zeit) - minuten(d.zeit) < 10
            const weiter = n !== null && n.zeit.substr(0, 10) === m.zeit.substr(0, 10) && n.ich === m.ich && n.von === m.von && minuten(n.zeit) - minuten(m.zeit) < 10
            r.push({ mid: m.id, j: JSON.stringify(m), tag: tag ? tagwort(m.zeit) : "", kopf: !eng && !m.ich && m.von !== "" && m.von !== name, eng: eng, fuss: !weiter })
        }
        if (zeilen.count && r.length) {
            const erste = zeilen.get(0).mid
            const p = r.findIndex(function(x) { return x.mid === erste })
            if (p > 0) zeilen.insert(0, r.slice(0, p))       // Älteres kommt davor, das Übrige bleibt
        }
        for (let i = 0; i < r.length; i++) {
            if (i >= zeilen.count) { zeilen.append(r[i]); continue }
            const z = zeilen.get(i), x = r[i]
            if (z.mid !== x.mid || z.j !== x.j || z.tag !== x.tag || z.kopf !== x.kopf || z.eng !== x.eng || z.fuss !== x.fuss) zeilen.set(i, x)
        }
        if (zeilen.count > r.length) zeilen.remove(r.length, zeilen.count - r.length)
        neuesUnten = false
    }
    function ladeChat() {
        const id = offen
        netz.lade("nachrichten/chat?id=" + encodeURIComponent(id), bildChat, function(o, b, live) {
            if (id !== offen) return
            bildChat = b
            const neuAn = nimm(o.nachrichten || [])
            if (neuAn) vor = o.vor || ""
            hatChat = true
            // Wer zurückgeblättert hat, liest: die Seite bleibt stehen, ein Pfeil im Kopf meldet das Neue
            if (rolle.amEnde || neuAn || !zeilen.count) zeige(); else neuesUnten = true
            if (live) melde()
        }, function(l, s) {
            if (id !== offen) return
            if (!sendet) { lage = l; satz = s }
            if (l === "") { melde(); warte() }
            else if (l !== "einrichten") spaeter.restart()
        })
    }
    function melde() {
        if (!aktiv || ansicht !== "chat" || !rolle.amEnde) return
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
        const id = offen
        netz.hole("/z/nachrichten/chat?id=" + encodeURIComponent(id) + "&vor=" + encodeURIComponent(vor), function(s, o) {
            laedtAeltere = false
            if (id !== offen) return
            if (s !== 200 || !o) { lage = s === 0 || s === 503 ? "netz" : "fehler"; return }
            vor = o.vor || ""
            const da = {}
            for (const m of verlauf) da[m.id] = true
            const mehr = (o.nachrichten || []).filter(function(m) { return !da[m.id] })
            if (!mehr.length) return
            rolle.amEnde = false
            rolle.merk = rolle.seiten
            verlauf = mehr.concat(verlauf)
            zeige()
        })
    }
    function zurueck() { if (!rolle.zurueck()) aeltere() }
    function weiter() { if (rolle.vor() && rolle.amEnde) { if (neuesUnten) zeige(); melde() } }
    function zumEnde() { rolle.amEnde = true; rolle.seite = rolle.seiten - 1; if (neuesUnten) zeige(); melde() }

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
                verlauf = verlauf.concat([{ id: o && o.id || "neu", zeit: stil.iso(new Date()) + "T" + stil.zwei(new Date().getHours()) + ":" + stil.zwei(new Date().getMinutes()), von: "", ich: true, art: "text", text: t, rtl: stil.rtl(t), eben: Date.now() }])
                bildChat = "x"
                rolle.amEnde = true
                zeige()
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
            else if (k === Qt.Key_PageDown) weiter()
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
        // Feste Zeilen, die ihren Chat nachschlagen: ändert sich die Liste, zeichnet nur die Zeile neu, deren Inhalt anders ist
        Repeater {
            model: na.je
            Item {
                id: zeile
                required property int index
                readonly property int nr: na.seite * na.je + index
                readonly property var leer: ({ name: "", zeile: "", zeit: "", neu: 0 })
                readonly property var modelData: na.chats[nr] || leer
                visible: nr < na.chats.length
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
    ListModel { id: zeilen }
    Item {
        anchors.fill: parent
        visible: na.ansicht === "chat"
        Kopf {
            stil: na.stil
            titel: na.name
            eingabe: function() { feld.forceActiveFocus() }
            neben: na.persisch.satz || (na.lage === "fehler" ? na.satz : rolle.seiten > 1 ? (rolle.seite + 1) + " / " + rolle.seiten : "")
            lage: na.laedtAeltere ? "wartet" : na.lage === "laden" || na.lage === "einrichten" ? "" : na.lage
            taten: na.neuesUnten ? [{ s: "arrow_down", n: "ende" }, { s: "arrow_left", n: "zu" }] : [{ s: "arrow_left", n: "zu" }]
            onTat: function(n) { if (n === "ende") na.zumEnde(); else na.zurListe() }
        }
        // Der Verlauf, seitenweise und vom Ende her geteilt: das Neueste steht immer direkt über dem Feld.
        Item {
            id: rolle
            x: stil.rand
            y: stil.kopf + 8
            width: parent.width - 2 * stil.rand
            height: unten.y - y - 20
            clip: true
            property int seite: 0
            property var anfaenge: [0]
            property var enden: [0]
            property bool ersteOben: false      // die älteste Seite füllt sich von oben, statt als Rest unten zu hängen
            readonly property int seiten: anfaenge.length
            property bool amEnde: true
            property int merk: 0                // Seitenzahl vor dem Nachladen von Älterem
            readonly property int i: Math.min(seite, seiten - 1)
            readonly property bool oben: ersteOben && i === 0
            readonly property int breit: Math.min(1000, Math.round(width * (width < 1500 ? 0.78 : 0.62)))

            onHeightChanged: ordne()
            onWidthChanged: ordne()
            function vor() { if (seite < seiten - 1) { seite++; if (seite === seiten - 1) amEnde = true; return true } return false }
            function zurueck() { if (seite > 0) { amEnde = false; seite--; return true } return false }
            function ordne() {
                const h = height
                if (h <= 0) return
                const st = [], k = spalte.children
                for (let n = 0; n < k.length; n++) {
                    const c = k[n]
                    if (c.zh === undefined || !c.visible || c.height <= 0) continue
                    if (c.height <= h) { st.push([c.y, c.y + c.height]); continue }
                    // länger als eine Seite: zwischen den Zeilen teilen
                    let o = c.y, u = c.y + c.ab + c.zh
                    const ende = c.y + c.height
                    while (u + c.zh <= ende - 12) { st.push([o, u]); o = u; u += c.zh }
                    st.push([o, ende])
                }
                const a = [], e = []
                for (let n = st.length - 1; n >= 0;) {
                    const ende = st[n][1]
                    let j = n
                    while (j > 0 && ende - st[j - 1][0] <= h) j--
                    a.unshift(st[j][0]); e.unshift(ende)
                    n = j - 1
                }
                if (!a.length) { a.push(0); e.push(0) }
                if (a.length > 1) {
                    let j = 0
                    while (j + 1 < st.length && st[j + 1][1] - st[0][0] <= h) j++
                    a[0] = st[0][0]; e[0] = st[j][1]
                }
                ersteOben = a.length > 1
                anfaenge = a
                enden = e
                // Nach dem Nachladen die Seite vor der bisher ältesten zeigen. War es die einzige, steht sie jetzt am Schluss.
                if (merk > 0) { seite = Math.max(0, a.length - merk - (merk === 1 ? 1 : 0)); amEnde = seite === a.length - 1; merk = 0 }
                else if (amEnde || seite > a.length - 1) seite = a.length - 1
            }

            Column {
                id: spalte
                width: parent.width
                y: rolle.oben ? -rolle.anfaenge[rolle.i] : rolle.height - rolle.enden[rolle.i]
                onPositioningComplete: rolle.ordne()
                Repeater {
                    model: zeilen
                    Item {
                        id: ein
                        required property string mid
                        required property string j
                        required property string tag
                        required property bool kopf
                        required property bool eng
                        required property bool fuss
                        readonly property var m: JSON.parse(j)
                        readonly property bool ich: m.ich
                        readonly property bool bild: m.art === "bild"
                        readonly property bool echt: m.art === "text" || !!m.text
                        readonly property string inhalt: echt ? m.text
                            : m.art === "sprache" ? "Sprachnachricht" + (m.dauer ? "  " + m.dauer : "")
                            : m.art === "video" ? "Video" + (m.dauer ? "  " + m.dauer : "")
                            : m.art === "gesperrt" ? "Noch nicht lesbar" : bild ? "" : "Datei"
                        readonly property int zh: 46
                        readonly property int ab: blase.y + innen.y
                        width: spalte.width
                        height: blase.y + blase.height
                        Text {
                            id: datum
                            visible: ein.tag !== ""
                            width: parent.width
                            height: visible ? 80 : 0
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                            text: ein.tag
                            color: stil.grau
                            font.family: stil.sans; font.pixelSize: 24
                        }
                        Text {
                            id: wer
                            visible: ein.kopf
                            x: 2
                            y: datum.height + (ein.tag !== "" ? 0 : 26)
                            height: visible ? 38 : 0
                            width: rolle.breit
                            elide: Text.ElideRight
                            maximumLineCount: 1
                            text: ein.m.von
                            textFormat: Text.PlainText
                            font.family: stil.schrift(text, stil.sans)
                            font.pixelSize: 24
                            font.weight: Font.DemiBold
                        }
                        Rectangle {
                            id: blase
                            x: ein.ich ? parent.width - width : 0
                            y: ein.kopf ? wer.y + wer.height : datum.height + (ein.tag !== "" ? 0 : ein.eng ? 8 : 26)
                            width: innen.width + 2 * innen.x
                            height: innen.height + 2 * innen.y
                            radius: 20
                            color: ein.ich ? "#e4e4e4" : "white"
                            border.width: ein.ich ? 0 : stil.linie
                            border.color: "black"
                            Column {
                                id: innen
                                x: ein.bild && ein.inhalt === "" ? 12 : 24; y: ein.bild ? 12 : 13
                                spacing: 8
                                Image {
                                    id: foto
                                    visible: ein.bild
                                    // Die Höhe steht fest, damit beim Eintreffen des Bildes nichts verrutscht
                                    height: visible ? 300 : 0
                                    width: status === Image.Ready && implicitHeight > 0 ? Math.max(120, Math.min(560, Math.round(implicitWidth * 300 / implicitHeight))) : 400
                                    fillMode: Image.PreserveAspectFit
                                    asynchronous: true
                                    source: visible ? na.netz.bote + "/z/nachrichten/bild?id=" + encodeURIComponent(na.offen) + "&nachricht=" + encodeURIComponent(ein.mid) : ""
                                    Image { anchors.centerIn: parent; visible: parent.status !== Image.Ready; source: "qrc:/ark/icons/" + (parent.status === Image.Error ? "warning_circle" : "clock"); sourceSize.width: 48; sourceSize.height: 48 }
                                }
                                Text {
                                    id: wort
                                    visible: text !== ""
                                    width: Math.min(implicitWidth, rolle.breit - 2 * innen.x)
                                    text: stil.gerichtet(ein.inhalt, ein.m.rtl)
                                    textFormat: Text.PlainText
                                    wrapMode: Text.Wrap
                                    color: ein.echt ? "black" : stil.grau
                                    horizontalAlignment: ein.m.rtl ? Text.AlignRight : Text.AlignLeft
                                    font.family: ein.m.rtl ? stil.persisch : stil.schrift(ein.inhalt, stil.sans)
                                    font.pixelSize: 32
                                    lineHeight: ein.zh; lineHeightMode: Text.FixedHeight
                                }
                            }
                        }
                        Text {
                            visible: ein.fuss
                            x: ein.ich ? blase.x - width - 16 : blase.x + blase.width + 16
                            anchors.bottom: blase.bottom
                            anchors.bottomMargin: 10
                            text: ein.m.zeit.substr(11, 5)
                            color: stil.grau
                            font.family: stil.sans; font.pixelSize: 22
                        }
                    }
                }
            }
            Rectangle {
                // deckt ab, was von der Nachbarseite hereinragt
                readonly property int voll: rolle.enden[rolle.i] - rolle.anfaenge[rolle.i]
                y: rolle.oben ? voll : 0
                width: parent.width
                height: Math.max(0, parent.height - voll)
                color: "white"
            }
        }
        MouseArea { x: rolle.x; y: rolle.y; width: rolle.width / 3; height: rolle.height; onClicked: na.zurueck() }
        MouseArea { x: rolle.x + rolle.width * 2 / 3; y: rolle.y; width: rolle.width / 3; height: rolle.height; onClicked: na.weiter() }
        Zustand {
            stil: na.stil
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: rolle.top
            anchors.bottom: rolle.bottom
            lage: na.hatChat ? "" : na.lage === "" ? "laden" : na.lage
            satz: na.satz
        }
        Item {
            id: unten
            x: stil.rand
            width: parent.width - 2 * stil.rand
            height: rahmen.height + 40
            y: parent.height - height - 20 - (spicker.visible ? spicker.height + 20 : 0)
            Rectangle { width: parent.width; height: stil.linie; color: "black" }
            Item {
                id: rahmen
                readonly property int zh: Math.max(30, Math.round(feld.cursorRectangle.height))
                y: 20
                width: parent.width - 280
                // Zwei Zeilen sind immer frei: erst ab der dritten rückt der Verlauf, und nur dann zeichnet er neu
                height: Math.min(6, Math.max(2, feld.lineCount)) * zh
                clip: true
                Zeichenart { id: art; anchors.fill: parent; ziel: feld }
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
                        else if (k === Qt.Key_Down && feld.cursorRectangle.y + feld.cursorRectangle.height > feld.contentHeight - 4) na.weiter()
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
