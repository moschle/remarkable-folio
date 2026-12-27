import QtQuick

// Einziger Weg nach draußen: der Bote auf dem Gerät.
Item {
    id: netz
    property string bote: "http://127.0.0.1:8877"
    property bool aktiv: true
    property int frist: 20000             // Zeitüberschreitung einer Abfrage
    property var offen: []
    property var importeur: null          // function(pfad, ordner): Datei in die Bibliothek, kommt vom Wirt
    property var unklar: ({})             // Auftrag ohne Antwort -> { k, bis }: derselbe Auftrag gleich noch einmal trägt dieselbe Kennung

    onAktivChanged: if (!aktiv) ruhe()

    Timer {
        id: uhr
        interval: 1000
        repeat: true
        onTriggered: {
            const jetzt = Date.now(), rest = [], alt = []
            for (const e of netz.offen) (e.bis <= jetzt ? alt : rest).push(e)
            netz.offen = rest
            running = rest.length > 0
            for (const e of alt) { e.tot = true; e.x.abort(); e.merke(0); e.fertig(0, null) }
        }
    }

    // Abfragen fallen lassen (Antwort 0, die Seite lädt beim nächsten Zeigen neu), Aufträge (POST) laufen zu Ende
    function ruhe() {
        const rest = [], alt = []
        for (const e of offen) {
            if (e.post) rest.push(e)
            else alt.push(e)
        }
        offen = rest
        uhr.running = rest.length > 0
        for (const e of alt) { e.tot = true; e.x.abort(); e.fertig(0, null) }
    }

    function kennung() {
        let s = ""
        for (let i = 0; i < 32; i++) {
            const z = i === 12 ? 4 : i === 16 ? 8 + Math.floor(Math.random() * 4) : Math.floor(Math.random() * 16)
            s += z.toString(16)
            if (i === 7 || i === 11 || i === 15 || i === 19) s += "-"
        }
        return s
    }

    function auf(art, pfad, daten, fertig, dauer) {
        const x = new XMLHttpRequest()
        const e = { x: x, bis: Date.now() + dauer, fertig: fertig, tot: false, post: art === "POST" }
        const text = e.post ? JSON.stringify(daten || {}) : undefined
        const marke = pfad + " " + text, alt = unklar[marke]
        const einmal = !/^\/z\/(anki\/(zurueck|abgleich|klappen)|claude\/neu)$/.test(pfad)   // diese dürfen gleich noch einmal wirken
        const k = einmal && alt && alt.bis > Date.now() ? alt.k : kennung()
        // Ohne Antwort kann der Auftrag trotzdem angekommen sein (Mail, Termin): die Zentrale führt eine Kennung nur einmal aus
        e.merke = function(s) {
            if (!e.post) return
            if (s === 0) unklar[marke] = { k: k, bis: Date.now() + 600000 }
            else delete unklar[marke]
        }
        x.onreadystatechange = function() {
            if (x.readyState !== XMLHttpRequest.DONE || e.tot) return
            e.tot = true
            const i = netz.offen.indexOf(e)
            if (i >= 0) netz.offen.splice(i, 1)
            let o = null
            if (x.responseText) try { o = JSON.parse(x.responseText) } catch (f) { o = null }
            e.merke(x.status)
            fertig(x.status, o)
        }
        x.open(art, bote + pfad)
        if (e.post) {
            x.setRequestHeader("Content-Type", "application/json")
            x.setRequestHeader("X-Kennung", k)
        }
        offen.push(e)
        uhr.running = true
        x.send(text)
    }
    // Entwürfe liegen beim Boten und überstehen so einen Neustart. Gespeichert wird höchstens alle zwei Sekunden.
    property var ungesichert: ({})
    function entwurf(bereich, fertig) { hole("/entwuerfe", function(s, o) { if (s === 200 && o && o[bereich] !== undefined) fertig(o[bereich]) }, 5000) }
    function merkeEntwurf(bereich, inhalt) { ungesichert[bereich] = inhalt; if (!merkuhr.running) merkuhr.start() }
    Timer {
        id: merkuhr
        interval: 2000
        onTriggered: {
            const w = netz.ungesichert
            netz.ungesichert = ({})
            for (const b in w) netz.sende("/entwuerfe", { bereich: b, inhalt: w[b] }, null, 10000)
        }
    }

    function hole(pfad, fertig, dauer) { auf("GET", pfad, null, fertig, dauer || netz.frist) }
    function sende(pfad, daten, fertig, dauer) { auf("POST", pfad, daten, fertig || function() {}, dauer || 70000) }   // der Bote antwortet spätestens nach 60 s

    function bild(o) {
        const s = o.stand
        delete o.stand
        const b = JSON.stringify(o)
        if (s !== undefined) o.stand = s
        return b
    }

    // Erst der Vorrat, dann live. ziel(o, bild, live) nur, wenn sich gegenüber "zeigt" etwas geändert hat.
    // schluss(lage, satz): "" gut, "netz", "einrichten", "fehler"
    function lade(pfad, zeigt, ziel, schluss) {
        const lauf = { live: false, bild: zeigt || "", liest: !zeigt, dann: null }
        // Ohne Netz ist die Absage oft schneller da als der Vorrat vom Speicher: dann erst den Vorrat zeigen
        const ende = function(l, satz) {
            if (lauf.liest) lauf.dann = function() { schluss(l, satz) }
            else schluss(l, satz)
        }
        if (lauf.liest) hole("/vorrat/" + pfad, function(s, o) {
            lauf.liest = false
            if (!lauf.live && s === 200 && o) {
                lauf.bild = bild(o)
                ziel(o, lauf.bild, false)
            }
            if (lauf.dann) lauf.dann()
        }, Math.min(5000, frist))
        hole("/z/" + pfad, function(s, o) {
            if (s === 200 && o) {
                lauf.live = true
                const b = bild(o)
                if (b !== lauf.bild) { lauf.bild = b; ziel(o, b, true) }
                schluss("", "")
            } else if (s === 409 && o && o.einrichten) ende("einrichten", o.fehler || "")
            else if (s === 0 || s === 503 || s === 502 || s === 504) ende("netz", "")
            else ende("fehler", o && o.fehler ? o.fehler : "")
        })
    }
}
