import QtQuick

// Monatsübersicht des Kalenders: Pfeile wandern durch die Tage, Enter oder ein Tipp öffnet die Woche
FocusScope {
    id: mon
    required property Stil stil
    required property Netz netz
    required property var monate
    required property var kurz
    property bool aktiv: false
    property string heute
    property date tag: new Date()          // der gewählte Tag, bestimmt auch den Monat
    signal woche(date tag)
    signal neu(string tag)
    signal suche()
    signal zu()

    readonly property bool quer: width > height
    readonly property int jahr: tag.getFullYear()
    readonly property int nr: tag.getMonth()
    readonly property date erster: {
        const d = new Date(jahr, nr, 1)
        d.setDate(1 - (d.getDay() + 6) % 7)
        return d
    }
    readonly property int reihen: Math.round((new Date(jahr, nr + 1, 0) - erster) / 86400000) >= 35 ? 6 : 5
    property var stand: ({})               // erster Tag -> { o, bild }
    property var termine: ({})             // Tag -> [{ titel, strich }]
    property string lage: ""
    property string satz: ""
    property bool hat: false

    onErsterChanged: zeige()
    onAktivChanged: zeige()

    function plus(d, n) { return new Date(d.getFullYear(), d.getMonth(), d.getDate() + n) }
    function geh(n) { tag = plus(tag, n) }
    function blaettere(n) {
        const letzter = new Date(jahr, nr + n + 1, 0).getDate()
        tag = new Date(jahr, nr + n, Math.min(tag.getDate(), letzter))
    }
    function zeige() {
        if (!aktiv) return
        const m = stil.iso(erster), w = stand[m]
        hat = !!w
        lege(w ? w.o : null)
        if (!w) lage = "laden"
        netz.lade("kalender?von=" + m + "&bis=" + stil.iso(plus(erster, 41)), w ? w.bild : "", function(o, b) {
            stand[m] = { o: o, bild: b }
            if (m === stil.iso(erster)) { hat = true; lege(o) }
        }, function(l, s) {
            if (m === stil.iso(erster)) { lage = l; satz = s }
        })
    }
    function lege(o) {
        const je = {}, namen = o && o.kalender ? o.kalender : []
        const alle = (o && o.termine ? o.termine : []).filter(function(t) { return !!t.von })
        alle.sort(function(a, b) { return !!a.ganz !== !!b.ganz ? (a.ganz ? -1 : 1) : a.von < b.von ? -1 : a.von > b.von ? 1 : 0 })
        for (const t of alle) {
            const von = t.von.substr(0, 10)
            let bis = (t.bis || t.von).substr(0, 10)
            if (!t.ganz && bis > von && t.bis.substr(11, 5) === "00:00") bis = stil.iso(plus(stil.tag(bis), -1))
            const k = namen.indexOf(t.kalender)
            for (let i = 0; i < 42; i++) {
                const d = stil.iso(plus(erster, i))
                if (d < von || d > bis) continue
                if (!je[d]) je[d] = []
                je[d].push({ titel: t.titel || "–", strich: k < 0 ? 0 : k % 6 })
            }
        }
        termine = je
    }

    Keys.onPressed: function(ev) {
        ev.accepted = true
        switch (stil.taste(ev)) {
        case Qt.Key_Left: geh(-1); break
        case Qt.Key_Right: case Qt.Key_Tab: geh(1); break
        case Qt.Key_Up: geh(-7); break
        case Qt.Key_Down: geh(7); break
        case Qt.Key_Backtab: geh(-1); break
        case Qt.Key_PageUp: blaettere(-1); break
        case Qt.Key_PageDown: blaettere(1); break
        case Qt.Key_Return: case Qt.Key_Enter: case Qt.Key_Space: woche(tag); break
        case Qt.Key_Home: case Qt.Key_H: tag = stil.tag(heute); break
        case Qt.Key_N: case Qt.Key_Plus: neu(stil.iso(tag)); break
        case Qt.Key_F: case Qt.Key_S: case Qt.Key_Slash: suche(); break
        case Qt.Key_R: zeige(); break
        case Qt.Key_M: case Qt.Key_Escape: zu(); break
        default: ev.accepted = false
        }
    }

    Kopf {
        stil: mon.stil
        titel: mon.monate[mon.nr] + (mon.jahr !== new Date().getFullYear() ? " " + mon.jahr : "")
        lage: mon.lage === "laden" ? (mon.hat ? "" : "wartet") : mon.lage === "einrichten" ? "" : mon.lage
        neben: mon.lage === "fehler" ? mon.satz : ""
        gewaehlt: "monat"
        taten: [{ s: "calendar", n: "monat" }, { s: "chevron_left", n: "vor" }, { s: "chevron_right", n: "nach" }, { s: "plus", n: "neu" }, { s: "lens", n: "suche" }, { s: "rotate", n: "frisch" }]
        onTitelGetippt: mon.tag = stil.tag(mon.heute)
        onTat: function(n) {
            if (n === "monat") mon.zu()
            else if (n === "vor") mon.blaettere(-1)
            else if (n === "nach") mon.blaettere(1)
            else if (n === "neu") mon.neu(stil.iso(mon.tag))
            else if (n === "suche") mon.suche()
            else mon.zeige()
        }
    }
    Item {
        id: feld
        x: stil.rand
        y: stil.kopf
        width: parent.width - 2 * stil.rand
        height: parent.height - stil.kopf - stil.fuss
        readonly property int oben: 64
        readonly property int spalte: Math.floor(width / 7)
        readonly property int reihe: Math.floor((height - oben) / mon.reihen)

        Repeater {
            model: 7
            Text {
                required property int index
                x: index * feld.spalte + 14
                height: feld.oben
                verticalAlignment: Text.AlignVCenter
                text: mon.kurz[index]
                color: stil.grau
                font.family: stil.sans
                font.pixelSize: 26
            }
        }
        Repeater {
            model: mon.reihen * 7
            Item {
                id: zelle
                required property int index
                readonly property date d: mon.plus(mon.erster, index)
                readonly property string kenn: stil.iso(d)
                readonly property var liste: mon.termine[kenn] || []
                readonly property int platz: Math.max(1, Math.floor((height - 62) / 32))
                readonly property int passt: liste.length > platz ? platz - 1 : liste.length
                x: (index % 7) * feld.spalte
                y: feld.oben + Math.floor(index / 7) * feld.reihe
                width: feld.spalte
                height: feld.reihe
                Rectangle { width: parent.width; height: stil.linie; color: stil.grau }
                Rectangle { visible: zelle.index % 7 > 0; width: stil.linie; height: parent.height; color: stil.grau }
                Rectangle {
                    visible: zelle.kenn === stil.iso(mon.tag)
                    anchors.fill: parent
                    anchors.margins: 5
                    color: "transparent"
                    border.width: 3
                    border.color: "black"
                }
                Rectangle {
                    visible: zelle.kenn === mon.heute
                    x: 10; y: 10
                    width: 46; height: 46; radius: 23
                    color: "transparent"
                    border.width: 3
                    border.color: "black"
                }
                Text {
                    x: 10; y: 10
                    width: 46; height: 46
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    text: zelle.d.getDate()
                    color: zelle.d.getMonth() === mon.nr ? "black" : stil.grau
                    font.family: stil.sans
                    font.pixelSize: 28
                }
                Repeater {
                    model: zelle.liste.slice(0, zelle.passt)
                    Item {
                        id: eintrag
                        required property var modelData
                        required property int index
                        x: 14
                        y: 60 + index * 32
                        width: zelle.width - 24
                        height: 30
                        Image {
                            y: 2
                            width: 10; height: 26
                            fillMode: Image.TileVertically
                            verticalAlignment: Image.AlignTop
                            source: stil.striche[eintrag.modelData.strich]
                        }
                        Text {
                            x: 18
                            width: parent.width - 18
                            height: parent.height
                            verticalAlignment: Text.AlignVCenter
                            text: eintrag.modelData.titel
                            textFormat: Text.PlainText
                            elide: Text.ElideRight
                            maximumLineCount: 1
                            horizontalAlignment: Text.AlignLeft
                            color: zelle.d.getMonth() === mon.nr ? "black" : stil.grau
                            font.family: stil.schrift(text, stil.sans)
                            font.pixelSize: 22
                        }
                    }
                }
                Text {
                    visible: zelle.liste.length > zelle.passt
                    x: 32
                    y: 60 + zelle.passt * 32
                    height: 30
                    verticalAlignment: Text.AlignVCenter
                    text: "+" + (zelle.liste.length - zelle.passt)
                    color: stil.grau
                    font.family: stil.sans
                    font.pixelSize: 22
                }
                MouseArea { anchors.fill: parent; onClicked: mon.woche(zelle.d) }
            }
        }
    }
}
