import QtQuick

// Ein Wort beim Lesen: Bedeutung am unteren Rand (oder oben, wenn das Wort unten steht), auf Wunsch Claude und Anki.
// Steht über Originaldokumenten (folio.qmd) und über den eigenen Seiten (Folio.qml).
Item {
    id: na
    property Stil stil: Stil { persisch: vazir.status === FontLoader.Ready ? vazir.font.family : sans }
    property Netz netz: Netz { aktiv: na.offen }
    // Kennung für den Boten: aus gesperrten Ordnern geht nichts an Claude. Solange der Wirt nichts gesetzt hat, gilt gesperrt;
    // die eigenen Seiten setzen "" (Folio.qml).
    property string dokument: "gesperrt"
    property string werk: ""              // Titel, steht auf der Karte hinter dem Satz
    property bool mitClaude: true         // Mail bleibt ohne Claude
    property bool offen: false
    property real wortOben: 0             // Lage des Worts, damit die Karte es nicht verdeckt
    property real wortUnten: 0
    property rect platz: Qt.rect(0, 0, width, height)

    property string gesucht: ""
    property string umfeld: ""
    property var fund: null
    property var claude: null
    property string lage: ""              // "", "laedt", "netz", "fehler"
    property string satz: ""
    property bool denkt: false
    property string karte: ""             // "", "laeuft", "neu", "da", "fehler"
    property int lauf: 0
    signal geschlossen()

    readonly property var titel: claude ? claude.wort : fund ? fund.wort : gesucht.replace(/\s+/g, " ")
    readonly property alias tafel: tafel

    FontLoader { id: vazir; source: "Vazirmatn-Regular.ttf" }

    function zeige(wort, um, oben, unten) {
        // Den Trennstrich am Zeilenende liefert das Original als Steuerzeichen, ohne Zeilenwechsel
        const strich = /[\u0002\ufffe\ufffd]\s*/g
        wort = wort.replace(strich, "-\n").trim()
        um = um.replace(strich, "-\n")
        wortOben = oben
        wortUnten = unten
        offen = true
        if (wort === gesucht && um === umfeld && fund) return
        gesucht = wort
        umfeld = um
        fund = null
        claude = null
        denkt = false
        karte = ""
        satz = ""
        lage = "laedt"
        blatt.seite = 0
        const l = ++lauf
        netz.sende("/z/wort", { wort: wort, umfeld: um }, function(s, o) {
            if (l !== na.lauf) return
            if (s === 200 && o) { na.fund = o; na.lage = ""; return }
            na.lage = s === 0 || s >= 502 ? "netz" : "fehler"
            na.satz = o && o.fehler ? o.fehler : ""
        }, 20000)
    }
    function zu() {
        if (!offen) return
        lauf++
        offen = false
        gesucht = ""
        fund = null
        claude = null
        denkt = false
        geschlossen()
    }
    function frage() {
        if (denkt || claude) return
        denkt = true
        satz = ""
        const l = lauf
        netz.sende("/wort/claude", { wort: gesucht, umfeld: umfeld, dokument: dokument }, function(s, o) {
            if (l !== na.lauf) return
            na.denkt = false
            if (s === 200 && o) { na.claude = o; na.karte = ""; blatt.seite = 0 }
            else na.satz = o && o.fehler ? o.fehler : "Claude ist gerade nicht erreichbar."
        }, 60000)
    }
    function merke() {
        const bedeutung = claude ? claude.karte : fund ? fund.zeilen.slice(0, fund.sprache === "de" ? 1 : 3).map(function(z) { return z.text }).join("; ") : ""
        if (!bedeutung || karte === "laeuft" || karte === "neu" || karte === "da") return
        karte = "laeuft"
        satz = ""
        const l = lauf
        netz.sende("/z/wort/karte", { wort: titel, bedeutung: bedeutung, satz: (claude || fund).satz || "", werk: werk }, function(s, o) {
            if (l !== na.lauf) return
            if (s === 200 || s === 202) na.karte = o && o.neu === false ? "da" : "neu"
            else { na.karte = "fehler"; na.satz = o && o.fehler ? o.fehler : "Die Karte ist nicht angekommen." }
        })
    }

    Rectangle {
        id: tafel
        readonly property int grenze: Math.round(na.platz.height * 0.42)
        readonly property bool oben: na.wortUnten > na.platz.y + na.platz.height - height - 48
        visible: na.offen
        width: Math.min(1240, na.platz.width - 2 * 24)
        height: Math.min(grenze, kopf.height + messer.parent.height + fuss.height + 8)
        x: Math.round(na.platz.x + (na.platz.width - width) / 2)
        y: Math.round(oben ? na.platz.y + 24 : na.platz.y + na.platz.height - height - 24)
        color: "white"
        border.color: "black"
        border.width: 2
        MouseArea { anchors.fill: parent }        // nichts fällt auf die Seite darunter

        Item {
            id: kopf
            anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: 32; rightMargin: 12 }
            height: 104
            Text {
                id: wort
                anchors { left: parent.left; verticalCenter: parent.verticalCenter }
                width: Math.min(implicitWidth, knoepfe.x - 24)
                text: na.titel
                textFormat: Text.PlainText
                elide: Text.ElideRight
                font.family: na.stil.schrift(text, na.stil.serif)
                font.pixelSize: 42
            }
            Text {
                anchors { left: wort.right; leftMargin: 24; right: knoepfe.left; rightMargin: 24; baseline: wort.baseline }
                visible: width > 80
                text: na.fund && !na.claude ? na.fund.zusatz : ""
                textFormat: Text.PlainText
                elide: Text.ElideRight
                horizontalAlignment: Text.AlignLeft
                color: na.stil.grau
                font.family: na.stil.sans
                font.pixelSize: na.stil.klein
            }
            Row {
                id: knoepfe
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                Item {
                    objectName: "wort-claude"
                    visible: na.mitClaude && !na.claude && (na.lage === "netz" || na.fund !== null && na.fund.claude === true)
                    width: 88; height: 88
                    opacity: na.denkt ? 0.35 : 1
                    Image { anchors.centerIn: parent; source: "claude.svg"; sourceSize.width: 48; sourceSize.height: 48 }
                    MouseArea { anchors.fill: parent; onClicked: na.frage() }
                }
                Knopf {
                    objectName: "wort-karte"
                    visible: na.claude !== null || na.fund !== null && na.fund.zeilen.length > 0
                    symbol: na.karte === "neu" || na.karte === "da" ? "checkmark" : "cards_three_image"
                    opacity: na.karte === "laeuft" ? 0.35 : 1
                    onGetippt: na.merke()
                }
                Knopf { objectName: "wort-zu"; symbol: "x"; onGetippt: na.zu() }
            }
        }

        Blatt {
            id: blatt
            anchors { left: parent.left; right: parent.right; top: kopf.bottom; bottom: fuss.top; leftMargin: 32; rightMargin: 32 }
            abstand: 6
            Item { id: messer }                   // sein Elternteil ist die Spalte im Blatt, die kennt die volle Höhe
            readonly property var zeilen: {
                const a = []
                if (na.claude) for (const z of na.claude.zeilen) a.push(z)
                if (na.fund) for (const z of na.fund.zeilen) a.push(na.claude ? { text: z.text, rtl: z.rtl, neben: true } : z)
                if (a.length === 0 && na.lage === "" && na.fund) a.push({ text: "Kein Eintrag", rtl: false, neben: true })
                if (a.length === 0 && na.lage !== "") a.push({ text: na.lage === "laedt" ? " " : na.lage === "netz" ? "Gerade nicht erreichbar" : na.satz, rtl: false, neben: true })
                return a
            }
            Repeater {
                model: blatt.zeilen
                Text {
                    required property var modelData
                    readonly property int zh: 46
                    width: blatt.width
                    text: na.stil.gerichtet(modelData.text, modelData.rtl)
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    horizontalAlignment: modelData.rtl ? Text.AlignRight : Text.AlignLeft
                    color: modelData.neben ? na.stil.grau : "black"
                    font.family: modelData.rtl ? na.stil.persisch : na.stil.lese
                    font.pixelSize: 34
                    lineHeight: zh; lineHeightMode: Text.FixedHeight
                }
            }
        }
        MouseArea {
            anchors.fill: blatt
            enabled: blatt.seiten > 1
            onClicked: function(m) { if (m.x < width / 3) blatt.zurueck(); else blatt.vor() }
        }

        Item {
            id: fuss
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: 32; rightMargin: 32 }
            height: 56
            Text {
                anchors { left: parent.left; right: zahl.left; rightMargin: 24; verticalCenter: parent.verticalCenter }
                text: na.lage === "" && na.satz !== "" ? na.satz : na.karte === "da" ? "Schon in Anki" : na.claude ? na.claude.quelle : na.fund ? na.fund.quelle : ""
                textFormat: Text.PlainText
                elide: Text.ElideRight
                color: na.stil.grau
                font.family: na.stil.sans
                font.pixelSize: 24
            }
            Text {
                id: zahl
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                text: blatt.seiten > 1 ? (blatt.seite + 1) + " / " + blatt.seiten : ""
                color: na.stil.grau
                font.family: na.stil.sans
                font.pixelSize: 24
            }
        }
    }
}
