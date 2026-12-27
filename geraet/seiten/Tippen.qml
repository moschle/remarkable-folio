import QtQuick
import "Uebung.js" as Uebung

// Zehnfingerschreiben üben, deutsch und persisch: Vorlage, darunter das Getippte, darunter die Tasten und Finger
FocusScope {
    id: tp
    required property Stil stil
    required property Netz netz
    property bool aktiv: false
    signal schliessen()

    property string ansicht: "ueben"      // "ueben" | "ergebnis" | "lektionen"
    property bool hat: false
    property var stand: neuerStand()
    property string sprache: "de"
    readonly property bool fa: sprache === "fa"
    property int lektion: 0
    property bool tasten: true

    property var zeilen: []
    property int nr: 0
    property int pos: 0
    property bool falsch: false           // letzte Taste war daneben
    property bool wink: false             // Taste zeigen
    readonly property string vorlage: zeilen[nr] || ""
    readonly property string soll: vorlage[pos] || ""
    readonly property int breit: Math.min(56, Math.floor((width - 2 * stil.rand) / 30))

    property int anschlaege: 0
    property int fehler: 0
    property real dauer: 0
    property real zuletzt: 0
    property var runde: ({})              // Zeichen -> [Anschläge, Fehler]
    property var ergebnis: null
    property int sel: 0                   // Lektionen: 0.. in der gewählten Sprache
    property string selS: "de"

    onAktivChanged: if (aktiv) { if (!hat) hole(); zuletzt = 0 }
    Component.onCompleted: if (aktiv) hole()

    function neuerStand() { return { sprache: "de", tasten: true, de: { lektion: 0, weit: 0, z: {} }, fa: { lektion: 0, weit: 0, z: {} } } }
    function hole() {
        netz.hole("/tippen", function(s, o) {
            if (hat || (s === 0 && !netz.aktiv)) return
            // Der Bote startet gerade neu: nicht mit einem leeren Stand beginnen, der den gespeicherten überschriebe
            if (s !== 200) { nochmal.restart(); return }
            hat = true
            const n = neuerStand()
            if (s === 200 && o) for (const k in n) if (o[k] !== undefined) n[k] = o[k]
            stand = n
            tasten = n.tasten
            beginne(n.sprache, n[n.sprache].lektion)
        }, 4000)
    }
    Timer { id: nochmal; interval: 3000; onTriggered: if (tp.aktiv && !tp.hat) tp.hole() }
    function merke() {
        if (!hat) return
        stand.sprache = sprache
        stand.tasten = tasten
        stand[sprache].lektion = lektion
        netz.sende("/tippen", stand)
    }
    function beginne(s, n) {
        sprache = s
        lektion = Math.max(0, Math.min(Uebung.laenge(s), n))
        neueRunde(true)
    }
    function neueRunde(frisch) {
        zeilen = Uebung.runde(sprache, lektion, stand[sprache].z, frisch, breit)
        nr = 0
        anschlaege = 0; fehler = 0; dauer = 0
        runde = ({})
        ansicht = "ueben"
        stelle(0)
        tp.forceActiveFocus()
    }
    function stelle(p) {
        pos = p
        falsch = false
        zuletzt = p === 0 ? 0 : zuletzt
        // Neues sofort zeigen, Bekanntes erst nach Zögern: so bleibt der Blick auf dem Text
        const neu = Uebung.neue(sprache, lektion)
        const e = stand[sprache].z[soll]
        wink = neu.indexOf(soll) >= 0 && nr < 2 || !e || e[2] < 8
        zoegern.restart()
    }
    function tippe(z) {
        if (!z || !soll) return
        const jetzt = Date.now(), pause = zuletzt ? Math.min(4000, jetzt - zuletzt) : 0
        const r = runde[soll] || (runde[soll] = [0, 0])
        if (z !== soll) {
            if (!falsch) { fehler++; r[1]++ }
            falsch = true
            wink = true
            return
        }
        anschlaege++
        r[0]++
        dauer += pause
        zuletzt = jetzt
        const w = stand[sprache].z, e = w[soll] || [0, 400, 0]
        w[soll] = [e[0] * 0.92 + (falsch ? 0.08 : 0), pause ? e[1] * 0.92 + pause * 0.08 : e[1], Math.min(999, e[2] + 1)]
        if (pos + 1 < vorlage.length) stelle(pos + 1)
        else if (nr + 1 < zeilen.length) { nr++; stelle(0) }
        else schluss()
    }
    function schluss() {
        const gesamt = anschlaege + fehler, genau = 1 - fehler / Math.max(1, gesamt), schwer = []
        let neuGut = true
        for (const z in runde) {
            const q = runde[z][1] / Math.max(1, runde[z][0])
            if (runde[z][1] > 1 && q > 0.1) schwer.push({ z: z, q: q })
            if (Uebung.neue(sprache, lektion).indexOf(z) >= 0 && q > 0.15) neuGut = false
        }
        schwer.sort(function(a, b) { return b.q - a.q })
        const frei = lektion >= Uebung.laenge(sprache), geschafft = !frei && genau >= Uebung.ENG && neuGut
        if (geschafft) { lektion++; stand[sprache].weit = Math.max(stand[sprache].weit, lektion) }
        ergebnis = { genau: Math.floor(genau * 100), tempo: Math.round(anschlaege / Math.max(1, dauer) * 60000), schwer: schwer.slice(0, 5).map(function(x) { return x.z }), geschafft: geschafft }
        ansicht = "ergebnis"
        merke()
    }
    function weiter() { neueRunde(ergebnis && ergebnis.geschafft) }
    function wechsle() { const s = fa ? "de" : "fa"; merkeStelle(); beginne(s, stand[s].lektion); merke() }
    function merkeStelle() { stand[sprache].lektion = lektion }
    function zuLektionen() {
        if (ansicht === "lektionen") { ansicht = ergebnis && !zeilen.length ? "ergebnis" : "ueben"; stelle(pos); return }
        if (ansicht === "ergebnis") neueRunde(ergebnis.geschafft)
        merkeStelle()
        selS = sprache
        sel = lektion
        ansicht = "lektionen"
    }
    function waehle(s, n) { merkeStelle(); beginne(s, n); merke() }
    function namen(s, n) {
        const k = Uebung.kurs[s][n]
        return k === undefined ? "" : k === Uebung.HALB ? "می‌" : k === "Aa" ? k : Array.from(k).join(" ")
    }
    function knopf(n) {
        if (n === "sprache") wechsle()
        else if (n === "liste") zuLektionen()
        else { tasten = !tasten; merke() }
    }

    Timer { id: zoegern; interval: 1500; onTriggered: tp.wink = true }

    Keys.onPressed: function(ev) {
        const k = stil.taste(ev)
        ev.accepted = true
        if (k === Qt.Key_Tab || k === Qt.Key_Backtab) return zuLektionen()
        if (ansicht === "lektionen") {
            const n = Uebung.laenge(selS), je = liste.je
            if (k === Qt.Key_Escape || k === Qt.Key_Backspace) zuLektionen()
            else if (k === Qt.Key_Down) sel = Math.min(n, sel + 1)
            else if (k === Qt.Key_Up) sel = Math.max(0, sel - 1)
            else if (k === Qt.Key_Right || k === Qt.Key_Left) {
                const v = k === Qt.Key_Right ? 1 : -1, sp = Math.floor(sel / je) + v
                if (sp < 0 || sp * je > n) {
                    if (selS === (v > 0 ? "de" : "fa")) { selS = v > 0 ? "fa" : "de"; sel = Math.min(Uebung.laenge(selS), sel % je + (v > 0 ? 0 : je)) }
                } else sel = Math.min(n, sel + v * je)
            } else if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Space) waehle(selS, sel)
            else ev.accepted = false
            return
        }
        if (k === Qt.Key_Escape) return schliessen()
        if (ansicht === "ergebnis") {
            if (k === Qt.Key_Return || k === Qt.Key_Enter) weiter()
            return
        }
        if (stil.strg(ev) || ev.text === "" || ev.isAutoRepeat) { ev.accepted = ev.isAutoRepeat; return }
        if (k === Qt.Key_Return || k === Qt.Key_Enter || k === Qt.Key_Backspace) return     // Fehler rücken nicht vor, es gibt nichts zu löschen
        schnell.tippt()
        tippe(Uebung.zeichen(ev.text, (ev.modifiers & Qt.ShiftModifier) !== 0, sprache))
    }

    Kopf {
        id: oben
        stil: tp.stil
        titel: "Tippen"
        neben: tp.ansicht === "lektionen" || !tp.hat ? "" : tp.lektion >= Uebung.laenge(tp.sprache) ? "" : (tp.lektion + 1) + " / " + Uebung.laenge(tp.sprache)
        gewaehlt: tp.ansicht === "lektionen" ? "liste" : ""
        taten: [{ s: "language", n: "sprache" }, { s: tp.tasten ? "keyboard_hide" : "keyboard", n: "tasten" }, { s: "list", n: "liste" }]
        onTat: function(n) { tp.knopf(n) }
    }

    // ---------------------------------------------------------------- Üben
    Item {
        id: feld
        visible: tp.ansicht === "ueben" && tp.hat && !stil.finger
        anchors { left: parent.left; right: parent.right; top: oben.bottom; bottom: parent.bottom }
        readonly property real unten: tp.tasten ? tafel.y : height

        // Drei kleine Flächen statt der ganzen Seite: der Satz, die Tasten, die Finger. Gezeichnet wird nur, was sich darin ändert.
        Zeichenart { id: schnell; objectName: "schnell"; y: satz.y; width: parent.width; height: satz.height; halten: feld.visible }
        Zeichenart { visible: tafel.visible; x: tafel.x; y: tafel.y; width: tafel.width; height: tafel.height; halten: feld.visible }
        Zeichenart { visible: haende.visible; x: haende.x; y: haende.y; width: haende.width; height: haende.height; halten: feld.visible }

        Row {                                       // wie weit in der Runde
            x: stil.rand; y: 36
            spacing: 10
            Repeater {
                model: tp.zeilen.length
                Rectangle {
                    required property int index
                    width: 44; height: 6
                    color: index < tp.nr ? "black" : "white"
                    border.width: 1
                    border.color: index === tp.nr ? "black" : "#999999"
                }
            }
        }
        Row {
            id: satz
            objectName: "satz"
            readonly property int schrift: 50
            anchors.horizontalCenter: parent.horizontalCenter
            y: Math.max(76, Math.round((feld.unten - height) / 2) - 20)
            layoutDirection: tp.fa ? Qt.RightToLeft : Qt.LeftToRight
            Repeater {
                model: {
                    const r = []
                    let von = 0
                    for (const w of tp.vorlage.split(" ")) { r.push({ t: w, von: von }); von += w.length + 1 }
                    return r
                }
                Item {
                    id: wort
                    required property var modelData
                    readonly property int bis: modelData.von + modelData.t.length
                    readonly property bool dran: tp.pos >= modelData.von && tp.pos <= bis
                    readonly property bool luecke: tp.pos === bis && bis < tp.vorlage.length
                    width: soll.width + 18
                    height: 200
                    Text {
                        id: soll
                        x: tp.fa ? 18 : 0
                        height: 84
                        verticalAlignment: Text.AlignVCenter
                        text: wort.modelData.t
                        textFormat: Text.PlainText
                        font.family: tp.fa ? stil.persisch : stil.sans
                        font.pixelSize: satz.schrift
                    }
                    Rectangle {                     // das Wort, nach dem letzten Buchstaben die Lücke
                        visible: wort.dran
                        x: wort.luecke ? (tp.fa ? 0 : soll.width) : soll.x
                        y: 92
                        width: wort.luecke ? 18 : soll.width
                        height: tp.falsch ? 12 : 4
                        color: "black"
                    }
                    Text {
                        x: soll.x
                        y: 112
                        width: soll.width
                        height: 84
                        verticalAlignment: Text.AlignVCenter
                        horizontalAlignment: tp.fa ? Text.AlignRight : Text.AlignLeft
                        text: wort.modelData.t.substr(0, Math.max(0, tp.pos - wort.modelData.von))
                        textFormat: Text.PlainText
                        font.family: soll.font.family
                        font.pixelSize: satz.schrift
                    }
                }
            }
        }
        Tastatur {
            id: tafel
            objectName: "tafel"
            visible: tp.tasten
            tippbar: false
            stil: tp.stil
            sprache: tp.sprache
            ziel: tp.wink ? tp.soll : ""
            width: Math.min(parent.width - 2 * stil.rand, 1720)
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: haende.top
            anchors.bottomMargin: 28
        }
        Haende {
            id: haende
            objectName: "haende"
            visible: tp.tasten
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 24
            ort: tafel.ort
        }
    }

    // Ohne Type Folio gibt es nichts zu üben: Zehnfingerschreiben braucht Tasten
    Zustand {
        objectName: "ohneTasten"
        stil: tp.stil
        anchors { left: parent.left; right: parent.right; top: oben.bottom; bottom: parent.bottom }
        lage: tp.ansicht === "ueben" && stil.finger ? "tasten" : ""
        satz: "Type Folio anstecken"
    }

    // ---------------------------------------------------------------- Ergebnis
    Item {
        visible: tp.ansicht === "ergebnis" && !!tp.ergebnis
        anchors { left: parent.left; right: parent.right; top: oben.bottom; bottom: parent.bottom }
        Column {
            anchors.centerIn: parent
            spacing: 36
            Image {
                anchors.horizontalCenter: parent.horizontalCenter
                source: "qrc:/ark/icons/" + (tp.ergebnis && tp.ergebnis.geschafft ? "checkmark" : "arrow_counter_clockwise")
                sourceSize.width: 72; sourceSize.height: 72
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: tp.ergebnis ? tp.ergebnis.genau + " %   ·   " + tp.ergebnis.tempo + " Anschläge/min" : ""
                font.family: stil.sans; font.pixelSize: 40
            }
            Row {                                   // was noch hakt
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 16
                Repeater {
                    model: tp.ergebnis ? tp.ergebnis.schwer : []
                    Rectangle {
                        required property string modelData
                        width: 84; height: 84; radius: 8
                        border.width: 2
                        Text {
                            anchors.centerIn: parent
                            text: parent.modelData === " " || parent.modelData === Uebung.HALB ? "␣" : parent.modelData
                            textFormat: Text.PlainText
                            font.family: stil.schrift(text, stil.sans); font.pixelSize: 40
                        }
                    }
                }
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: text !== ""
                text: tp.ergebnis && tp.ergebnis.geschafft ? tp.namen(tp.sprache, tp.lektion) : ""
                textFormat: Text.PlainText
                color: stil.grau
                font.family: tp.fa ? stil.persisch : stil.sans; font.pixelSize: 40
            }
            Knopf { anchors.horizontalCenter: parent.horizontalCenter; symbol: "arrow_right"; kreis: true; onGetippt: tp.weiter() }
        }
    }

    // ---------------------------------------------------------------- Lektionen, links deutsch, rechts persisch
    Item {
        id: liste
        visible: tp.ansicht === "lektionen"
        anchors { left: parent.left; right: parent.right; top: oben.bottom; bottom: parent.bottom }
        readonly property int je: 10
        readonly property int hoch: Math.min(112, Math.floor((height - 40) / je))
        Repeater {
            model: ["de", "fa"]
            Item {
                id: haelfte
                required property string modelData
                required property int index
                readonly property string s: modelData
                x: index * liste.width / 2
                width: liste.width / 2
                height: liste.height
                Rectangle { visible: haelfte.index === 1; width: 1; y: 20; height: liste.je * liste.hoch; color: stil.grau }
                Repeater {
                    model: Uebung.laenge(haelfte.s) + 1
                    Item {
                        id: zelle
                        required property int index
                        readonly property bool frei: index === Uebung.laenge(haelfte.s)
                        x: stil.rand + Math.floor(index / liste.je) * width
                        y: 20 + index % liste.je * liste.hoch
                        width: (haelfte.width - 2 * stil.rand) / 2
                        height: liste.hoch
                        Rectangle { visible: tp.selS === haelfte.s && tp.sel === zelle.index; x: -4; y: parent.height * 0.2; width: 6; height: parent.height * 0.6; color: "black" }
                        Image {
                            x: 16
                            visible: !zelle.frei && zelle.index < (tp.ansicht === "lektionen" ? tp.stand[haelfte.s].weit : 0)
                            anchors.verticalCenter: parent.verticalCenter
                            source: "qrc:/ark/icons/checkmark"
                            sourceSize.width: 32; sourceSize.height: 32
                        }
                        Image {
                            visible: zelle.frei
                            x: 64
                            anchors.verticalCenter: parent.verticalCenter
                            source: "qrc:/ark/icons/document_lines"
                            sourceSize.width: 44; sourceSize.height: 44
                        }
                        Text {
                            x: 64
                            width: parent.width - x
                            anchors.verticalCenter: parent.verticalCenter
                            horizontalAlignment: Text.AlignLeft
                            text: tp.namen(haelfte.s, zelle.index)
                            textFormat: Text.PlainText
                            font.family: haelfte.s === "fa" ? stil.persisch : stil.sans
                            font.pixelSize: 36
                        }
                        MouseArea { anchors.fill: parent; onClicked: tp.waehle(haelfte.s, zelle.index) }
                    }
                }
            }
        }
    }
}
