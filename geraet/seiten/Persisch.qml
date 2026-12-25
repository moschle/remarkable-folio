import QtQuick
import "Belegung.js" as Belegung

// Persisch schreiben in den eigenen Eingabefeldern. Strg+Leertaste: persische Belegung, Strg+K: Spicker dazu,
// Strg+P: Umschrift am Cursor (oder das Markierte) in persische Schrift, gleich noch einmal: zurück.
Item {
    id: ps
    required property Stil stil
    required property Netz netz
    property bool an: false
    property bool spicker: false
    property bool laeuft: false
    property string satz: ""
    property var letzte: null               // { feld, von, alt, neu }
    property int lauf: 0

    // Ohne Type Folio läge die Bildschirmtastatur über dem Spicker, der dann selbst als Tastatur dient
    onSpickerChanged: if (spicker) Qt.callLater(function() { Qt.inputMethod.hide() })
    function schalte() { an = !an; spicker = an }
    function setzeEin(feld, t) {
        const wahl = feld.selectionStart !== feld.selectionEnd
        if (wahl) feld.remove(feld.selectionStart, feld.selectionEnd)
        if (t === "\b") { if (!wahl && feld.cursorPosition > 0) feld.remove(feld.cursorPosition - 1, feld.cursorPosition); return }
        feld.insert(feld.cursorPosition, t)
    }
    // true: erledigt, das Feld soll die Taste nicht mehr sehen
    function taste(ev, feld) {
        if (stil.strg(ev)) {
            if (ev.key === Qt.Key_Space) { schalte(); return true }
            if (ev.key === Qt.Key_K) { spicker = !spicker; if (spicker) an = true; return true }
            if (ev.key === Qt.Key_P && !(ev.modifiers & Qt.ShiftModifier)) { wandle(feld); return true }
            return false
        }
        if (!an || feld.readOnly || ev.modifiers & Qt.AltModifier) return false
        const z = Belegung.persisch(ev.text, (ev.modifiers & Qt.ShiftModifier) !== 0)
        if (!z) return false
        setzeEin(feld, z)
        return true
    }
    function wandle(feld) {
        if (laeuft || feld.readOnly) return
        const t = feld.text, l = letzte
        satz = ""
        if (l && l.feld === feld && t.substr(l.von, l.neu.length) === l.neu && feld.cursorPosition === l.von + l.neu.length) {
            letzte = null
            feld.remove(l.von, l.von + l.neu.length)
            feld.insert(l.von, l.alt)
            return
        }
        let von = feld.selectionStart, bis = feld.selectionEnd
        if (von === bis) {
            von = t.lastIndexOf("\n", feld.cursorPosition - 1) + 1
            if (feld.cursorPosition === 0) von = 0
            bis = t.indexOf("\n", feld.cursorPosition)
            if (bis < 0) bis = t.length
        }
        const alt = t.substring(von, bis)
        if (!/[A-Za-zÀ-ɏ]/.test(alt)) return
        const nr = ++lauf
        laeuft = true
        netz.sende("/z/persisch", { text: alt }, function(s, o) {
            if (nr !== ps.lauf) return
            ps.laeuft = false
            if (s !== 200 || !o || !o.text) { ps.satz = o && o.fehler ? o.fehler : "Gerade nicht erreichbar."; return }
            if (!feld || feld.readOnly || feld.text.substring(von, bis) !== alt) return     // inzwischen weitergeschrieben
            feld.remove(von, bis)
            feld.insert(von, o.text)
            feld.cursorPosition = von + o.text.length
            ps.letzte = { feld: feld, von: von, alt: alt, neu: o.text }
        }, 60000)
    }
}
