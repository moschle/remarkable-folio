import QtQuick

// Wurzel der Bereiche. Die Seiten entstehen beim ersten Aufruf und bleiben danach im Speicher.
FocusScope {
    id: folio
    property string seite: ""             // "kalender" | "post" | "claude" | "anki" | "fachtexte" | "lexikon" | "nachrichten" | "tippen" | "wlan"
    property bool aktiv: false
    property alias bote: dasNetz.bote
    property alias importeur: dasNetz.importeur
    // Ohne Type Folio liegt die Bildschirmtastatur über dem unteren Teil: so weit rücken die Seiten hoch
    property real tastatur: Qt.inputMethod.visible ? Qt.inputMethod.keyboardRectangle.height : 0
    // Steckt das Type Folio? Den Typ gibt es nur am Gerät, daher erst zur Laufzeit
    property QtObject stecker: null
    property bool typeFolio: stecker ? stecker.da : true
    signal schliessen()
    signal gehe(string ziel)              // der Wirt wechselt den Bereich

    property bool hatKalender: false
    property bool hatPost: false
    property bool hatClaude: false
    property bool hatAnki: false
    property bool hatFachtexte: false
    property bool hatLexikon: false
    property bool hatNachrichten: false
    property bool hatTippen: false
    property bool hatWlan: false
    property bool hatPdf: false
    function merke() {
        if (seite === "kalender") hatKalender = true
        else if (seite === "post") hatPost = true
        else if (seite === "claude") hatClaude = true
        else if (seite === "anki") hatAnki = true
        else if (seite === "fachtexte") hatFachtexte = true
        else if (seite === "lexikon") hatLexikon = true
        else if (seite === "nachrichten") hatNachrichten = true
        else if (seite === "tippen") hatTippen = true
        else if (seite === "wlan") hatWlan = true
        else if (seite === "pdf") hatPdf = true
    }
    function frageClaude(dokument) {
        hatClaude = true
        claudeLader.item.lege(dokument, seite)
        gehe("claude")
    }
    onSeiteChanged: {
        nachschlag.zu()
        merke()
        if (seite !== "claude" && claudeLader.item) claudeLader.item.herkunft = ""
    }
    Component.onCompleted: {
        merke()
        try { stecker = Qt.createQmlObject("import QtQuick; import com.remarkable; QtObject { readonly property bool da: KeyboardInfo.keyboardConnected }", folio) } catch (e) {}
    }

    Rectangle { anchors.fill: parent; color: "white" }
    FontLoader { id: vazir; source: "Vazirmatn-Regular.ttf" }
    Stil {
        id: derStil
        objectName: "stil"
        persisch: vazir.status === FontLoader.Ready ? vazir.font.family : sans
        finger: !folio.typeFolio
        offen: folio.tastatur > 0
        onBlende: function(auf) {
            if (!auf) return Qt.inputMethod.hide()
            dasPersisch.spicker = false
            Qt.inputMethod.show()
        }
    }
    // Der Spicker ist ohne Type Folio selbst die Tastatur und setzt bei jedem Tipp den Fokus ins Feld: solange er offen
    // ist, bleibt die Bildschirmtastatur unten. Ihr Knopf in der Titelzeile schließt den Spicker und holt sie.
    Timer { running: folio.tastatur > 0 && dasPersisch.spicker; interval: 150; onTriggered: Qt.inputMethod.hide() }
    Netz { id: dasNetz; objectName: "netz"; aktiv: folio.aktiv }
    // Wer lange an einer Mail oder Frage tippt, fragt den Boten nicht: ohne dieses Lebenszeichen hielte der Abgleich
    // am Mac das Gerät für unbenutzt, startete xochitl neu und der Entwurf wäre weg.
    Timer { running: folio.aktiv; repeat: true; interval: 120000; onTriggered: dasNetz.hole("/stand", function() {}, 3000) }
    Persisch { id: dasPersisch; objectName: "persisch"; stil: derStil; netz: dasNetz }

    FocusScope {
        id: seiten
        anchors.fill: parent
        anchors.bottomMargin: folio.tastatur
        focus: true

        Loader {
            anchors.fill: parent
            active: folio.hatKalender
            visible: folio.seite === "kalender"
            enabled: !folio.sperre
            focus: visible
            sourceComponent: Kalender { objectName: "kalender"; stil: derStil; netz: dasNetz; aktiv: folio.aktiv && folio.seite === "kalender"; focus: true; onSchliessen: folio.schliessen() }
        }
        Loader {
            anchors.fill: parent
            active: folio.hatPost
            visible: folio.seite === "post"
            enabled: !folio.sperre
            focus: visible
            sourceComponent: Post { objectName: "post"; stil: derStil; netz: dasNetz; persisch: dasPersisch; aktiv: folio.aktiv && folio.seite === "post"; focus: true; onSchliessen: folio.schliessen() }
        }
        Loader {
            id: claudeLader
            anchors.fill: parent
            active: folio.hatClaude
            visible: folio.seite === "claude"
            enabled: !folio.sperre
            focus: visible
            sourceComponent: Claude { objectName: "claude"; stil: derStil; netz: dasNetz; persisch: dasPersisch; aktiv: folio.aktiv && folio.seite === "claude"; focus: true; onSchliessen: folio.schliessen(); onZurueck: function(ziel) { folio.gehe(ziel) } }
        }
        Loader {
            anchors.fill: parent
            active: folio.hatAnki
            visible: folio.seite === "anki"
            enabled: !folio.sperre
            focus: visible
            sourceComponent: Anki { objectName: "anki"; stil: derStil; netz: dasNetz; aktiv: folio.aktiv && folio.seite === "anki"; focus: true; onSchliessen: folio.schliessen() }
        }
        Loader {
            anchors.fill: parent
            active: folio.hatFachtexte
            visible: folio.seite === "fachtexte"
            enabled: !folio.sperre
            focus: visible
            sourceComponent: Fachtexte { objectName: "fachtexte"; stil: derStil; netz: dasNetz; aktiv: folio.aktiv && folio.seite === "fachtexte"; focus: true; onSchliessen: folio.schliessen() }
        }
        Loader {
            anchors.fill: parent
            active: folio.hatLexikon
            visible: folio.seite === "lexikon"
            enabled: !folio.sperre
            focus: visible
            sourceComponent: Lexikon { objectName: "lexikon"; stil: derStil; netz: dasNetz; persisch: dasPersisch; aktiv: folio.aktiv && folio.seite === "lexikon"; focus: true; onSchliessen: folio.schliessen(); onFrage: function(d) { folio.frageClaude(d) } }
        }
        Loader {
            anchors.fill: parent
            active: folio.hatNachrichten
            visible: folio.seite === "nachrichten"
            enabled: !folio.sperre
            focus: visible
            sourceComponent: Nachrichten { objectName: "nachrichten"; stil: derStil; netz: dasNetz; persisch: dasPersisch; aktiv: folio.aktiv && folio.seite === "nachrichten"; focus: true; onSchliessen: folio.schliessen() }
        }
        Loader {
            anchors.fill: parent
            active: folio.hatTippen
            visible: folio.seite === "tippen"
            enabled: !folio.sperre
            focus: visible
            sourceComponent: Tippen { objectName: "tippen"; stil: derStil; netz: dasNetz; aktiv: folio.aktiv && folio.seite === "tippen"; focus: true; onSchliessen: folio.schliessen() }
        }
        Loader {
            anchors.fill: parent
            active: folio.hatPdf
            visible: folio.seite === "pdf"
            enabled: !folio.sperre
            focus: visible
            sourceComponent: Pdf { objectName: "pdf"; stil: derStil; netz: dasNetz; aktiv: folio.aktiv && folio.seite === "pdf"; focus: true; onSchliessen: folio.schliessen() }
        }
        Loader {
            anchors.fill: parent
            active: folio.hatWlan
            visible: folio.seite === "wlan"
            enabled: !folio.sperre
            focus: visible
            sourceComponent: Wlan { objectName: "wlan"; stil: derStil; netz: dasNetz; aktiv: folio.aktiv && folio.seite === "wlan"; focus: true; onSchliessen: folio.schliessen() }
        }
    }

    // ---------------------------------------------------------------- Nachschlagen: langer Druck auf ein Wort
    function textBei(e, x, y) {
        const k = e.children
        for (let i = k.length - 1; i >= 0; i--) {
            const c = k[i]
            if (!c.visible || c.opacity === 0) continue
            const p = c.mapFromItem(e, x, y), drin = c.contains(p)
            if (c.clip && !drin) continue
            const t = textBei(c, p.x, p.y)
            if (t) return t
            if (drin && c.lineCount !== undefined && c.lineHeightMode !== undefined && c.text) return { text: c, x: p.x, y: p.y }
        }
        return null
    }
    property bool sperre: false           // nimmt der Seite den laufenden Druck ab, sonst blätterte sie beim Loslassen
    function schlageNach(x, y) {
        // In Listen wählt der lange Druck aus oder öffnet, nachgeschlagen wird im Gelesenen
        for (const l of seiten.children) if (l.visible && l.item && ["liste", "archiv", "dokumente", "suche", "inhalt"].indexOf(l.item.ansicht) >= 0) return
        const f = textBei(seiten, x, y)
        if (!f) return
        const t = f.text
        for (const e of ["font", "wrapMode", "leftPadding", "rightPadding", "horizontalAlignment"]) messer[e] = t[e]
        messer.width = t.width
        messer.text = t.text
        const zeilen = Math.max(1, messer.lineCount), hoch = t.contentHeight / Math.max(1, t.lineCount), eigen = messer.contentHeight / zeilen
        const zeile = Math.max(0, Math.min(zeilen - 1, Math.floor((f.y - t.topPadding) / hoch)))
        const y0 = (zeile + 0.5) * eigen
        let n = messer.positionAt(f.x, y0)
        const buch = /[A-Za-z0-9\u00C0-\u024F\u0370-\u052F\u0600-\u06FF\u0750-\u077F\u1E00-\u1EFF\u200C'’-]/, s = t.text
        if (!buch.test(s[n] || "") && n > 0) n--
        if (!buch.test(s[n] || "")) return
        let a = n, b = n + 1
        while (a > 0 && buch.test(s[a - 1])) a--
        while (b < s.length && buch.test(s[b])) b++
        const r = messer.positionToRectangle(a), q = messer.positionToRectangle(b)
        const links = Math.min(r.x, q.x), rechts = Math.max(r.x, q.x)
        if (r.y === q.y && (f.x < links - 24 || f.x > rechts + 24)) return       // neben dem Text
        sperre = true
        Qt.callLater(function() { folio.sperre = false })
        const o = folio.mapFromItem(t, r.y === q.y ? links : f.x - 40, t.topPadding + zeile * hoch)
        marke.x = o.x
        marke.y = o.y + hoch - 4
        marke.width = r.y === q.y ? rechts - links : 80
        nachschlag.zeige(s.substring(a, b), s.substring(Math.max(0, a - 700), b + 700), o.y, o.y + hoch)
    }
    TextEdit { id: messer; visible: false; readOnly: true; textFormat: TextEdit.PlainText }
    Rectangle { id: marke; visible: nachschlag.offen; height: 4; color: "black" }
    Item {
        anchors.fill: parent
        // Kein TapHandler: der nähme den Seiten darunter jeden Tipp weg, der PointHandler sieht nur zu
        PointHandler {
            id: finger
            property point start
            enabled: !nachschlag.offen && ["post", "nachrichten", "claude", "lexikon"].indexOf(folio.seite) >= 0
            onActiveChanged: if (active) { start = point.position; halten.restart() } else halten.stop()
            onPointChanged: if (halten.running && Math.abs(point.position.x - start.x) + Math.abs(point.position.y - start.y) > 24) halten.stop()
        }
        Timer { id: halten; interval: 500; onTriggered: folio.schlageNach(finger.start.x, finger.start.y) }
    }
    MouseArea { anchors.fill: parent; enabled: nachschlag.offen; onClicked: nachschlag.zu() }
    Nachschlag {
        id: nachschlag
        objectName: "nachschlag"
        dokument: ""
        anchors.fill: parent
        stil: derStil
        netz: dasNetz
        mitClaude: folio.seite !== "post"
        // Solange die Karte offen ist, gehören ihr die Tasten; danach wieder der Seite
        onOffenChanged: {
            if (offen) { forceActiveFocus(); return }
            for (const s of seiten.children) if (s.visible) s.forceActiveFocus()
        }
        Keys.onPressed: function(ev) {
            if ([Qt.Key_Control, Qt.Key_Meta, Qt.Key_Shift, Qt.Key_Alt, Qt.Key_AltGr].indexOf(ev.key) < 0) nachschlag.zu()
            ev.accepted = true
        }
    }
}
