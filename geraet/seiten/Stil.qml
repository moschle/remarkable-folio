import QtQuick

// Maße und Schriften, angelehnt an ark/tokens/Style.qml des Geräts
QtObject {
    readonly property string sans: "reMarkable Sans"
    readonly property string serif: "reMarkable Serif Small"   // Titel wie "My files"
    readonly property string lese: "EB Garamond"
    property string persisch: "Vazirmatn"
    readonly property color grau: "#555555"
    readonly property int rand: 32
    readonly property int linie: 2
    readonly property int klein: 26
    readonly property int text: 30
    readonly property int kopf: 120
    readonly property int fuss: 64
    property bool finger: false           // kein Type Folio dran: die Titelzeile zeigt den Knopf für die Bildschirmtastatur
    property bool offen: false            // die Bildschirmtastatur steht
    signal blende(bool auf)
    // Striche der Kalender, 10 px breit, senkrecht kachelbar
    readonly property var striche: [
        "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAoAAAAECAAAAACSU/ERAAAAEUlEQVR42mNgAIL/YMBAiAkA3lsX6Xwi490AAAAASUVORK5CYII=",
        "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAoAAAAECAAAAACSU/ERAAAAFElEQVR42mNgYGD4//8/iGQgxAQAUucP8Yn6A54AAAAASUVORK5CYII=",
        "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAoAAAAUCAAAAACRhfOKAAAAFklEQVR42mNgAIL/YMAwYMz/cEBVJgBLpJdpqI0LcAAAAABJRU5ErkJggg==",
        "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAoAAAAKCAAAAACoWZBhAAAAFklEQVR42mNgAIL/YMBAkPkfDshkAgC9g1Otvy0R3AAAAABJRU5ErkJggg==",
        "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAoAAAAECAAAAACSU/ERAAAAD0lEQVR42mNggIH/DISYAEXmA/0eMcrrAAAAAElFTkSuQmCC",
        "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAoAAAAKCAAAAACoWZBhAAAAFElEQVR42mNggIH/DCjM/yBAbSYA5Pkxz9LKiPUAAAAASUVORK5CYII="
    ]
    readonly property var arabisch: /[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]/

    // Das Type Folio hat kein Esc; Strg+W schließt wie im Original
    function strg(ev) { return (ev.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) !== 0 }
    function taste(ev) { return ev.key === Qt.Key_W && strg(ev) ? Qt.Key_Escape : ev.key }
    // Vazirmatn nur für überwiegend persischen Text; einzelne Wörter ersetzt Qt Zeichen für Zeichen
    function schrift(t, sonst) {
        if (!t || !arabisch.test(t)) return sonst
        let a = 0, l = 0
        for (const z of t.substr(0, 2000)) if (arabisch.test(z)) a++; else if (/[A-Za-zÀ-ɏ]/.test(z)) l++
        return a > l ? persisch : sonst
    }
    function rtl(t) { return !!t && arabisch.test(t.substr(0, 40)) }
    function zwei(n) { return n < 10 ? "0" + n : "" + n }
    function iso(d) { return d.getFullYear() + "-" + zwei(d.getMonth() + 1) + "-" + zwei(d.getDate()) }
    function tag(s) { return new Date(+s.substr(0, 4), +s.substr(5, 2) - 1, +s.substr(8, 2)) }
    // "2026-12-23T09:00" -> "09:00" heute, sonst "23.12."
    function wann(s) {
        if (!s) return ""
        if (s.length > 10 && s.substr(0, 10) === iso(new Date())) return s.substr(11, 5)
        return +s.substr(8, 2) + "." + +s.substr(5, 2) + "."
    }
    // Schreibrichtung eines Absatzes festlegen, wenn die Zentrale sie mitliefert
    function gerichtet(t, r) {
        if (!t || !arabisch.test(t)) return t || ""
        const m = r ? "\u200f" : "\u200e"
        return m + t.replace(/\n/g, "\n" + m)
    }
    // Lesebreite: quer eine begrenzte Spalte, hochkant die ganze Seite (sonst bliebe rechts ein schmaler leerer Streifen)
    function spalte(platz, grenze) { return platz < 1500 ? platz : Math.min(grenze, platz) }
    function rein(t) { return t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;") }
}
