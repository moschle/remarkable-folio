import QtQuick

// Umschrift wandeln und persische Tastatur, für den Finger
Row {
    id: pk
    required property Persisch persisch
    required property Item feld
    Knopf {
        symbol: pk.persisch.laeuft ? "clock" : "language"
        onGetippt: { pk.feld.forceActiveFocus(); pk.persisch.wandle(pk.feld) }
    }
    Knopf {
        symbol: "keyboard"
        zusatz: "فا"
        gewaehlt: pk.persisch.an
        onGetippt: { pk.feld.forceActiveFocus(); pk.persisch.schalte() }
    }
}
