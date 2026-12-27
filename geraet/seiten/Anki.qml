import QtQuick

FocusScope {
    id: anki
    required property Stil stil
    required property Netz netz
    property bool aktiv: false
    signal schliessen()

    readonly property bool quer: width > height
    property string ansicht: "stapel"     // "stapel" | "karte"
    property var stapel: []
    property string bild: ""
    property bool hat: false
    property string lage: ""
    property string satz: ""
    property int sel: 0

    // Oberstapel lassen sich einklappen; eigene Klappungen gelten sofort, auch ohne Netz
    property var geklappt: ({})
    readonly property var reihen: {
        const aus = []
        let tiefe = 99
        for (const s of stapel) {
            if ((s.ebene || 0) > tiefe) continue
            const zu = !!s.kinder && (geklappt[s.id] !== undefined ? geklappt[s.id] : !!s.zu)
            tiefe = zu ? (s.ebene || 0) : 99
            aus.push({ s: s, zu: zu })
        }
        return aus
    }
    property var deck: null               // { id, name }
    property var karten: []
    property int nr: 0
    property int rest: 0
    property bool offen: false
    property string kartenLage: ""
    property string kartenSatz: ""
    property bool vomGeraet: false        // die Karten kommen aus dem Vorrat des Boten: ist er leer, ist für heute alles gelernt
    property bool zurueckMoeglich: false
    readonly property var karte: karten[nr] || null

    onAktivChanged: {
        if (!aktiv) return
        if (ansicht === "stapel") lade()
        else if (!karten.length && deck) hole()
    }
    readonly property int je: Math.max(1, Math.floor((height - stil.kopf - stil.fuss) / 112))
    readonly property int seite: Math.floor(sel / je)
    readonly property int seiten: Math.max(1, Math.ceil(reihen.length / je))
    Component.onCompleted: if (aktiv) lade()

    function lade() {
        if (!hat) lage = "laden"
        netz.lade("anki", bild, function(o, b) {
            bild = b
            stapel = o.stapel || []
            hat = true
            if (sel >= reihen.length) sel = 0
        }, function(l, s) {
            lage = l === "" && stapel.length === 0 ? "leer" : l
            satz = s
        })
    }
    function klappe(i, zu) {
        const r = reihen[i]
        if (!r || !r.s.kinder || r.zu === zu) return
        const g = Object.assign({}, geklappt)
        g[r.s.id] = zu
        geklappt = g
        sel = i
        netz.sende("/z/anki/klappen", { stapel: r.s.id, zu: zu })
    }
    function blaettere(n) {
        const s = seite + n
        if (s >= 0 && s < seiten) sel = s * je
    }
    function links() {
        const r = reihen[sel]
        if (!r) return
        if (r.s.kinder && !r.zu) { klappe(sel, true); return }
        for (let i = sel - 1; i >= 0; i--) if ((reihen[i].s.ebene || 0) < (r.s.ebene || 0)) { sel = i; return }
    }
    function oeffne(i) {
        const s = reihen[i] ? reihen[i].s : null
        if (!s) return
        sel = i
        deck = s
        karten = []
        nr = 0
        rest = (s.neu || 0) + (s.lernen || 0) + (s.wiederholen || 0)
        offen = false
        zurueckMoeglich = false
        ansicht = "karte"
        hole()
    }
    property var erledigt: ({})           // in dieser Sitzung beantwortet, falls der Vorrat älter ist

    function hole(nurLive) {
        const id = deck.id
        kartenLage = "laden"
        const ziel = function(o, live) {
            if (!deck || deck.id !== id || ansicht !== "karte") return
            if (nr > 0 && nr < karten.length) return      // mitten im Vorrat nichts austauschen
            if (offen) return
            let k = o.karten || []
            vomGeraet = !!o.geraet
            const nun = Date.now(), vorn = karte
            // Bestätigte Antworten stehen nicht mehr in erledigt; was noch wartet, bleibt zehn Minuten draußen
            // Der Vorrat des Boten kennt jede Antwort schon, auch Lernkarten, die gleich noch einmal kommen
            if (!o.geraet) k = k.filter(function(c) { return !erledigt[c.id] || (live && nun - erledigt[c.id] > 600000) })
            // Die Karte, die schon dasteht, bleibt stehen, auch wenn die Zentrale anders reiht
            const i = vorn ? k.findIndex(function(c) { return c.id === vorn.id }) : -1
            if (i > 0) k.unshift(k.splice(i, 1)[0])
            karten = k
            rest = Math.max(o.rest || 0, k.length)
            nr = 0
        }
        const schluss = function(l, s) {
            if (!deck || deck.id !== id) return
            kartenLage = l
            kartenSatz = s
        }
        const pfad = "anki/karten?stapel=" + encodeURIComponent(id)
        if (nurLive) netz.hole("/z/" + pfad, function(s, o) {
            if (s === 200 && o) { ziel(o, true); schluss("", ""); return }
            netz.hole("/vorrat/" + pfad, function(t, v) {
                if (t === 200 && v) ziel(v, false)
                schluss(s === 0 || s === 503 ? "netz" : "fehler", o && o.fehler ? o.fehler : "")
            }, 5000)
        })
        else netz.lade(pfad, "", function(o, b, live) { ziel(o, live) }, schluss)
    }
    function bewerte(note) {
        if (!karte || !offen) return
        gib("/z/anki/antwort", { karte: karte.id, note: note, zeit: jetzt() })
    }
    function legeWeg(art) {                // "zurueckstellen" bis morgen, "aussetzen" bis auf Weiteres
        if (!karte || Date.now() - gewechselt < 600) return      // ein Doppeltipp träfe sonst die nächste Karte
        gib("/z/anki/weglegen", { karte: karte.id, art: art })
    }
    property double gewechselt: 0
    // Nach der letzten Karte erst nachladen, wenn die Antwort angekommen ist: sonst käme die Karte gleich noch einmal
    // oder eine Lernkarte, die wieder dran ist, fiele als "eben beantwortet" heraus.
    function gib(pfad, daten) {
        const id = karte.id, stapel = deck.id, ende = nr + 1 >= karten.length
        netz.sende(pfad, daten, function(s) {
            if (s === 200) delete erledigt[id]
            if (ende && deck && deck.id === stapel && ansicht === "karte" && !karten.length) hole(true)
        })
        erledigt[id] = Date.now()
        zurueckMoeglich = true
        offen = false
        gewechselt = Date.now()
        rest = Math.max(0, rest - 1)
        nr++
        if (nr >= karten.length) { karten = []; nr = 0; kartenLage = "laden" }
    }
    // Karten, die höher sind als der Platz, rücken in Schritten
    property int schub: 0
    property int ueberhang: 0
    onKarteChanged: schub = 0
    function schiebe(n) { schub = Math.max(0, Math.min(ueberhang, schub + n * 600)) }
    function jetzt() {
        const d = new Date()
        return stil.iso(d) + "T" + stil.zwei(d.getHours()) + ":" + stil.zwei(d.getMinutes()) + ":" + stil.zwei(d.getSeconds())
    }
    function nimmZurueck() {
        if (!zurueckMoeglich) return
        zurueckMoeglich = false
        const stapel = deck.id
        // Erst zurückblättern, wenn die Zentrale (oder die Warteschlange des Boten) die Antwort wirklich zurückgenommen hat
        netz.sende("/z/anki/zurueck", {}, function(s, o) {
            if (!deck || deck.id !== stapel || ansicht !== "karte") return
            if (s !== 200) {
                zurueckMoeglich = s !== 409
                kartenLage = s === 0 || s === 503 ? "netz" : "fehler"
                kartenSatz = o && o.fehler ? o.fehler : ""
                return
            }
            kartenLage = ""
            if (nr > 0 && nr <= karten.length) { nr--; rest++; offen = false; delete erledigt[karten[nr].id] }
            else { erledigt = ({}); karten = []; nr = 0; hole(true) }
        })
    }
    property bool gleicht: false
    function gleiche() {
        if (gleicht) return
        gleicht = true
        lage = "laden"
        kartenLage = "laden"
        netz.sende("/z/anki/abgleich", {}, function(s, o) {
            gleicht = false
            const l = s === 200 || s === 202 ? "" : s === 0 || s === 503 ? "netz" : "fehler"
            satz = o && o.fehler ? o.fehler : ""
            kartenSatz = satz
            lage = l
            kartenLage = l
            if (l !== "") return
            bild = ""
            lade()
            if (ansicht === "karte" && !offen) { karten = []; nr = 0; hole(true) }
        }, 180000)
    }
    function zu() {
        if (ansicht === "karte") { ansicht = "stapel"; bild = ""; lade() }        // die Zahlen sofort aus dem Vorrat
        else schliessen()
    }

    Keys.onPressed: function(ev) {
        ev.accepted = true
        const k = stil.taste(ev)
        if (ansicht === "stapel") {
            if (k === Qt.Key_Down || k === Qt.Key_Tab) sel = Math.max(0, Math.min(reihen.length - 1, sel + 1))
            else if (k === Qt.Key_Up || k === Qt.Key_Backtab) sel = Math.max(0, sel - 1)
            else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Space) oeffne(sel)
            else if (k === Qt.Key_Right) { if (reihen[sel] && reihen[sel].zu) klappe(sel, false); else oeffne(sel) }
            else if (k === Qt.Key_Left) links()
            else if (k === Qt.Key_PageUp) blaettere(-1)
            else if (k === Qt.Key_PageDown) blaettere(1)
            else if (k === Qt.Key_R) gleiche()
            else if (k === Qt.Key_Escape) schliessen()
            else ev.accepted = false
            return
        }
        if (ev.isAutoRepeat && k !== Qt.Key_Down && k !== Qt.Key_Up) return      // eine gehaltene Taste bewertet nicht in Serie
        if (k === Qt.Key_Space || k === Qt.Key_Return || k === Qt.Key_Enter) { if (karte) { if (offen && k !== Qt.Key_Space) bewerte(3); else offen = true } }
        else if (k >= Qt.Key_1 && k <= Qt.Key_4) { if (offen) bewerte(k - Qt.Key_0) }
        else if (k === Qt.Key_Down || k === Qt.Key_PageDown) schiebe(1)
        else if (k === Qt.Key_Up || k === Qt.Key_PageUp) schiebe(-1)
        else if (ev.text === "-") legeWeg("zurueckstellen")
        else if (ev.text === "@") legeWeg("aussetzen")
        else if (k === Qt.Key_Z || k === Qt.Key_Backspace) nimmZurueck()
        else if (k === Qt.Key_R) gleiche()
        else if (k === Qt.Key_Escape) zu()
        else ev.accepted = false
    }

    // ---------------------------------------------------------------- Stapel
    Item {
        anchors.fill: parent
        visible: anki.ansicht === "stapel"
        Kopf {
            stil: anki.stil
            titel: "Anki"
            neben: anki.lage === "fehler" && anki.hat ? anki.satz : ""
            lage: anki.lage === "laden" ? "wartet" : anki.lage === "netz" ? "netz" : anki.lage === "fehler" && anki.hat ? "fehler" : ""
            taten: (anki.seiten > 1 ? [{ s: "chevron_left", n: "vor", aus: anki.seite === 0 }, { s: "chevron_right", n: "nach", aus: anki.seite >= anki.seiten - 1 }] : []).concat([{ s: "rotate", n: "abgleich" }])
            onTat: function(n) { if (n === "abgleich") anki.gleiche(); else anki.blaettere(n === "vor" ? -1 : 1) }
        }
        Text {
            anchors.right: parent.right
            anchors.rightMargin: stil.rand
            y: parent.height - stil.fuss
            height: stil.fuss
            verticalAlignment: Text.AlignVCenter
            visible: anki.seiten > 1
            text: (anki.seite + 1) + " / " + anki.seiten
            color: stil.grau
            font.family: stil.sans; font.pixelSize: stil.klein
        }
        Repeater {
            model: anki.reihen.slice(anki.seite * anki.je, (anki.seite + 1) * anki.je)
            Item {
                id: zeile
                required property var modelData
                required property int index
                readonly property int nr: anki.seite * anki.je + index
                readonly property var s: modelData.s
                readonly property int links: stil.rand + 60 + (s.ebene || 0) * 56
                y: stil.kopf + index * 112
                width: anki.width
                height: 112
                Rectangle { visible: anki.sel === zeile.nr; x: stil.rand - 28; y: 22; width: 6; height: parent.height - 44; color: "black" }
                Text {
                    x: zeile.links
                    width: parent.width - zeile.links - stil.rand - 420
                    anchors.verticalCenter: parent.verticalCenter
                    text: zeile.s.kurz || zeile.s.name || ""
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    maximumLineCount: 1
                    horizontalAlignment: Text.AlignLeft
                    font.family: stil.schrift(text, stil.sans)
                    font.pixelSize: 36
                }
                Repeater {
                    // neu, lernen, wiederholen: wie in Anki drei Zahlen, die fälligen Wiederholungen fett
                    model: [zeile.s.neu || 0, zeile.s.lernen || 0, zeile.s.wiederholen || 0]
                    Text {
                        required property int modelData
                        required property int index
                        x: zeile.width - stil.rand - (3 - index) * 120
                        width: 120
                        anchors.verticalCenter: parent.verticalCenter
                        horizontalAlignment: Text.AlignRight
                        text: modelData
                        color: modelData === 0 ? stil.grau : "black"
                        font.family: stil.sans
                        font.pixelSize: 32
                    }
                }
                Rectangle { x: stil.rand; y: parent.height - 2; width: parent.width - 2 * stil.rand; height: stil.linie; color: stil.grau }
                MouseArea { anchors.fill: parent; onClicked: anki.oeffne(zeile.nr) }
                Item {
                    visible: !!zeile.s.kinder
                    x: zeile.links - 92
                    width: 92
                    height: parent.height
                    Image {
                        x: 32
                        anchors.verticalCenter: parent.verticalCenter
                        source: zeile.modelData.zu ? "qrc:/ark/icons/chevron_right" : "qrc:/ark/icons/chevron_down"
                        sourceSize.width: 40; sourceSize.height: 40
                    }
                    MouseArea { anchors.fill: parent; onClicked: anki.klappe(zeile.nr, !zeile.modelData.zu) }
                }
            }
        }
        Zustand {
            stil: anki.stil
            y: stil.kopf
            width: parent.width
            height: parent.height - stil.kopf
            lage: anki.stapel.length > 0 || anki.lage === "laden" ? "" : anki.lage
            satz: anki.lage === "leer" ? "" : anki.satz
        }
    }

    // ---------------------------------------------------------------- Karte
    Loader {
        anchors.fill: parent
        active: anki.ansicht === "karte"
        sourceComponent: Item {
            id: kv
            readonly property var k: anki.karte
            readonly property int leiste: 124
            Kopf {
                stil: anki.stil
                titel: anki.deck ? anki.deck.kurz || anki.deck.name : ""
                neben: anki.kartenLage === "fehler" && anki.kartenSatz ? anki.kartenSatz : anki.rest > 0 ? "" + anki.rest : ""
                lage: anki.gleicht ? "wartet" : anki.kartenLage === "netz" ? "netz" : anki.kartenLage === "fehler" ? "fehler" : anki.kartenLage === "laden" && !kv.k ? "wartet" : ""
                taten: [{ s: "arrow_left", n: "zu" }, { s: "undo", n: "zurueck", aus: !anki.zurueckMoeglich },
                        { s: "clock", n: "zurueckstellen", aus: !kv.k }, { s: "eye_closed", n: "aussetzen", aus: !kv.k }, { s: "rotate", n: "abgleich" }]
                onTat: function(n) {
                    if (n === "zu") anki.zu()
                    else if (n === "zurueck") anki.nimmZurueck()
                    else if (n === "zurueckstellen" || n === "aussetzen") anki.legeWeg(n)
                    else anki.gleiche()
                }
            }
            Item {
                id: flaeche
                x: stil.rand
                y: stil.kopf
                width: parent.width - 2 * stil.rand
                height: parent.height - stil.kopf - kv.leiste - 24
                clip: true
                Column {
                    id: karte
                    visible: !!kv.k
                    width: Math.min(parent.width, 1200)
                    anchors.horizontalCenter: parent.horizontalCenter
                    // die Frage bleibt beim Aufdecken an ihrem Platz
                    readonly property int zuviel: Math.max(0, height + 48 - parent.height)
                    onZuvielChanged: {
                        anki.ueberhang = zuviel
                        // beim Aufdecken steht die Antwort im Bild
                        anki.schub = anki.offen && vorn.visible ? Math.max(0, Math.min(zuviel, strich.y)) : 0
                    }
                    y: zuviel ? 24 - Math.min(anki.schub, zuviel)
                              : Math.max(24, Math.min(parent.height - height - 24, Math.round(parent.height * 0.36 - (vorn.visible ? vorn : hinten).height / 2)))
                    spacing: 30
                    Column {
                        id: vorn
                        visible: !(anki.offen && kv.k && kv.k.statt)
                        width: parent.width
                        spacing: 10
                        Repeater {
                            model: kv.k ? kv.k.frage : []
                            Kartenzeile { stil: anki.stil; vorn: true }
                        }
                    }
                    Rectangle {
                        id: strich
                        visible: anki.offen && vorn.visible
                        anchors.horizontalCenter: parent.horizontalCenter
                        width: 120; height: stil.linie
                        color: "black"
                    }
                    Column {
                        id: hinten
                        visible: anki.offen
                        width: parent.width
                        spacing: 10
                        Repeater {
                            model: kv.k ? kv.k.antwort : []
                            Kartenzeile { stil: anki.stil }
                        }
                    }
                }
                Zustand {
                    stil: anki.stil
                    anchors.fill: parent
                    lage: kv.k ? "" : anki.kartenLage === "" || anki.kartenLage === "netz" && anki.vomGeraet ? "leer" : anki.kartenLage === "laden" ? "" : anki.kartenLage
                    satz: anki.kartenLage === "einrichten" ? anki.kartenSatz : ""
                }
                MouseArea { anchors.fill: parent; onClicked: {
                    if (!kv.k) return
                    if (!anki.offen) anki.offen = true
                    else if (anki.ueberhang) { if (anki.schub >= anki.ueberhang) anki.schub = 0; else anki.schiebe(1) }
                } }
            }
            Item {
                id: leiste
                visible: !!kv.k
                x: stil.rand
                y: parent.height - kv.leiste - 24
                width: parent.width - 2 * stil.rand
                height: kv.leiste
                Rectangle { width: parent.width; height: stil.linie; color: "black" }
                Rectangle { y: parent.height - 2; width: parent.width; height: stil.linie; color: "black" }
                Image {
                    visible: !anki.offen
                    anchors.centerIn: parent
                    source: "qrc:/ark/icons/eye"
                    sourceSize.width: 48; sourceSize.height: 48
                }
                MouseArea { anchors.fill: parent; enabled: !anki.offen; onClicked: anki.offen = true }
                Repeater {
                    model: anki.offen ? 4 : 0
                    Item {
                        id: stufe
                        required property int index
                        x: index * Math.floor(leiste.width / 4)
                        width: Math.floor(leiste.width / 4)
                        height: leiste.height
                        Rectangle { visible: stufe.index > 0; y: 2; width: stil.linie; height: parent.height - 4; color: stil.grau }
                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            y: 20
                            text: stufe.index + 1
                            font.family: stil.sans
                            font.pixelSize: 36
                        }
                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            y: 70
                            text: kv.k && kv.k.stufen && kv.k.stufen[stufe.index] ? kv.k.stufen[stufe.index] : ""
                            textFormat: Text.PlainText
                            color: stil.grau
                            font.family: stil.sans
                            font.pixelSize: stil.klein
                        }
                        MouseArea { anchors.fill: parent; onClicked: anki.bewerte(stufe.index + 1) }
                    }
                }
            }
        }
    }
}
