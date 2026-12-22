import QtQuick

FocusScope {
    id: post
    required property Stil stil
    required property Netz netz
    property bool aktiv: false
    signal schliessen()

    readonly property bool quer: width > height
    property string ansicht: "liste"      // "liste" | "mail" | "ablegen" | "antwort"

    // Liste
    property string ordner: "eingang"     // "eingang" | "gesendet" | "papierkorb"
    property var weg: ({})                // id -> true: verschoben, bis der Server es bestätigt
    property int seite: 1
    property int seiten: 1
    property var blaetter: ({})           // Seite -> { o, bild }
    property var mails: []
    property var gestoert: []
    property int sel: 0
    property string lage: ""
    property string satz: ""
    property bool hat: false

    // Mail
    property var briefe: ({})             // id -> { o, bild }
    property string offen: ""
    property var mail: null
    property string mailLage: ""
    property string mailSatz: ""
    property var gelesen: ({})
    property var beantwortet: ({})        // id -> "ok" | "wartet"
    property var entwuerfe: ({})          // id -> Text
    property var abgelegt: ({})           // id/nr -> true
    property int ablage: 0                // Zähler, damit Bindungen auf abgelegt neu rechnen
    property int anhang: 0

    onAktivChanged: if (aktiv) zeige()
    Component.onCompleted: if (aktiv) zeige()

    function zeige() {
        const s = seite, ord = ordner
        const b = blaetter[ord + s]
        if (b) setze(b.o)
        else { mails = []; hat = false }
        if (!aktiv) return
        if (!b) lage = "laden"
        netz.lade("post?seite=" + s + (ord === "eingang" ? "" : "&ordner=" + ord), b ? b.bild : "", function(o, bild) {
            blaetter[ord + s] = { o: o, bild: bild }
            if (s === seite && ord === ordner) setze(o)
        }, function(l, t) {
            if (s !== seite || ord !== ordner) return
            lage = l === "" && mails.length === 0 ? "leer" : l
            satz = t
        })
    }
    function setze(o) {
        mails = (o.mails || []).filter(function(m) { return !weg[m.id] })
        seiten = Math.max(1, o.seiten || 1)
        gestoert = o.fehler || []
        hat = true
        if (sel >= mails.length) sel = Math.max(0, mails.length - 1)
    }
    function blaettere(n) {
        const s = seite + n
        if (s < 1 || s > seiten) return false
        seite = s
        sel = 0
        zeige()
        return true
    }
    function waehle(n) {
        const i = sel + n
        if (i < 0) { if (blaettere(-1)) sel = 8 }
        else if (i >= mails.length) { if (blaettere(1)) sel = 0 }
        else sel = i
    }
    function oeffne(i) {
        const m = mails[i]
        if (!m) return
        sel = i
        offen = m.id
        mail = briefe[m.id] ? briefe[m.id].o : null
        mailLage = mail ? "" : "laden"
        ansicht = "mail"
        const id = m.id
        netz.lade("post/mail?id=" + encodeURIComponent(id), briefe[id] ? briefe[id].bild : "", function(o, bild) {
            briefe[id] = { o: o, bild: bild }
            if (id === offen) mail = o
        }, function(l, t) {
            if (id !== offen) return
            mailLage = l
            mailSatz = t
        })
        if (m.neu && !gelesen[id]) {
            gelesen[id] = true
            netz.sende("/z/post/gelesen", { id: id })
            m.neu = false
            mails = mails.slice()
        }
    }
    function zeigeOrdner(o) {
        ordner = ordner === o ? "eingang" : o
        seite = 1
        sel = 0
        zeige()
    }
    // Löschen heißt: in den Papierkorb des Kontos. Im Papierkorb holt dieselbe Taste die Mail zurück.
    function verschiebe(id) {
        if (!id || weg[id]) return
        weg[id] = true
        netz.sende("/z/post/verschieben", { id: id, ziel: ordner === "papierkorb" ? "zurueck" : "papierkorb" }, function(s, o) {
            if (s === 200 || s === 202) {
                if (s === 200) { blaetter = ({}); zeige() }
                return
            }
            delete weg[id]
            zeige()
            lage = s === 0 || s === 503 ? "netz" : "fehler"
            satz = o && o.fehler ? o.fehler : ""
        })
        mails = mails.filter(function(m) { return m.id !== id })
        if (sel >= mails.length) sel = Math.max(0, mails.length - 1)
        if (ansicht === "mail") ansicht = "liste"
    }
    function anhangText(a) {
        let t = a.art || ""
        if (a.seiten) t += (t ? " · " : "") + a.seiten + " S."
        else if (a.groesse > 0) t += (t ? " · " : "") + (a.groesse >= 1048576 ? (a.groesse / 1048576).toFixed(1).replace(".", ",") + " MB" : Math.max(1, Math.round(a.groesse / 1024)) + " kB")
        return t
    }
    function lege(i) {
        if (!mail || !mail.anhaenge || !mail.anhaenge[i]) return
        anhang = i
        ansicht = "ablegen"
    }

    Keys.onPressed: function(ev) {
        if (ansicht !== "liste") return
        ev.accepted = true
        switch (stil.taste(ev)) {
        case Qt.Key_Down: case Qt.Key_Tab: waehle(1); break
        case Qt.Key_Up: case Qt.Key_Backtab: waehle(-1); break
        case Qt.Key_Left: case Qt.Key_PageUp: blaettere(-1); break
        case Qt.Key_Right: case Qt.Key_PageDown: blaettere(1); break
        case Qt.Key_Return: case Qt.Key_Enter: case Qt.Key_Space: oeffne(sel); break
        case Qt.Key_R: zeige(); break
        case Qt.Key_G: zeigeOrdner("gesendet"); break
        case Qt.Key_P: zeigeOrdner("papierkorb"); break
        case Qt.Key_Backspace: case Qt.Key_Delete: if (mails[sel]) verschiebe(mails[sel].id); break
        case Qt.Key_Escape: schliessen(); break
        default: ev.accepted = false
        }
    }

    // ---------------------------------------------------------------- Liste
    Item {
        anchors.fill: parent
        visible: post.ansicht === "liste"

        Kopf {
            stil: post.stil
            titel: post.ordner === "gesendet" ? "Gesendet" : post.ordner === "papierkorb" ? "Papierkorb" : "Mail"
            gewaehlt: post.ordner
            lage: post.lage === "laden" ? (post.hat ? "" : "wartet") : post.lage === "netz" ? "netz" : post.lage === "fehler" && post.hat ? "fehler" : ""
            taten: [{ s: "send", n: "gesendet" }, { s: "trashcan", n: "papierkorb" }, { s: "chevron_left", n: "vor", aus: post.seite <= 1 }, { s: "chevron_right", n: "nach", aus: post.seite >= post.seiten }, { s: "rotate", n: "frisch" }]
            onTat: function(n) {
                if (n === "vor") post.blaettere(-1)
                else if (n === "nach") post.blaettere(1)
                else if (n === "gesendet" || n === "papierkorb") post.zeigeOrdner(n)
                else post.zeige()
            }
        }
        Item {
            id: liste
            y: stil.kopf
            width: parent.width
            height: parent.height - stil.kopf - stil.fuss
            readonly property int reihe: Math.min(140, Math.floor(height / 9))
            Repeater {
                model: post.mails
                Item {
                    id: zeile
                    required property var modelData
                    required property int index
                    y: index * liste.reihe
                    width: liste.width
                    height: liste.reihe
                    Rectangle { visible: post.sel === zeile.index; x: stil.rand - 28; y: 22; width: 6; height: parent.height - 44; color: "black" }
                    Rectangle { visible: !!zeile.modelData.neu; x: stil.rand; y: parent.height / 2 - 33; width: 14; height: 14; radius: 7; color: "black" }
                    Text {
                        x: stil.rand + 36
                        y: parent.height / 2 - 46
                        width: parent.width - 2 * stil.rand - 36 - 220
                        text: zeile.modelData.von || zeile.modelData.adresse || ""
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        maximumLineCount: 1
                        horizontalAlignment: Text.AlignLeft
                        font.family: stil.schrift(text, stil.sans)
                        font.pixelSize: 32
                        font.weight: zeile.modelData.neu ? Font.Bold : Font.Normal
                    }
                    Image {
                        visible: !!zeile.modelData.anhang
                        x: parent.width - stil.rand - 170
                        y: parent.height / 2 - 40
                        source: "qrc:/ark/icons/document"
                        sourceSize.width: 32; sourceSize.height: 32
                    }
                    Text {
                        x: parent.width - stil.rand - 130
                        y: parent.height / 2 - 40
                        width: 130
                        horizontalAlignment: Text.AlignRight
                        text: stil.wann(zeile.modelData.zeit)
                        color: stil.grau
                        font.family: stil.sans
                        font.pixelSize: stil.klein
                    }
                    Text {
                        x: stil.rand + 36
                        y: parent.height / 2 + 2
                        width: parent.width - 2 * stil.rand - 36 - 260
                        text: zeile.modelData.betreff || ""
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        maximumLineCount: 1
                        horizontalAlignment: Text.AlignLeft
                        font.family: stil.schrift(text, stil.sans)
                        font.pixelSize: stil.text
                    }
                    Text {
                        x: parent.width - stil.rand - 240
                        y: parent.height / 2 + 6
                        width: 240
                        horizontalAlignment: Text.AlignRight
                        elide: Text.ElideLeft
                        text: zeile.modelData.konto || ""
                        textFormat: Text.PlainText
                        color: stil.grau
                        font.family: stil.sans
                        font.pixelSize: stil.klein
                    }
                    Rectangle { x: stil.rand; y: parent.height - 2; width: parent.width - 2 * stil.rand; height: stil.linie; color: stil.grau }
                    MouseArea { anchors.fill: parent; onClicked: post.oeffne(zeile.index) }
                }
            }
            Zustand {
                stil: post.stil
                anchors.fill: parent
                lage: post.mails.length > 0 ? "" : post.lage === "laden" ? "" : post.lage
                satz: post.lage === "leer" ? "" : post.satz
            }
        }
        Row {
            x: stil.rand
            y: parent.height - stil.fuss
            height: stil.fuss
            spacing: 12
            visible: post.gestoert.length > 0
            Image { anchors.verticalCenter: parent.verticalCenter; source: "qrc:/ark/icons/warning_circle"; sourceSize.width: 32; sourceSize.height: 32 }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: post.gestoert.join(", ")
                textFormat: Text.PlainText
                color: stil.grau
                font.family: stil.sans; font.pixelSize: stil.klein
            }
        }
        Text {
            anchors.right: parent.right
            anchors.rightMargin: stil.rand
            y: parent.height - stil.fuss
            height: stil.fuss
            verticalAlignment: Text.AlignVCenter
            visible: post.seiten > 1
            text: post.seite + " / " + post.seiten
            color: stil.grau
            font.family: stil.sans; font.pixelSize: stil.klein
        }
    }

    // ---------------------------------------------------------------- Mail
    Loader {
        anchors.fill: parent
        active: post.ansicht === "mail"
        focus: active
        sourceComponent: FocusScope {
            id: mv
            focus: true
            readonly property var m: post.mail || ({})
            readonly property var anh: m.anhaenge || []
            readonly property var kurz: post.mails[post.sel] || ({})
            Keys.onPressed: function(ev) {
                ev.accepted = true
                const k = stil.taste(ev)
                if (k === Qt.Key_Escape) post.ansicht = "liste"
                else if (k === Qt.Key_Backspace || k === Qt.Key_Delete) post.verschiebe(post.offen)
                else if (k === Qt.Key_Right || k === Qt.Key_Down || k === Qt.Key_Space || k === Qt.Key_PageDown) blatt.vor()
                else if (k === Qt.Key_Left || k === Qt.Key_Up || k === Qt.Key_PageUp) blatt.zurueck()
                else if (k === Qt.Key_A) { if (post.mail) post.ansicht = "antwort" }
                else if (k === Qt.Key_L) post.lege(0)
                else if (k >= Qt.Key_1 && k <= Qt.Key_9) post.lege(k - Qt.Key_1)
                else ev.accepted = false
            }
            Kopf {
                stil: post.stil
                titel: mv.m.von || mv.kurz.von || mv.kurz.adresse || ""
                neben: (mv.m.konto || mv.kurz.konto || "") + "  ·  " + stil.wann(mv.m.zeit || mv.kurz.zeit)
                lage: post.beantwortet[post.offen] || (post.mailLage === "netz" ? "netz" : "")
                taten: [{ s: "arrow_left", n: "zu" }, { s: "arrow_bend_up_left", n: "antwort", aus: !post.mail }]
                       .concat(mv.anh.length ? [{ s: "import", n: "ablegen" }] : [])
                       .concat([{ s: post.ordner === "papierkorb" ? "restore" : "trashcan", n: "weg" }])
                onTat: function(n) {
                    if (n === "zu") post.ansicht = "liste"
                    else if (n === "antwort") post.ansicht = "antwort"
                    else if (n === "weg") post.verschiebe(post.offen)
                    else post.lege(0)
                }
            }
            Blatt {
                id: blatt
                x: stil.rand
                y: stil.kopf + 44
                width: post.quer ? Math.min(1120, parent.width - 2 * stil.rand - (mv.anh.length ? 440 : 0)) : parent.width - 2 * stil.rand
                height: parent.height - y - stil.fuss - (!post.quer && mv.anh.length ? 120 : 0)
                abstand: 24
                Text {
                    width: blatt.width
                    bottomPadding: 12
                    text: mv.m.betreff || mv.kurz.betreff || ""
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    maximumLineCount: 4
                    elide: Text.ElideRight
                    horizontalAlignment: stil.rtl(text) ? Text.AlignRight : Text.AlignLeft
                    font.family: stil.schrift(text, stil.lese)
                    font.pixelSize: 48
                }
                Repeater {
                    model: mv.m.absaetze || []
                    Text {
                        required property var modelData
                        readonly property int zh: 48
                        width: blatt.width
                        text: stil.gerichtet(modelData.text, modelData.rtl)
                        textFormat: Text.PlainText
                        wrapMode: Text.Wrap
                        horizontalAlignment: modelData.rtl ? Text.AlignRight : Text.AlignLeft
                        font.family: modelData.rtl ? stil.persisch : stil.schrift(text, stil.lese)
                        font.pixelSize: modelData.rtl ? 32 : 36
                        lineHeight: zh; lineHeightMode: Text.FixedHeight
                    }
                }
                Item {
                    visible: !!mv.m.frueher && mv.m.frueher.length > 0
                    width: blatt.width
                    height: 48
                    Image { y: 8; source: "qrc:/ark/icons/chevron_small_down"; sourceSize.width: 32; sourceSize.height: 32 }
                    Rectangle { x: 44; y: 23; width: parent.width - 44; height: stil.linie; color: stil.grau }
                }
                Repeater {
                    model: mv.m.frueher || []
                    Text {
                        required property var modelData
                        readonly property int zh: 44
                        width: blatt.width
                        text: stil.gerichtet(modelData.text, modelData.rtl)
                        textFormat: Text.PlainText
                        wrapMode: Text.Wrap
                        color: stil.grau
                        horizontalAlignment: modelData.rtl ? Text.AlignRight : Text.AlignLeft
                        font.family: modelData.rtl ? stil.persisch : stil.schrift(text, stil.lese)
                        font.pixelSize: modelData.rtl ? 28 : 32
                        lineHeight: zh; lineHeightMode: Text.FixedHeight
                    }
                }
            }
            Zustand {
                stil: post.stil
                anchors.fill: blatt
                lage: post.mail ? "" : post.mailLage
                satz: post.mailSatz
            }
            // Anhänge: quer rechts untereinander, hochkant unten nebeneinander
            Item {
                id: anlagen
                readonly property int breit: post.quer ? 380 : Math.floor((parent.width - 2 * stil.rand) / 3)
                x: post.quer ? parent.width - stil.rand - 380 : stil.rand
                y: post.quer ? stil.kopf + 28 : parent.height - stil.fuss - 108
                Repeater {
                    model: mv.anh
                    Item {
                        id: anl
                        required property var modelData
                        required property int index
                        visible: post.quer ? index < 9 : index < 3
                        x: post.quer ? 0 : index * anlagen.breit
                        y: post.quer ? index * 104 : 0
                        width: anlagen.breit - (post.quer ? 0 : 24)
                        height: 104
                        Image {
                            y: 20
                            source: "qrc:/ark/icons/" + (/pdf/i.test(anl.modelData.art || "") ? "file_pdf" : "document")
                            sourceSize.width: 40; sourceSize.height: 40
                        }
                        Text {
                            x: 56; y: 14
                            width: parent.width - 56 - 44
                            text: anl.modelData.name || ""
                            textFormat: Text.PlainText
                            elide: Text.ElideMiddle
                            maximumLineCount: 1
                            font.family: stil.schrift(text, stil.sans)
                            font.pixelSize: stil.text
                        }
                        Text {
                            x: 56; y: 54
                            text: post.anhangText(anl.modelData)
                            color: stil.grau
                            font.family: stil.sans
                            font.pixelSize: stil.klein
                        }
                        Text {
                            visible: !post.abgelegt[post.offen + "/" + anl.modelData.nr] || post.ablage < 0
                            anchors.right: parent.right
                            y: 16
                            text: anl.index + 1
                            color: stil.grau
                            font.family: stil.sans
                            font.pixelSize: stil.klein
                        }
                        Image {
                            visible: post.ablage >= 0 && !!post.abgelegt[post.offen + "/" + anl.modelData.nr]
                            anchors.right: parent.right
                            y: 16
                            source: "qrc:/ark/icons/checkmark"
                            sourceSize.width: 32; sourceSize.height: 32
                        }
                        Rectangle { y: parent.height - 2; width: parent.width; height: stil.linie; color: stil.grau }
                        MouseArea { anchors.fill: parent; onClicked: post.lege(anl.index) }
                    }
                }
            }
            Text {
                anchors.right: parent.right
                anchors.rightMargin: stil.rand
                y: parent.height - stil.fuss
                height: stil.fuss
                verticalAlignment: Text.AlignVCenter
                visible: blatt.seiten > 1
                text: (blatt.seite + 1) + " / " + blatt.seiten
                color: stil.grau
                font.family: stil.sans; font.pixelSize: stil.klein
            }
            MouseArea {
                // Tippen am Rand blättert
                x: 0; y: stil.kopf + 200; width: stil.rand; height: parent.height - y
                onClicked: blatt.zurueck()
            }
            MouseArea {
                x: blatt.x; y: blatt.y; width: blatt.width; height: blatt.height
                onClicked: function(m) { if (m.x < width / 3) blatt.zurueck(); else blatt.vor() }
            }
        }
    }

    // ---------------------------------------------------------------- Ablegen
    Loader {
        anchors.fill: parent
        active: post.ansicht === "ablegen"
        focus: active
        sourceComponent: FocusScope {
            id: ab
            focus: true
            readonly property var anh: post.mail.anhaenge
            readonly property var a: anh[post.anhang] || ({})
            readonly property var ziele: [{ z: "remarkable", s: "notebook", w: "reMarkable" }, { z: "fachtexte", s: "open_book", w: "Fachtexte" }, { z: "verwaltung", s: "folder", w: "Verwaltung" }]
            property int zi: 0
            property string lage: ""
            property string satz: ""
            function los() {
                if (lage === "wartet") return
                lage = "wartet"
                satz = ""
                const id = post.offen, nr = a.nr
                post.netz.sende("/ablegen", { mail: id, anhang: nr, ziel: ziele[zi].z, name: a.name || "" }, function(s, o) {
                    if (s === 200 || s === 202) {
                        if (o && o.datei && post.netz.importeur) post.netz.importeur(o.datei, o.ordner || "")
                        post.abgelegt[id + "/" + nr] = true
                        post.ablage++
                        lage = ""
                        if (post.ansicht === "ablegen") post.ansicht = "mail"
                    } else if (s === 0 || s === 503) lage = "netz"
                    else { lage = "fehler"; satz = o && o.fehler ? o.fehler : "" }
                }, 120000)
            }
            Keys.onPressed: function(ev) {
                ev.accepted = true
                const k = stil.taste(ev)
                if (k === Qt.Key_Escape || k === Qt.Key_Backspace) post.ansicht = "mail"
                else if (k === Qt.Key_Left) zi = Math.max(0, zi - 1)
                else if (k === Qt.Key_Right || k === Qt.Key_Tab) zi = Math.min(2, zi + 1)
                else if (k === Qt.Key_Up) post.anhang = Math.max(0, post.anhang - 1)
                else if (k === Qt.Key_Down) post.anhang = Math.min(anh.length - 1, post.anhang + 1)
                else if (k >= Qt.Key_1 && k <= Qt.Key_3) zi = k - Qt.Key_1
                else if (k === Qt.Key_Return || k === Qt.Key_Enter) los()
                else ev.accepted = false
            }
            Kopf {
                stil: post.stil
                symbol: /pdf/i.test(ab.a.art || "") ? "file_pdf" : "document"
                titel: ab.a.name || ""
                neben: post.anhangText(ab.a) + (ab.anh.length > 1 ? "    " + (post.anhang + 1) + " / " + ab.anh.length : "")
                lage: ab.lage
                taten: [{ s: "arrow_left", n: "zu" }]
                onTat: post.ansicht = "mail"
            }
            Row {
                id: reihe
                anchors.horizontalCenter: parent.horizontalCenter
                y: stil.kopf + Math.round((parent.height - stil.kopf) * 0.22)
                Repeater {
                    model: ab.ziele
                    Item {
                        id: ziel
                        required property var modelData
                        required property int index
                        width: Math.min(380, Math.floor((ab.width - 2 * stil.rand) / 3))
                        height: 260
                        Rectangle { visible: ziel.index > 0; width: stil.linie; height: parent.height; color: stil.grau }
                        Image {
                            anchors.horizontalCenter: parent.horizontalCenter
                            y: 24
                            source: "qrc:/ark/icons/" + ziel.modelData.s
                            sourceSize.width: 88; sourceSize.height: 88
                        }
                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            y: 140
                            text: ziel.modelData.w
                            font.family: stil.sans
                            font.pixelSize: 36
                        }
                        Rectangle {
                            visible: ab.zi === ziel.index
                            anchors.horizontalCenter: parent.horizontalCenter
                            y: 206
                            width: 88; height: 6
                            color: "black"
                        }
                        MouseArea { anchors.fill: parent; onClicked: ab.zi = ziel.index }
                    }
                }
            }
            Row {
                visible: ab.lage !== "wartet"
                anchors.horizontalCenter: parent.horizontalCenter
                y: reihe.y + 330
                spacing: 48
                Knopf { kreis: true; gewaehlt: true; symbol: "checkmark"; onGetippt: ab.los() }
                Knopf { kreis: true; symbol: "x"; onGetippt: post.ansicht = "mail" }
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                y: reihe.y + 460
                visible: text !== ""
                text: ab.satz
                textFormat: Text.PlainText
                color: stil.grau
                font.family: stil.sans
                font.pixelSize: stil.text
            }
        }
    }

    // ---------------------------------------------------------------- Antwort
    Loader {
        anchors.fill: parent
        active: post.ansicht === "antwort"
        focus: active
        sourceComponent: FocusScope {
            id: aw
            focus: true
            property string lage: ""
            property string satz: ""
            function zu() {
                post.entwuerfe[post.offen] = feld.text
                post.ansicht = "mail"
            }
            function los() {
                const t = feld.text.trim()
                if (!t || lage === "wartet") return
                lage = "wartet"
                satz = ""
                const id = post.offen
                post.netz.sende("/z/post/antwort", { id: id, text: t }, function(s, o) {
                    if (s === 200 || s === 202) {
                        post.beantwortet[id] = s === 202 ? "wartet" : "ok"
                        delete post.entwuerfe[id]
                        lage = ""
                        if (post.ansicht === "antwort") post.ansicht = "mail"
                    } else if (s === 0 || s === 503) lage = "netz"
                    else { lage = "fehler"; satz = o && o.fehler ? o.fehler : "" }
                })
            }
            Keys.onPressed: function(ev) {
                if (stil.taste(ev) === Qt.Key_Escape) { zu(); ev.accepted = true }
                else if ((ev.key === Qt.Key_Return || ev.key === Qt.Key_Enter) && stil.strg(ev)) { los(); ev.accepted = true }
            }
            Kopf {
                stil: post.stil
                symbol: post.mail.signiert ? "calligraphy_pen" : "arrow_bend_up_left"   // Feder: geht mit Signatur hinaus
                titel: post.mail.von || post.mail.adresse || ""
                neben: aw.satz || post.mail.antwort_an || post.mail.adresse || ""
                lage: aw.lage
                taten: [{ s: "arrow_left", n: "zu" }, { s: "send", n: "los", aus: aw.lage === "wartet" }]
                onTat: function(n) { if (n === "los") aw.los(); else aw.zu() }
            }
            Item {
                id: rahmen
                x: stil.rand
                y: stil.kopf + 40
                width: Math.min(1120, parent.width - 2 * stil.rand)
                readonly property int zh: Math.max(30, Math.round(feld.cursorRectangle.height))
                height: Math.floor((parent.height - y - stil.fuss) / zh) * zh
                clip: true
                Zeichenart { id: art; anchors.fill: parent }
                TextEdit {
                    id: feld
                    focus: true
                    width: parent.width
                    y: -Math.floor(cursorRectangle.y / rahmen.height) * rahmen.height
                    text: post.entwuerfe[post.offen] || ""
                    textFormat: TextEdit.PlainText
                    wrapMode: TextEdit.Wrap
                    font.family: stil.schrift(text, stil.sans)
                    font.pixelSize: 32
                    cursorDelegate: Rectangle { width: 2; color: "black" }
                    onTextChanged: art.tippt()
                    Keys.onPressed: function(ev) {
                        if ((ev.key === Qt.Key_Return || ev.key === Qt.Key_Enter) && stil.strg(ev)) { aw.los(); ev.accepted = true }
                    }
                }
            }
        }
    }
}
