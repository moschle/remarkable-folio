.pragma library
.import "Kursdaten.js" as Daten
.import "Belegung.js" as Belegung
// Der Kurs: welche Zeichen neu sind und welche Zeilen daraus entstehen. Ohne Anzeige, ohne Speicher.

var HALB = Belegung.HALB
var kurs = {
    // "Aa": ab hier große Buchstaben
    de: ["fjdk", "slaö", "en", "ir", "tu", "gh", "cm", "Aa", "bw", "oz", "vp", "äü", "ß,.", "xyq", "?!-:;", "12345", "67890"],
    fa: ["بتین", "سمشک", "الگ", "رد", "وه", "خز", "قف", "عغ", "حج", "چپ", "صض", "طظ", "ثذ", "آژئ", HALB, "،.؟", "«»؛:!", "۱۲۳۴۵", "۶۷۸۹۰"]
}
var ENG = 0.95                                          // so genau muss eine Runde sein, damit es weitergeht

function laenge(s) { return kurs[s].length }            // Lektion "laenge": freies Üben mit Sätzen
function gross(s, n) { return s === "de" && n >= kurs.de.indexOf("Aa") }
function neue(s, n) {
    const g = kurs[s][n]
    return !g ? [] : g === "Aa" ? [] : Array.from(g)
}
function bekannt(s, n) {
    let t = ""
    for (let i = 0; i <= n && i < kurs[s].length; i++) if (kurs[s][i] !== "Aa") t += kurs[s][i]
    return t
}
function passt(w, menge, g) {
    for (const z of w) if (z !== " " && menge.indexOf(z) < 0 && !(g && menge.indexOf(z.toLowerCase()) >= 0)) return false
    return true
}
function zufall(l) { return l[Math.floor(Math.random() * l.length)] }
function mische(l) {
    const r = l.slice()
    for (let i = r.length - 1; i > 0; i--) { const k = Math.floor(Math.random() * (i + 1)); [r[i], r[k]] = [r[k], r[i]] }
    return r
}
function fuelle(stueck, lang) {
    let t = "", vor = ""
    for (let i = 0; i < 200; i++) {
        let w = stueck()
        for (let k = 0; k < 8 && w === vor; k++) w = stueck()
        if (t && t.length + 1 + w.length > lang) break
        t += (t ? " " : "") + w
        vor = w
    }
    return t
}

// Wie schwer ein Wort gerade ist: neue Zeichen zählen am meisten, dann die mit Fehlern und langem Zögern
function gewicht(w, neu, werte, mittel) {
    let g = 0
    for (const z of w) {
        const e = werte[z]
        if (neu.indexOf(z) >= 0) g += 2
        if (e) g += 6 * e[0] + (mittel > 0 ? Math.max(0, Math.min(1.5, e[1] / mittel - 1.2)) : 0)
    }
    return g / Math.sqrt(w.length)
}
function mitte(werte) {
    let s = 0, n = 0
    for (const z in werte) { s += werte[z][1]; n++ }
    return n ? s / n : 0
}

var silben = { de: "aeiouäöü", fa: "" }
function silbe(s, menge, neu) {                         // solange es noch zu wenig echte Wörter gibt
    let w = ""
    const n = 3 + Math.floor(Math.random() * 2)
    for (let i = 0; i < n; i++) w += Math.random() < 0.5 && neu.length ? zufall(neu) : zufall(menge)
    return w
}
var ZIFFERN = /[0-9۰-۹]/
function zahl(menge) {
    const z = Array.from(menge).filter(function(x) { return ZIFFERN.test(x) })
    let w = ""
    for (let i = 0, n = 2 + Math.floor(Math.random() * 3); i < n; i++) w += zufall(z)
    return w
}
// Satzzeichen an echte Wörter setzen
function zeichnen(w, z, s) {
    if (z === "«" || z === "»") return "«" + w + "»"
    if (z === "-") return w + "-"
    return w + z
}

function worte(s, n, werte, lang, zuletzt) {
    const menge = Array.from(bekannt(s, n)), g = gross(s, n), neu = neue(s, n), mittel = mitte(werte)
    let pool = Daten[s].worte.filter(function(w) { return passt(w, menge, g) })
    if (kurs[s][n] === "Aa") pool = pool.filter(function(w) { return w[0] !== w[0].toLowerCase() })
    const buchstaben = menge.filter(function(z) { return /[a-zäöüß\u0621-\u064a\u067e\u0686\u0698\u06a9\u06af\u06cc]/.test(z) })
    const satz = neu.filter(function(z) { return !ZIFFERN.test(z) && z !== HALB && buchstaben.indexOf(z) < 0 })
    const ziffer = neu.some(function(z) { return ZIFFERN.test(z) })
    const mitNeu = neu.length ? pool.filter(function(w) { return neu.some(function(z) { return w.indexOf(z) >= 0 }) }) : pool
    return fuelle(function() {
        if (ziffer && Math.random() < 0.6) return zahl(neu)
        if (neu.length && !satz.length && !ziffer && mitNeu.length < 12 && Math.random() < 0.5) return silbe(s, buchstaben, neu.filter(function(z) { return z !== HALB }))
        const quelle = mitNeu.length && Math.random() < 0.7 ? mitNeu : pool
        if (quelle.length < 4) return silbe(s, buchstaben, neu)
        let best = "", bg = -1
        for (let i = 0; i < 7; i++) {
            const w = zufall(quelle)
            if (zuletzt.indexOf(w) >= 0) continue
            const x = gewicht(w, neu, werte, mittel) + Math.random()
            if (x > bg) { bg = x; best = w }
        }
        if (!best) best = zufall(quelle)
        zuletzt.push(best)
        if (zuletzt.length > 24) zuletzt.shift()
        return satz.length && Math.random() < 0.6 ? zeichnen(best, zufall(satz), s) : best
    }, lang)
}
function saetze(s, n, werte, lang, zuletzt) {
    const menge = Array.from(bekannt(s, n)), g = gross(s, n), mittel = mitte(werte)
    let best = "", bg = -1
    const pool = Daten[s].saetze.filter(function(x) { return (n >= kurs[s].length || passt(x, menge, g)) && zuletzt.indexOf(x) < 0 })
    if (!pool.length) return ""
    for (let i = 0; i < 6; i++) {
        const x = zufall(pool), b = gewicht(x, [], werte, mittel) + Math.random()
        if (b > bg) { bg = b; best = x }
    }
    zuletzt.push(best)
    return best
}
// Zu lange Sätze am Wortende teilen
function teile(t, lang) {
    if (t.length <= lang) return [t]
    const i = t.lastIndexOf(" ", lang)
    return i < 1 ? [t] : [t.substr(0, i)].concat(teile(t.substr(i + 1), lang))
}

// Eine Runde. frisch: die neuen Zeichen erst einzeln und in Paaren
function runde(s, n, werte, frisch, lang) {
    const r = [], zuletzt = [], neu = neue(s, n).filter(function(z) { return z !== HALB })
    if (n >= kurs[s].length) {
        while (r.length < 5) {
            const t = saetze(s, n, werte, lang, zuletzt)
            if (!t) break
            for (const x of teile(t, lang)) r.push(x)
        }
        return r
    }
    if (frisch && neu.length) {
        const kurz = Math.min(lang, 40)
        let folge = []
        r.push(fuelle(function() {
            if (!folge.length) folge = mische(neu)
            const z = folge.pop()
            return z + z + z
        }, kurz))
        const alt = Array.from(n > 0 ? bekannt(s, n - 1) : neu.join("")).filter(function(z) { return z !== HALB && !ZIFFERN.test(z) })
        r.push(fuelle(function() {
            const a = zufall(neu), b = zufall(alt.length && Math.random() < 0.7 ? alt : neu)
            return Math.random() < 0.5 ? a + b + a : b + a + b
        }, kurz))
    }
    for (let i = 0; i < 3; i++) r.push(worte(s, n, werte, lang, zuletzt))
    const schluss = neu.some(function(z) { return ZIFFERN.test(z) }) ? "" : saetze(s, n, werte, lang, zuletzt)
    r.push(schluss && schluss.length <= lang ? schluss : worte(s, n, werte, lang, zuletzt))
    return r
}

// Was eine Taste schreibt: deutsch wie sie ist, persisch nach der Belegung
function zeichen(text, umschalt, s) {
    if (s === "de") return text
    return text === " " && umschalt ? HALB : text === " " ? " " : Belegung.persisch(text, umschalt)
}
