.pragma library
// Deutsche Tasten und die persische Belegung nach ISIRI 9147 ("Persisch Standard"), Reihe für Reihe.
// finger: 0 linker kleiner Finger bis 3 linker Zeigefinger, 4 rechter Zeigefinger bis 7 rechter kleiner Finger

var HALB = "\u200c"                                    // Halbabstand

function reihe(de, deU, fa, faU, finger) {
    return de.map(function(z, i) { return { de: z, deU: deU[i], fa: fa[i], faU: faU[i], finger: finger[i] } })
}
var reihen = [
    reihe(["^", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "ß", "´"],
          ["°", "!", "\"", "§", "$", "%", "&", "/", "(", ")", "=", "?", "`"],
          ["", "۱", "۲", "۳", "۴", "۵", "۶", "۷", "۸", "۹", "۰", "-", "="],
          ["÷", "!", "٬", "٫", "﷼", "٪", "×", "،", "*", ")", "(", "ـ", "+"],
          [0, 0, 1, 2, 3, 3, 4, 4, 5, 6, 7, 7, 7]),
    reihe(["q", "w", "e", "r", "t", "z", "u", "i", "o", "p", "ü", "+"],
          ["Q", "W", "E", "R", "T", "Z", "U", "I", "O", "P", "Ü", "*"],
          ["ض", "ص", "ث", "ق", "ف", "غ", "ع", "ه", "خ", "ح", "ج", "چ"],
          ["\u0652", "\u064c", "\u064d", "\u064b", "\u064f", "\u0650", "\u064e", "\u0651", "]", "[", "}", "{"],
          [0, 1, 2, 3, 3, 4, 4, 5, 6, 7, 7, 7]),
    reihe(["a", "s", "d", "f", "g", "h", "j", "k", "l", "ö", "ä", "#"],
          ["A", "S", "D", "F", "G", "H", "J", "K", "L", "Ö", "Ä", "'"],
          ["ش", "س", "ی", "ب", "ل", "ا", "ت", "ن", "م", "ک", "گ", "\\"],
          ["ؤ", "ئ", "ي", "إ", "أ", "آ", "ة", "»", "«", ":", "؛", "|"],
          [0, 1, 2, 3, 3, 4, 4, 5, 6, 7, 7, 7]),
    reihe(["<", "y", "x", "c", "v", "b", "n", "m", ",", ".", "-"],
          [">", "Y", "X", "C", "V", "B", "N", "M", ";", ":", "_"],
          ["", "ظ", "ط", "ز", "ر", "ذ", "د", "پ", "و", ".", "/"],
          ["", "ك", "\u0653", "ژ", "\u0670", HALB, "\u0654", "ء", ">", "<", "؟"],
          [0, 0, 1, 2, 3, 3, 4, 4, 5, 6, 7])
]
var versatz = [0, 1.5, 1.75, 1.25]                     // wo die erste Taste einer Reihe beginnt, in Tastenbreiten
var breite = 15

var karte = (function() {
    var k = {}
    reihen.forEach(function(r) { r.forEach(function(t) { if (t.fa) k[t.de] = t.fa; if (t.faU) k[t.deU] = t.faU }) })
    return k
})()

// Persisches Zeichen auf der Taste, die deutsch "text" schreibt; "" wenn dort keines liegt
function persisch(text, umschalt) {
    if (text === " " && umschalt) return HALB
    return Object.prototype.hasOwnProperty.call(karte, text) ? karte[text] : ""
}
function wo(zeichen, sprache) {
    if (zeichen === " " || zeichen === HALB) return { reihe: 4, spalte: 0, umschalt: zeichen === HALB }
    for (var r = 0; r < reihen.length; r++)
        for (var s = 0; s < reihen[r].length; s++) {
            var t = reihen[r][s]
            if ((sprache === "fa" ? t.fa : t.de) === zeichen) return { reihe: r, spalte: s, umschalt: false }
            if ((sprache === "fa" ? t.faU : t.deU) === zeichen) return { reihe: r, spalte: s, umschalt: true }
        }
    return null
}
