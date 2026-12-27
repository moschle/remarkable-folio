import QtQuick

FocusScope {
    id: kal
    required property Stil stil
    required property Netz netz
    property bool aktiv: false
    signal schliessen()

    readonly property bool quer: width > height
    readonly property var monate: ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
    readonly property var kurz: ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
    readonly property var lang: ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]

    property string ansicht: "woche"      // "woche" | "monat" | "termin" | "neu" | "suche"
    property date montag: heuteMontag()
    property string heute: stil.iso(new Date())
    property var wochen: ({})             // Montag -> { o, bild }
    property var tage: []                 // 7 x { tag, nr, heute, termine }
    property var kalender: []
    property int spuren: 0                // Zeilen für ganztägige Termine in dieser Woche
    property var gestoert: []
    property string lage: ""
    property string satz: ""
    property bool hat: false
    property int selT: -1
    property int selE: -1
    property int offenT: 0
    property int offenE: 0

    onAktivChanged: {
        if (!aktiv) return absageGesehen()
        const h = stil.iso(new Date())
        // Die Seite bleibt tagelang im Speicher: an einem neuen Tag beginnt sie wieder in der laufenden Woche
        if (h !== heute) { heute = h; if (ansicht === "woche") { montag = heuteMontag(); selT = -1; selE = -1 } }
        zeige(true)
    }
    Component.onCompleted: { baue(null); if (aktiv) zeige(true) }

    function heuteMontag() {
        const d = new Date()
        d.setHours(0, 0, 0, 0)
        d.setDate(d.getDate() - (d.getDay() + 6) % 7)
        return d
    }
    function plus(d, n) { const e = new Date(d.getTime()); e.setDate(e.getDate() + n); return e }
    function kw(d) {
        const t = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate() + 3))
        const j = new Date(Date.UTC(t.getUTCFullYear(), 0, 4))
        return 1 + Math.round(((t - j) / 86400000 - 3 + (j.getUTCDay() + 6) % 7) / 7)
    }
    function monat() {
        const d = plus(montag, 3)
        return monate[d.getMonth()] + (d.getFullYear() !== new Date().getFullYear() ? " " + d.getFullYear() : "")
    }

    function blaettere(n) { montag = n === 0 ? heuteMontag() : plus(montag, 7 * n); selT = -1; selE = -1; ziel = null; ausSuche = false; zeige(false) }

    // Ein ohne Netz angelegter Termin kam nicht an: steht da, solange der Kalender offen ist, und liegt als Entwurf
    // wieder im Formular. Erst beim Verlassen gilt die Meldung als gesehen.
    property string absage: ""
    property string absageKennung: ""
    function holeAbsage() {
        netz.hole("/abgelehnt", function(s, o) {
            const a = s === 200 && o ? o.find(function(x) { return x.pfad === "kalender" }) : null
            if (!a || a.kennung === absageKennung) return
            const e = a.entwurf
            absage = (e && e.titel ? e.titel + ": " : "") + a.satz
            absageKennung = a.kennung
            if (!e || !e.titel || !e.von || entwurf) return
            const ganz = !!e.ganz || e.von.length <= 10
            const min = function(t) { return +t.substr(11, 2) * 60 + +t.substr(14, 2) }
            const von = ganz ? -1 : min(e.von)
            let bis = ganz || !e.bis || e.bis.length <= 10 ? von + 60 : min(e.bis)
            if (!ganz && bis <= von) bis += 1440
            const tage = ganz && e.bis ? Math.max(1, Math.round((stil.tag(e.bis) - stil.tag(e.von)) / 86400000) + 1) : 1
            entwurf = { titel: e.titel, tag: stil.tag(e.von), von: von, bis: bis, k: Math.max(0, kalender.indexOf(e.kalender)), tage: tage }
        })
    }
    function absageGesehen() {
        if (!absageKennung) return
        netz.sende("/abgelehnt/weg", { kennung: absageKennung })
        absage = ""
        absageKennung = ""
    }
    function zeige(frisch) {
        const m = stil.iso(montag)
        const w = wochen[m]
        hat = !!w
        baue(w ? w.o : null)
        if (!aktiv) return
        if (!w) lage = "laden"
        netz.lade("kalender?von=" + m + "&bis=" + stil.iso(plus(montag, 6)), w ? w.bild : "", function(o, b) {
            wochen[m] = { o: o, bild: b }
            if (m === stil.iso(montag)) { hat = true; baue(o) }
        }, function(l, s) {
            if (m !== stil.iso(montag)) return
            lage = l
            satz = s
        })
        holeAbsage()
    }

    function baue(o) {
        const liste = []
        const namen = o && o.kalender ? o.kalender : kalender
        for (let i = 0; i < 7; i++) {
            const d = plus(montag, i), t = stil.iso(d)
            liste.push({ tag: t, nr: d.getDate(), heute: t === heute, termine: [] })
        }
        const alle = o && o.termine ? o.termine.slice() : []
        alle.sort(function(a, b) {
            if (!!a.ganz !== !!b.ganz) return a.ganz ? -1 : 1
            return a.von < b.von ? -1 : a.von > b.von ? 1 : 0
        })
        const belegt = []                 // je Spur der letzte belegte Tag; ein Termin über mehrere Tage ist ein Balken
        const ende = function(t) { return (t.bis || t.von).substr(0, 10) }
        const ganze = alle.filter(function(t) { return t.ganz && t.von && ende(t) >= liste[0].tag && t.von.substr(0, 10) <= liste[6].tag })
        const anfang = function(t) { const v = t.von.substr(0, 10); return v < liste[0].tag ? liste[0].tag : v }
        ganze.sort(function(a, b) {
            const x = anfang(a), y = anfang(b)
            if (x !== y) return x < y ? -1 : 1
            return ende(a) === ende(b) ? 0 : ende(a) > ende(b) ? -1 : 1
        })
        const spur = new Map()
        for (const t of ganze) {
            let s = 0
            while (belegt[s] !== undefined && belegt[s] >= anfang(t)) s++
            belegt[s] = ende(t)
            spur.set(t, s)
        }
        spuren = belegt.length
        for (const t of alle) {
            if (!t.von) continue
            const vt = t.von.substr(0, 10)
            let bt = (t.bis || t.von).substr(0, 10)
            const bisNull = !t.ganz && bt > vt && (t.bis || "").substr(11, 5) === "00:00"
            for (const g of liste) {
                if (g.tag < vt || g.tag > bt || (bisNull && g.tag === bt)) continue
                let z = ""
                if (!t.ganz) {
                    const a = g.tag === vt ? t.von.substr(11, 5) : "", e = g.tag === bt && t.bis ? t.bis.substr(11, 5) : ""
                    z = a && e ? a + "–" + e : a ? a + " –" : e ? "– " + e : ""
                }
                const k = namen.indexOf(t.kalender)
                g.termine.push({ titel: trenne(t.titel || "–"), ort: t.ort || "", notiz: t.notiz || "", kalender: t.kalender || "", zeit: z, strich: k < 0 ? 0 : k % 6,
                    roh: t, ganz: !!t.ganz, spur: spur.has(t) ? spur.get(t) : 0, erster: g.tag === vt || g === liste[0],
                    tage: liste.filter(function(x) { return x.tag >= g.tag && x.tag <= bt }).length })
            }
        }
        for (const g of liste) g.termine = g.termine.filter(function(x) { return x.ganz }).sort(function(a, b) { return a.spur - b.spur })
            .concat(g.termine.filter(function(x) { return !x.ganz }))
        kalender = namen
        gestoert = o && o.fehler ? o.fehler : []
        teile(liste)
        tage = liste
        Qt.callLater(markiereZiel)
    }

    // Hochkant: jeder Tag bekommt so viel Höhe, wie er braucht; reicht der Platz nicht, wird gerecht gekürzt.
    property var oben: [0, 0, 0, 0, 0, 0, 0]
    property var hoch: [0, 0, 0, 0, 0, 0, 0]
    property int zeileH: 40               // hochkant: Höhe einer Terminzeile und Luft darunter
    property int luftH: 6
    function teile(liste) {
        const h = feld.height, mind = 96, hs = [], ys = []
        let offen = 0, bedarf = []
        // Erst mit luftigen Zeilen; passt die Woche so nicht, rücken die Zeilen zusammen, bevor etwas hinter "+2" verschwindet
        for (const stufe of [[40, 6], [38, 2], [34, 0]]) {
            zeileH = stufe[0]; luftH = stufe[1]
            bedarf = []; offen = 0
            for (const g of liste) bedarf.push(Math.max(mind, 22 + g.termine.length * (zeileH + luftH) + 8))
            for (const b of bedarf) offen += b
            if (offen <= h) break
        }
        if (offen <= h) {
            const zu = Math.floor((h - offen) / 7)
            for (const b of bedarf) hs.push(b + zu)
        } else {
            // Wasserfüllen: kleine Tage ganz, große teilen sich den Rest
            const fest = [false, false, false, false, false, false, false]
            let rest = h, n = 7, grenze = 0
            for (let lauf = 0; lauf < 7; lauf++) {
                grenze = Math.floor(rest / n)
                let neu = false
                for (let i = 0; i < 7; i++) if (!fest[i] && bedarf[i] <= grenze) { fest[i] = true; rest -= bedarf[i]; n--; neu = true }
                if (!neu || n === 0) break
            }
            for (let i = 0; i < 7; i++) hs.push(fest[i] ? bedarf[i] : grenze)
        }
        let y = 0
        for (const x of hs) { ys.push(y); y += x }
        oben = ys
        hoch = hs
    }

    // Lange Wörter bekommen weiche Trennstellen (U+00AD), damit schmale Spalten nicht mitten im Wort umbrechen.
    // Bringt der Titel schon welche mit, bleiben sie unberührt.
    readonly property var anlaute: ["schr", "schl", "schw", "schm", "schn", "spr", "str", "pfl", "pfr", "sch", "st", "sp", "bl", "br", "dr", "fl", "fr", "gl", "gr", "kl", "kn", "kr", "pf", "pl", "pr", "tr", "zw", "ch", "ck", "ph", "th"]
    function trenne(t) {
        if (t.indexOf("\u00ad") >= 0) return t
        return t.replace(/[A-Za-zÄÖÜäöüß]{12,}/g, silben)
    }
    function silben(w) {
        const k = w.toLowerCase(), n = w.length, laut = "aeiouyäöü"
        let aus = "", von = 0, i = 1
        while (i < n) {
            if (laut.indexOf(k[i - 1]) < 0 || laut.indexOf(k[i]) >= 0) { i++; continue }
            let j = i
            while (j < n && laut.indexOf(k[j]) < 0) j++
            if (j >= n) break
            const g = k.substring(i, j)
            let an = 1
            for (const a of anlaute) if (g.length >= a.length && g.substr(g.length - a.length) === a) { an = a.length; break }
            let schnitt = j - an
            if (g.length >= 2 && /[tgkdnf]s$/.test(g)) schnitt = j        // Fugen-s bleibt vorn
            if (schnitt - von >= 3 && n - schnitt >= 3) { aus += w.substring(von, schnitt) + "\u00ad"; von = schnitt }
            i = j + 1
        }
        return aus + w.substring(von)
    }

    // Verteilt die Termine eines Tages; was nicht passt, wird zu "+n".
    function passe(rep, h, luft, mehrH) {
        const n = rep.count, hs = []
        let summe = 0, fest = 0
        for (let i = 0; i < n; i++) {
            const it = rep.itemAt(i)
            if (!it) return null
            hs.push(it.height)
            if (quer && it.modelData.ganz) { fest++; it.y = it.modelData.spur * 52; it.visible = true; continue }
            summe += it.height + (i > fest ? luft : 0)
        }
        const start = quer && spuren ? spuren * 52 + 26 : 0
        let k = n, y = start
        if (start + summe > h) {
            k = fest
            while (k < n && y + hs[k] + luft + mehrH <= h) { y += hs[k] + luft; k++ }
        }
        y = start
        for (let i = fest; i < n; i++) {
            const it = rep.itemAt(i)
            it.visible = i < k
            if (i < k) { it.y = y; y += hs[i] + luft }
        }
        return { passt: k, y: y }
    }

    function wahl(schritt) {
        // alle wählbaren Stellen der Woche der Reihe nach
        const st = []
        for (let t = 0; t < 7; t++) {
            const z = zellen.itemAt(t)
            if (!z) continue
            const n = z.passt + (z.mehr > 0 ? 1 : 0)
            for (let e = 0; e < n; e++) st.push([t, e])
        }
        if (!st.length) return
        let i = -1
        for (let j = 0; j < st.length; j++) if (st[j][0] === selT && st[j][1] === selE) i = j
        if (i < 0) {
            i = 0
            for (let j = 0; j < st.length; j++) if (tage[st[j][0]].tag >= heute) { i = j; break }
            if (schritt < 0) i = Math.max(0, i - 1)
        } else i = Math.max(0, Math.min(st.length - 1, i + schritt))
        selT = st[i][0]
        selE = st[i][1]
    }
    function oeffne(t, e) {
        if (t < 0 || e < 0 || !tage[t] || !tage[t].termine[e]) return
        offenT = t; offenE = e
        selT = t
        const z = zellen.itemAt(t)
        selE = z ? Math.min(e, z.passt) : e
        ansicht = "termin"
    }
    function zumMonat() {
        const t = selT >= 0 ? tage[selT].tag : heute >= tage[0].tag && heute <= tage[6].tag ? heute : stil.iso(plus(montag, 3))
        monat_.tag = stil.tag(t)
        ansicht = "monat"
    }
    function zurWoche(d) {
        montag = plus(d, -((d.getDay() + 6) % 7))
        selT = -1; selE = -1
        ansicht = "woche"
        zeige(false)
    }
    function neu() {
        let t = selT >= 0 ? tage[selT].tag : ""
        if (!t) t = heute >= tage[0].tag && heute <= tage[6].tag ? heute : tage[0].tag
        formLader.tag = t
        ansicht = "neu"
    }
    // Aus der Suche in die Woche des Termins, der Termin ist dann markiert
    property var ziel: null
    property string gesucht: ""           // letztes Suchwort: vom Treffer führt der Weg zurück in dieselbe Liste
    property int suchSel: 0
    property bool ausSuche: false
    function zurSuche() { ausSuche = false; selT = -1; selE = -1; ansicht = "suche" }
    function springe(t) {
        ausSuche = true
        const d = stil.tag(t.von)
        d.setDate(d.getDate() - (d.getDay() + 6) % 7)
        montag = d
        selT = -1; selE = -1
        ziel = t
        ansicht = "woche"
        zeige(false)
    }
    function markiereZiel() {
        if (!ziel || !hat) return
        const z = ziel, titel = trenne(z.titel || "–")
        for (let i = 0; i < 7; i++) {
            if (tage[i].tag !== z.von.substr(0, 10) && !(i === 0 && z.von.substr(0, 10) < tage[0].tag)) continue
            const e = tage[i].termine.findIndex(function(x) { return x.titel === titel && (x.ganz || x.zeit.substr(0, 5) === z.von.substr(11, 5)) })
            if (e >= 0) { selT = i; selE = e; ziel = null }
            return
        }
    }
    property var entwurf: null            // angefangener Termin, bleibt beim Schließen erhalten
    property var aenderung: null          // der Termin, der gerade geändert wird (wie ihn die Zentrale geliefert hat)
    function aendere(t) {
        if (!t || !t.von) return
        aenderung = t
        formLader.tag = t.von.substr(0, 10)
        ansicht = "neu"
    }
    function wocheVon(t) {
        const d = stil.tag(t.von)
        d.setDate(d.getDate() - (d.getDay() + 6) % 7)
        return d
    }
    // Sofort zeigen, was sich geändert hat; die Zentrale bestätigt beim nächsten Abgleich. neu fehlt: gelöscht.
    function ersetzt(alt, neu) {
        for (const m in wochen) {
            const l = wochen[m].o.termine, n = l.filter(function(x) { return !(x.titel === alt.titel && x.von === alt.von && x.kalender === alt.kalender) })
            if (n.length !== l.length) { wochen[m].o.termine = n; wochen[m].bild = "x" }
        }
        aenderung = null
        if (neu) {
            const m0 = wocheVon(neu), m = stil.iso(m0)
            if (wochen[m]) { wochen[m].o.termine.push(neu); wochen[m].bild = "x" }
            montag = m0
        }
        selT = -1; selE = -1
        ansicht = "woche"
        zeige(false)
    }
    function angelegt(t) {
        entwurf = null
        // sofort zeigen, die Zentrale bestätigt beim nächsten Abgleich
        const m0 = stil.tag(t.von)
        m0.setDate(m0.getDate() - (m0.getDay() + 6) % 7)
        const m = stil.iso(m0)
        if (wochen[m]) { wochen[m].o.termine.push(t); wochen[m].bild = "x" }
        montag = m0
        ansicht = "woche"
        zeige(false)
    }

    Keys.onPressed: function(ev) {
        if (ansicht !== "woche") return
        ev.accepted = true
        switch (stil.taste(ev)) {
        case Qt.Key_Left: case Qt.Key_PageUp: blaettere(-1); break
        case Qt.Key_Right: case Qt.Key_PageDown: blaettere(1); break
        case Qt.Key_Down: case Qt.Key_Tab: wahl(1); break
        case Qt.Key_Up: case Qt.Key_Backtab: wahl(-1); break
        case Qt.Key_Return: case Qt.Key_Enter: case Qt.Key_Space: oeffne(selT, selE); break
        case Qt.Key_Home: case Qt.Key_H: blaettere(0); break
        case Qt.Key_N: case Qt.Key_Plus: neu(); break
        case Qt.Key_R: zeige(true); break
        case Qt.Key_M: zumMonat(); break
        case Qt.Key_F: case Qt.Key_S: case Qt.Key_Slash: gesucht = ""; ansicht = "suche"; break
        case Qt.Key_Escape:
            if (ausSuche) zurSuche()
            else if (selT >= 0) { selT = -1; selE = -1 } else schliessen()
            break
        default: ev.accepted = false
        }
    }

    // ---------------------------------------------------------------- Monat
    Monat {
        id: monat_
        anchors.fill: parent
        visible: kal.ansicht === "monat"
        focus: visible
        stil: kal.stil
        netz: kal.netz
        monate: kal.monate
        kurz: kal.kurz
        heute: kal.heute
        aktiv: kal.aktiv && visible
        onWoche: function(d) { kal.zurWoche(d) }
        onNeu: function(t) { kal.zurWoche(stil.tag(t)); formLader.tag = t; kal.ansicht = "neu" }
        onSuche: kal.ansicht = "suche"
        onZu: kal.ansicht = "woche"
    }

    // ---------------------------------------------------------------- Woche
    Item {
        id: woche
        anchors.fill: parent
        visible: kal.ansicht === "woche"

        Kopf {
            id: kopf
            stil: kal.stil
            titel: kal.monat()
            neben: kal.absage || "KW " + kal.kw(kal.montag)
            lage: kal.absage ? "fehler" : kal.hat && kal.lage === "laden" ? "" : kal.lage === "laden" ? "wartet" : kal.lage === "einrichten" ? "" : kal.lage
            taten: (kal.ausSuche ? [{ s: "arrow_left", n: "zurSuche" }] : []).concat([{ s: "calendar", n: "monat" }, { s: "chevron_left", n: "vor" }, { s: "chevron_right", n: "nach" }, { s: "plus", n: "neu" }, { s: "lens", n: "suche" }, { s: "rotate", n: "frisch" }])
            onTitelGetippt: kal.blaettere(0)
            onTat: function(n) {
                if (n === "zurSuche") kal.zurSuche()
                else if (n === "monat") kal.zumMonat()
                else if (n === "vor") kal.blaettere(-1)
                else if (n === "nach") kal.blaettere(1)
                else if (n === "neu") kal.neu()
                else if (n === "suche") kal.ansicht = "suche"
                else kal.zeige(true)
            }
        }

        Item {
            id: feld
            visible: kal.lage !== "einrichten"
            x: stil.rand
            y: stil.kopf
            width: parent.width - 2 * stil.rand
            height: parent.height - stil.kopf - stil.fuss
            readonly property int spalte: Math.floor(width / 7)
            onHeightChanged: kal.teile(kal.tage)
            readonly property int tagKopf: 92

            Rectangle {
                visible: kal.quer
                y: feld.tagKopf
                width: parent.width; height: stil.linie
                color: stil.grau
            }

            Rectangle {
                visible: kal.quer && kal.spuren > 0
                y: feld.tagKopf + 16 + kal.spuren * 52 + 6
                width: parent.width; height: stil.linie
                color: stil.grau
            }

            Repeater {
                id: zellen
                model: kal.tage
                Item {
                    id: zelle
                    required property var modelData
                    required property int index
                    z: 7 - index                      // Balken über mehrere Tage liegen über den Tageslinien
                    property int passt: 0
                    property int mehr: 0
                    property int mehrY: 0
                    x: kal.quer ? index * feld.spalte : 0
                    y: kal.quer ? 0 : kal.oben[index]
                    width: kal.quer ? feld.spalte : feld.width
                    height: kal.quer ? feld.height : kal.hoch[index]

                    function richte() {
                        const r = kal.passe(rep, platz.height, kal.quer ? 22 : kal.luftH, kal.quer ? 40 : kal.zeileH)
                        if (!r) return
                        passt = r.passt
                        mehr = rep.count - r.passt
                        mehrY = r.y
                    }
                    Component.onCompleted: richte()

                    Rectangle {
                        visible: zelle.index > 0
                        width: kal.quer ? stil.linie : parent.width
                        height: kal.quer ? parent.height : stil.linie
                        color: stil.grau
                    }
                    Text {
                        x: kal.quer ? 16 : 0
                        y: kal.quer ? 30 : 30
                        text: kal.kurz[zelle.index]
                        color: zelle.modelData.heute ? "black" : stil.grau
                        font.family: stil.sans
                        font.pixelSize: 28
                    }
                    Rectangle {
                        visible: zelle.modelData.heute
                        x: kal.quer ? 64 : 48
                        y: 17
                        width: 60; height: 60; radius: 30
                        border.width: 3
                        border.color: "black"
                    }
                    Text {
                        x: kal.quer ? 64 : 48
                        y: 17
                        width: 60
                        height: 60
                        horizontalAlignment: zelle.modelData.heute || !kal.quer ? Text.AlignHCenter : Text.AlignLeft
                        verticalAlignment: Text.AlignVCenter
                        text: zelle.modelData.nr
                        font.family: stil.sans
                        font.pixelSize: 36
                    }
                    MouseArea {
                        width: kal.quer ? parent.width : 150
                        height: kal.quer ? feld.tagKopf : parent.height
                        onClicked: { kal.selT = zelle.index; kal.selE = -1; kal.neu() }
                    }
                    Item {
                        id: platz
                        x: kal.quer ? 14 : 150
                        y: kal.quer ? feld.tagKopf + (kal.spuren ? 16 : 24) : 22
                        width: parent.width - x - (kal.quer ? 12 : 0)
                        height: parent.height - y - 8
                        onHeightChanged: zelle.richte()
                        onWidthChanged: zelle.richte()

                        Repeater {
                            id: rep
                            model: zelle.modelData.termine
                            Item {
                                id: termin
                                required property var modelData
                                required property int index
                                readonly property bool gewaehlt: kal.selT === zelle.index && kal.selE === index
                                readonly property bool balken: kal.quer && modelData.ganz
                                width: platz.width + (balken && modelData.erster ? (modelData.tage - 1) * feld.spalte : 0)
                                height: balken ? 44 : kal.quer ? worte.height : kal.zeileH
                                onHeightChanged: if (!kal.quer) Qt.callLater(zelle.richte)
                                Rectangle {
                                    visible: termin.balken && termin.modelData.erster
                                    anchors.fill: parent
                                    border.width: stil.linie
                                    border.color: stil.grau
                                }
                                Text {
                                    visible: termin.balken && termin.modelData.erster
                                    x: 22
                                    width: parent.width - 30
                                    height: parent.height
                                    verticalAlignment: Text.AlignVCenter
                                    text: termin.modelData.titel
                                    textFormat: Text.PlainText
                                    elide: Text.ElideRight
                                    maximumLineCount: 1
                                    font.family: stil.schrift(text, stil.sans)
                                    font.pixelSize: stil.klein
                                }
                                Image {
                                    visible: !termin.balken || termin.modelData.erster
                                    width: 10
                                    height: parent.height
                                    fillMode: Image.TileVertically
                                    verticalAlignment: Image.AlignTop
                                    source: stil.striche[termin.modelData.strich]
                                }
                                Column {
                                    id: worte
                                    visible: kal.quer && !termin.balken
                                    x: 22
                                    width: parent.width - 22
                                    Text {
                                        visible: termin.modelData.zeit !== ""
                                        text: termin.modelData.zeit
                                        color: stil.grau
                                        font.family: stil.sans
                                        font.pixelSize: stil.klein
                                        lineHeight: 34; lineHeightMode: Text.FixedHeight
                                    }
                                    Text {
                                        width: parent.width
                                        text: termin.modelData.titel
                                        textFormat: Text.PlainText
                                        wrapMode: Text.Wrap
                                        maximumLineCount: 3
                                        elide: Text.ElideRight
                                        font.family: stil.schrift(text, stil.sans)
                                        font.pixelSize: 28
                                        lineHeight: 36; lineHeightMode: Text.FixedHeight
                                    }
                                }
                                Text {
                                    visible: !kal.quer
                                    x: 26
                                    width: 190
                                    height: parent.height
                                    verticalAlignment: Text.AlignVCenter
                                    text: termin.modelData.zeit
                                    color: stil.grau
                                    font.family: stil.sans
                                    font.pixelSize: stil.klein
                                }
                                Text {
                                    visible: !kal.quer
                                    x: termin.modelData.ganz ? 26 : 216
                                    width: parent.width - x
                                    height: parent.height
                                    verticalAlignment: Text.AlignVCenter
                                    text: termin.modelData.titel
                                    textFormat: Text.PlainText
                                    elide: Text.ElideRight
                                    maximumLineCount: 1
                                    font.family: stil.schrift(text, stil.sans)
                                    font.pixelSize: stil.text
                                }
                                Rectangle {
                                    visible: termin.gewaehlt
                                    x: -8; y: kal.quer ? -8 : -2
                                    width: parent.width + 14
                                    height: parent.height + (kal.quer ? 16 : 4)
                                    color: "transparent"
                                    border.width: 3
                                    border.color: "black"
                                }
                                MouseArea {
                                    anchors.fill: parent
                                    anchors.margins: kal.quer ? -10 : -3
                                    onClicked: kal.oeffne(zelle.index, termin.index)
                                }
                            }
                        }
                        Text {
                            visible: zelle.mehr > 0
                            y: zelle.mehrY
                            x: kal.quer ? 22 : 26
                            height: 40
                            verticalAlignment: Text.AlignVCenter
                            text: "+" + zelle.mehr
                            font.family: stil.sans
                            font.pixelSize: 28
                            font.underline: kal.selT === zelle.index && kal.selE === zelle.passt
                            MouseArea {
                                anchors.fill: parent
                                anchors.margins: -20
                                onClicked: kal.oeffne(zelle.index, zelle.passt)
                            }
                        }
                    }
                }
            }
        }

        Rectangle {
            x: stil.rand
            y: parent.height - stil.fuss
            width: parent.width - 2 * stil.rand
            height: stil.linie
            color: stil.grau
        }
        Row {
            x: stil.rand
            y: parent.height - stil.fuss + 2
            height: stil.fuss - 2
            spacing: 40
            Repeater {
                model: kal.kalender
                Row {
                    required property string modelData
                    required property int index
                    height: parent.height
                    spacing: 6
                    Image {
                        anchors.verticalCenter: parent.verticalCenter
                        width: 10; height: 30
                        fillMode: Image.TileVertically
                        verticalAlignment: Image.AlignTop
                        source: stil.striche[index % 6]
                    }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: modelData
                        textFormat: Text.PlainText
                        color: stil.grau
                        font.family: stil.schrift(text, stil.sans)
                        font.pixelSize: stil.klein
                        font.strikeout: kal.gestoert.indexOf(modelData) >= 0
                    }
                }
            }
        }
        Zustand {
            stil: kal.stil
            anchors.fill: feld
            lage: kal.lage === "einrichten" || (kal.lage === "fehler" || kal.lage === "netz") && !kal.hat ? kal.lage : ""
            satz: kal.satz
        }
    }

    // ---------------------------------------------------------------- Termin
    Loader {
        id: terminLader
        anchors.fill: parent
        active: kal.ansicht === "termin"
        focus: active
        sourceComponent: FocusScope {
            id: tv
            focus: true
            readonly property var liste: kal.tage[kal.offenT] ? kal.tage[kal.offenT].termine : []
            readonly property var t: liste[kal.offenE] || ({ titel: "", ort: "", notiz: "", kalender: "", zeit: "", strich: 0 })
            property string lage: ""
            property string satz: ""
            property bool sicher: false       // Löschen braucht zwei Griffe: es gibt kein Zurück
            onTChanged: { sicher = false; satz = ""; lage = "" }
            function schritt(n) {
                const e = kal.offenE + n
                if (e >= 0 && e < liste.length) kal.oeffne(kal.offenT, e)
            }
            function loesche() {
                const a = t.roh
                if (!a || lage === "wartet") return
                if (!sicher) { sicher = true; satz = "Noch einmal: löschen"; return }
                lage = "wartet"; satz = ""
                kal.netz.sende("/z/kalender/loeschen", { kalender: a.kalender, titel: a.titel, von: a.von, bis: a.bis || a.von, ganz: !!a.ganz }, function(s, o) {
                    sicher = false
                    if (s === 200) { lage = ""; kal.ersetzt(a, null) }
                    else if (s === 0 || s === 503) lage = "netz"
                    else { lage = "fehler"; satz = o && o.fehler ? o.fehler : "" }
                })
            }
            Keys.onPressed: function(ev) {
                ev.accepted = true
                const k = stil.taste(ev)
                if (k !== Qt.Key_D && k !== Qt.Key_Delete && sicher) { sicher = false; satz = "" }
                switch (k) {
                case Qt.Key_E: kal.aendere(t.roh); break
                case Qt.Key_D: case Qt.Key_Delete: loesche(); break
                case Qt.Key_Escape: case Qt.Key_Backspace: case Qt.Key_Return: case Qt.Key_Enter: kal.ansicht = "woche"; break
                case Qt.Key_Left: case Qt.Key_Up: schritt(-1); break
                case Qt.Key_Right: case Qt.Key_Down: case Qt.Key_Space: schritt(1); break
                default: ev.accepted = false
                }
            }
            Kopf {
                stil: kal.stil
                titel: kal.lang[kal.offenT] + ", " + kal.tage[kal.offenT].nr + ". " + kal.monate[kal.stil.tag(kal.tage[kal.offenT].tag).getMonth()]
                lage: tv.lage
                neben: tv.satz || (tv.liste.length > 1 ? (kal.offenE + 1) + " / " + tv.liste.length : "")
                taten: (tv.liste.length > 1
                       ? [{ s: "arrow_left", n: "zu" }, { s: "chevron_left", n: "vor", aus: kal.offenE === 0 }, { s: "chevron_right", n: "nach", aus: kal.offenE >= tv.liste.length - 1 }]
                       : [{ s: "arrow_left", n: "zu" }]).concat([{ s: "text_edit", n: "aendern", aus: !tv.t.roh }, { s: "trashcan", n: "weg", aus: !tv.t.roh }])
                onTat: function(n) {
                    if (n !== "weg" && tv.sicher) { tv.sicher = false; tv.satz = "" }
                    if (n === "vor") tv.schritt(-1)
                    else if (n === "nach") tv.schritt(1)
                    else if (n === "aendern") kal.aendere(tv.t.roh)
                    else if (n === "weg") tv.loesche()
                    else kal.ansicht = "woche"
                }
            }
            Image {
                x: stil.rand
                y: stil.kopf + 64
                width: 10
                height: inhalt.height
                fillMode: Image.TileVertically
                verticalAlignment: Image.AlignTop
                source: stil.striche[tv.t.strich]
            }
            Column {
                id: inhalt
                x: stil.rand + 34
                y: stil.kopf + 64
                width: Math.min(parent.width - 2 * stil.rand - 34, 1100)
                spacing: 28
                Text {
                    width: parent.width
                    text: tv.t.titel
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    maximumLineCount: 3
                    elide: Text.ElideRight
                    horizontalAlignment: Text.AlignLeft
                    font.family: stil.schrift(text, stil.lese)
                    font.pixelSize: 52
                }
                Repeater {
                    model: [{ s: "clock", w: tv.t.zeit || "ganztägig" }, { s: "compass", w: tv.t.ort }, { s: "note", w: tv.t.notiz }]
                    Item {
                        required property var modelData
                        visible: modelData.w !== ""
                        width: inhalt.width
                        height: Math.max(48, wert.height)
                        Image {
                            y: 2
                            source: "qrc:/ark/icons/" + modelData.s
                            sourceSize.width: 40; sourceSize.height: 40
                        }
                        Text {
                            id: wert
                            x: 64
                            width: parent.width - 64
                            text: modelData.w
                            textFormat: Text.PlainText
                            wrapMode: Text.Wrap
                            maximumLineCount: 8
                            elide: Text.ElideRight
                            horizontalAlignment: Text.AlignLeft
                            font.family: stil.schrift(text, stil.sans)
                            font.pixelSize: 32
                            lineHeight: 44; lineHeightMode: Text.FixedHeight
                        }
                    }
                }
                Text {
                    x: 64
                    text: tv.t.kalender
                    textFormat: Text.PlainText
                    color: stil.grau
                    font.family: stil.sans
                    font.pixelSize: 28
                }
            }
        }
    }

    // ---------------------------------------------------------------- Suche
    Loader {
        anchors.fill: parent
        active: kal.ansicht === "suche"
        focus: active
        onLoaded: item.beginne()
        sourceComponent: FocusScope {
            id: su
            focus: true
            property var treffer: []
            property string gesucht: ""
            property string lage: ""
            property string satz: ""
            property int sel: 0
            readonly property int je: Math.max(1, Math.floor((height - stil.kopf - 88 - stil.fuss) / 112))
            readonly property int seite: Math.floor(sel / je)
            readonly property int seiten: Math.max(1, Math.ceil(treffer.length / je))
            function beginne() {
                if (kal.gesucht) { zeile.text = kal.gesucht; suche() }
                zeile.fasse()
            }
            function geh(n) { sel = Math.max(0, Math.min(treffer.length - 1, sel + n)) }
            function suche() {
                const w = zeile.text.trim()
                if (!w) return
                gesucht = w
                kal.gesucht = w
                lage = "wartet"
                kal.netz.hole("/z/kalender?suche=" + encodeURIComponent(w), function(s, o) {
                    if (!su || w !== gesucht) return
                    lage = s === 200 && o ? "" : s === 0 || s === 503 ? "netz" : "fehler"
                    satz = o && o.fehler && s !== 200 ? o.fehler : o && o.fehlt ? "wird noch eingelesen" : ""
                    if (s === 200 && o) { treffer = o.termine; sel = kal.suchSel < treffer.length ? kal.suchSel : 0; kal.suchSel = 0 }
                })
            }
            function wann(t) {
                const d = stil.tag(t.von), j = d.getFullYear()
                return kal.kurz[(d.getDay() + 6) % 7] + " " + d.getDate() + "." + (d.getMonth() + 1) + "." + (j === new Date().getFullYear() ? "" : j) + (t.ganz ? "" : "  " + t.von.substr(11, 5))
            }
            function lenke(ev) {
                switch (ev.key) {
                case Qt.Key_Down: case Qt.Key_Tab: geh(1); return true
                case Qt.Key_Up: case Qt.Key_Backtab: geh(-1); return true
                case Qt.Key_PageUp: geh(-je); return true
                case Qt.Key_PageDown: geh(je); return true
                }
                return false
            }
            Keys.onPressed: function(ev) {
                const k = stil.taste(ev)
                ev.accepted = true
                if (k === Qt.Key_Escape) { kal.gesucht = ""; kal.ansicht = "woche" }
                else if ((k === Qt.Key_Return || k === Qt.Key_Enter) && treffer[sel]) { kal.suchSel = sel; kal.springe(treffer[sel]) }
                else ev.accepted = lenke(ev) || zeile.nimm(ev)
            }
            Kopf {
                stil: kal.stil
                titel: "Termine"
                eingabe: zeile.fasse
                neben: su.satz
                lage: su.lage
                taten: [{ s: "arrow_left", n: "zu" }, { s: "chevron_left", n: "vor", aus: su.seite === 0 }, { s: "chevron_right", n: "nach", aus: su.seite >= su.seiten - 1 }]
                onTat: function(n) {
                    if (n === "vor") su.geh(-su.je)
                    else if (n === "nach") su.geh(su.je)
                    else { kal.gesucht = ""; kal.ansicht = "woche" }
                }
            }
            Suchzeile {
                id: zeile
                stil: kal.stil
                lenke: su.lenke
                onLos: { if (text.trim() === su.gesucht && su.treffer[su.sel]) kal.springe(su.treffer[su.sel]); else su.suche() }
                onZu: { kal.gesucht = ""; if (leer) kal.ansicht = "woche"; else { text = ""; su.treffer = []; su.gesucht = ""; su.lage = "" } }
            }
            Repeater {
                model: su.treffer.slice(su.seite * su.je, (su.seite + 1) * su.je)
                Item {
                    id: fund
                    required property var modelData
                    required property int index
                    readonly property int nr: su.seite * su.je + index
                    y: stil.kopf + 88 + index * 112
                    width: su.width
                    height: 112
                    Rectangle { visible: su.sel === fund.nr; x: stil.rand - 28; y: 22; width: 6; height: parent.height - 44; color: "black" }
                    Text {
                        x: stil.rand; y: 14
                        width: parent.width - 2 * stil.rand
                        text: fund.modelData.titel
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
                        text: su.wann(fund.modelData) + "  ·  " + fund.modelData.kalender + (fund.modelData.ort ? "  ·  " + fund.modelData.ort.replace(/\s+/g, " ") : "")
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        maximumLineCount: 1
                        color: stil.grau
                        font.family: stil.sans
                        font.pixelSize: stil.klein
                    }
                    Rectangle { x: stil.rand; y: parent.height - 2; width: parent.width - 2 * stil.rand; height: stil.linie; color: stil.grau }
                    MouseArea { anchors.fill: parent; onClicked: kal.springe(fund.modelData) }
                }
            }
            Zustand {
                stil: kal.stil
                anchors.fill: parent
                lage: su.treffer.length || su.gesucht === "" ? "" : su.lage === "" ? "nichts" : su.lage === "wartet" ? "laden" : su.lage
                satz: lage === "nichts" ? "Kein Termin" : su.satz
            }
            Text {
                anchors.right: parent.right
                anchors.rightMargin: stil.rand
                y: parent.height - stil.fuss
                height: stil.fuss
                verticalAlignment: Text.AlignVCenter
                visible: su.seiten > 1
                text: (su.seite + 1) + " / " + su.seiten
                color: stil.grau
                font.family: stil.sans; font.pixelSize: stil.klein
            }
        }
    }

    // ---------------------------------------------------------------- Neuer Termin
    Loader {
        id: formLader
        property string tag
        anchors.fill: parent
        active: kal.ansicht === "neu"
        focus: active
        sourceComponent: FocusScope {
            id: form
            focus: true
            property int f: 0                 // 0 Titel, 1 Tag, 2 von, 3 bis, 4 Kalender
            property date tag: kal.stil.tag(formLader.tag)
            property int von: start()         // Minuten, -1 = ganztägig
            property int bis: von + 60
            property int tage: 1              // ganztägig: so viele Tage
            property int k: 0
            property string ziffern: ""
            property string lage: ""
            property string satz: ""
            onFChanged: ziffern = ""
            Component.onCompleted: {
                const a = kal.aenderung
                if (a) {
                    const min = function(t) { return +t.substr(11, 2) * 60 + +t.substr(14, 2) }
                    eingabe.text = a.titel
                    k = Math.max(0, kal.kalender.indexOf(a.kalender))
                    if (a.ganz) {
                        von = -1
                        tage = Math.max(1, Math.min(60, Math.round((kal.stil.tag((a.bis || a.von).substr(0, 10)) - kal.stil.tag(a.von.substr(0, 10))) / 86400000) + 1))
                    } else {
                        von = min(a.von)
                        const d = Math.round((kal.stil.tag((a.bis || a.von).substr(0, 10)) - kal.stil.tag(a.von.substr(0, 10))) / 86400000)
                        bis = a.bis && a.bis.length > 10 ? Math.max(von + 5, Math.min(von + 1435, min(a.bis) + 1440 * d)) : von + 60
                    }
                    return
                }
                const e = kal.entwurf
                if (!e) return
                eingabe.text = e.titel
                tag = e.tag; von = e.von; bis = e.bis; k = e.k; tage = e.tage || 1
            }
            function weg() {
                if (kal.aenderung) { kal.aenderung = null; kal.ansicht = "woche"; return }
                kal.entwurf = eingabe.text.trim() ? { titel: eingabe.text, tag: tag, von: von, bis: bis, k: k, tage: tage } : null
                kal.ansicht = "woche"
            }

            function start() { const d = new Date(); return Math.min(22, d.getHours() + 1) * 60 }
            function uhr(m) { const n = ((m % 1440) + 1440) % 1440; return stil.zwei(Math.floor(n / 60)) + ":" + stil.zwei(n % 60) }
            function endeText() { const d = kal.plus(tag, tage - 1); return kal.kurz[(d.getDay() + 6) % 7] + " " + d.getDate() + "." + (d.getMonth() + 1) + "." }
            function tagText() { return kal.kurz[(tag.getDay() + 6) % 7] + " " + tag.getDate() + "." + (tag.getMonth() + 1) + "." }
            function setzeVon(m) {
                const dauer = von >= 0 ? bis - von : 60
                von = Math.max(0, Math.min(1425, m))
                bis = von + dauer
            }
            function setzeBis(m) {
                if (von < 0) return
                bis = Math.max(von + 5, Math.min(von + 1435, m))
            }
            function dreh(n) {
                ziffern = ""
                if (f === 1) tag = kal.plus(tag, n)
                else if (f === 2) { if (von === 0 && n < 0) von = -1; else setzeVon((von < 0 ? start() - 15 * n : von) + 15 * n) }      // unter 00:00 liegt "ganztägig", auch für den Finger
                else if (f === 3) { if (von < 0) tage = Math.max(1, Math.min(60, tage + n)); else setzeBis(bis + 15 * n) }
                else if (f === 4 && kal.kalender.length && !kal.aenderung) k = (k + n + kal.kalender.length) % kal.kalender.length   // ein Termin bleibt in seinem Kalender
            }
            function zeit(z) {
                // "9" 09:00, "14" 14:00, "930" 09:30, "1430" 14:30
                let h, m = 0
                if (z.length <= 2) { h = +z; if (h > 23) { h = +z[0]; m = +z[1] * 10 } }
                else if (z.length === 3) { if (+z.substr(0, 2) > 23) { h = +z[0]; m = +z.substr(1) } else { h = +z.substr(0, 2); m = +z[2] * 10 } }
                else { h = +z.substr(0, 2); m = +z.substr(2) }
                return h > 23 || m > 59 ? -1 : h * 60 + m
            }
            function ziffer(c) {
                ziffern = ziffern.length >= 4 ? c : ziffern + c
                if (f === 1) {
                    const z = ziffern
                    const t = +z.substr(0, 2), mo = z.length > 2 ? +z.substr(2) : tag.getMonth() + 1
                    if (t < 1 || t > 31 || mo < 1 || mo > 12) return
                    let j = tag.getFullYear()
                    const heute = new Date()
                    heute.setHours(0, 0, 0, 0)
                    let d = new Date(j, mo - 1, t)
                    if (z.length > 2 && d < heute && heute.getFullYear() === j) d = new Date(j + 1, mo - 1, t)
                    if (d.getDate() === t) tag = d
                } else {
                    const m = zeit(ziffern)
                    if (m < 0) return
                    if (f === 2) setzeVon(m)
                    else setzeBis(m <= von ? m + 1440 : m)
                }
            }
            function sichere() {
                const titel = eingabe.text.trim()
                if (!titel) { f = 0; return }
                if (lage === "wartet") return
                const t = stil.iso(tag)
                const o = { titel: titel, ganz: von < 0, kalender: kal.kalender[k] || "" }
                if (von < 0) { o.von = t; o.bis = stil.iso(kal.plus(tag, tage - 1)) }
                else {
                    o.von = t + "T" + uhr(von)
                    o.bis = stil.iso(kal.plus(tag, bis >= 1440 ? 1 : 0)) + "T" + uhr(bis)
                }
                lage = "wartet"
                satz = ""
                const alt = kal.aenderung
                if (alt) {
                    o.kalender = alt.kalender; o.ort = alt.ort || ""; o.notiz = alt.notiz || ""
                    kal.netz.sende("/z/kalender/aendern", { alt: { kalender: alt.kalender, titel: alt.titel, von: alt.von, bis: alt.bis || alt.von, ganz: !!alt.ganz }, neu: o }, function(s, a) {
                        if (s === 200) { lage = ""; kal.ersetzt(alt, o) }
                        else if (s === 0 || s === 503) lage = "netz"
                        else { lage = "fehler"; satz = a && a.fehler ? a.fehler : "" }
                    })
                    return
                }
                kal.netz.sende("/z/kalender", o, function(s, a) {
                    if (s === 200 || s === 202) { lage = ""; kal.angelegt(o) }
                    else if (s === 0 || s === 503) lage = "netz"
                    else { lage = "fehler"; satz = a && a.fehler ? a.fehler : "" }
                })
            }

            Keys.onPressed: function(ev) {
                ev.accepted = true
                const k = stil.taste(ev)
                if (k === Qt.Key_Escape) weg()
                else if (k === Qt.Key_Return || k === Qt.Key_Enter) sichere()
                else if (k === Qt.Key_Tab || k === Qt.Key_Down) f = Math.min(4, f + 1)
                else if (k === Qt.Key_Backtab || k === Qt.Key_Up) f = Math.max(0, f - 1)
                else if (f > 0 && k === Qt.Key_Left) dreh(-1)
                else if (f > 0 && (k === Qt.Key_Right || k === Qt.Key_Space)) dreh(1)
                else if (f > 0 && k >= Qt.Key_0 && k <= Qt.Key_9) { if (f < 4) ziffer(String(k - Qt.Key_0)) }
                else if (f === 2 && (k === Qt.Key_Backspace || k === Qt.Key_Delete)) { von = -1; ziffern = "" }
                else ev.accepted = false
            }

            Kopf {
                id: fkopf
                stil: kal.stil
                symbol: kal.aenderung ? "text_edit" : "plus"
                titel: kal.monate[form.tag.getMonth()]
                eingabe: function() { form.f = 0; eingabe.forceActiveFocus() }
                lage: form.lage
                neben: form.satz
                taten: [{ s: "arrow_left", n: "zu" }, { s: "checkmark", n: "ja" }]
                onTat: function(n) { if (n === "ja") form.sichere(); else form.weg() }
            }
            Zeichenart { id: art; x: stil.rand; y: stil.kopf; width: reihen.width; height: 112; ziel: eingabe }
            Column {
                id: reihen
                x: stil.rand
                y: stil.kopf
                width: stil.spalte(parent.width - 2 * stil.rand, 1100)
                Repeater {
                    model: [{ s: "text_t" }, { s: "calendar" }, { s: "clock" }, { s: "layers" }]
                    Item {
                        id: reihe
                        required property var modelData
                        required property int index
                        readonly property bool dran: index === 0 ? form.f === 0 : index === 1 ? form.f === 1 : index === 2 ? form.f === 2 || form.f === 3 : form.f === 4
                        width: reihen.width
                        height: 112
                        Rectangle { visible: reihe.dran; x: -24; y: 28; width: 6; height: 56; color: "black" }
                        Image {
                            anchors.verticalCenter: parent.verticalCenter
                            source: "qrc:/ark/icons/" + reihe.modelData.s
                            sourceSize.width: 40; sourceSize.height: 40
                        }
                        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: stil.linie; color: reihe.index === 0 ? "black" : stil.grau }
                        MouseArea {
                            anchors.fill: parent
                            onClicked: function(m) { form.f = reihe.index < 2 ? reihe.index : reihe.index === 2 ? (m.x > 330 ? 3 : 2) : 4; if (form.f === 0) eingabe.forceActiveFocus(); else form.forceActiveFocus() }
                        }
                        Knopf {
                            visible: reihe.index > 0
                            anchors.right: rechts.left
                            anchors.verticalCenter: parent.verticalCenter
                            symbol: "chevron_left"
                            onGetippt: { if (!reihe.dran) form.f = reihe.index === 3 ? 4 : reihe.index; form.dreh(-1) }
                        }
                        Knopf {
                            id: rechts
                            visible: reihe.index > 0
                            anchors.right: parent.right
                            anchors.rightMargin: -20
                            anchors.verticalCenter: parent.verticalCenter
                            symbol: "chevron_right"
                            onGetippt: { if (!reihe.dran) form.f = reihe.index === 3 ? 4 : reihe.index; form.dreh(1) }
                        }
                    }
                }
            }
            TextInput {
                id: eingabe
                x: stil.rand + 72
                y: stil.kopf
                width: reihen.width - 72
                height: 112
                focus: form.f === 0
                verticalAlignment: TextInput.AlignVCenter
                clip: true
                font.family: stil.schrift(text, stil.sans)
                font.pixelSize: 36
                maximumLength: 120
                cursorDelegate: Rectangle { width: 2; color: "black"; visible: eingabe.activeFocus }
                onTextChanged: art.tippt()
            }
            Text {
                x: stil.rand + 72; y: stil.kopf + 112; height: 112
                verticalAlignment: Text.AlignVCenter
                text: form.tagText()
                font.family: stil.sans; font.pixelSize: 36
                font.underline: form.f === 1
            }
            Text {
                id: vonText
                x: stil.rand + 72; y: stil.kopf + 224; height: 112
                verticalAlignment: Text.AlignVCenter
                text: form.von < 0 ? "ganztägig" : form.uhr(form.von)
                font.family: stil.sans; font.pixelSize: 36
                font.underline: form.f === 2
            }
            Text {
                visible: form.von >= 0
                x: stil.rand + 72 + 130; y: stil.kopf + 224; height: 112
                verticalAlignment: Text.AlignVCenter
                text: "–"
                color: stil.grau
                font.family: stil.sans; font.pixelSize: 36
            }
            Text {
                // ganztägig: rechts daneben das Ende, mit den Pfeilen oder Links/Rechts tageweise
                x: stil.rand + 72 + (form.von < 0 ? 330 : 190); y: stil.kopf + 224; height: 112
                verticalAlignment: Text.AlignVCenter
                color: form.von < 0 && form.tage === 1 && form.f !== 3 ? stil.grau : "black"
                text: form.von >= 0 ? form.uhr(form.bis) : form.tage === 1 ? "1 Tag" : "bis " + form.endeText()
                font.family: stil.sans; font.pixelSize: 36
                font.underline: form.f === 3
            }
            Image {
                x: stil.rand + 72; y: stil.kopf + 336 + 36
                width: 10; height: 40
                fillMode: Image.TileVertically
                source: stil.striche[form.k % 6]
            }
            Text {
                x: stil.rand + 72 + 26; y: stil.kopf + 336; height: 112
                verticalAlignment: Text.AlignVCenter
                text: kal.kalender[form.k] || ""
                textFormat: Text.PlainText
                font.family: stil.sans; font.pixelSize: 36
                font.underline: form.f === 4
            }
        }
    }
}
