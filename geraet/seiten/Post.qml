import QtQuick

FocusScope {
    id: post
    required property Stil stil
    required property Netz netz
    required property Persisch persisch
    property bool aktiv: false
    signal schliessen()

    readonly property bool quer: width > height
    property string ansicht: "liste"      // "liste" | "mail" | "ablegen" | "antwort" | "alle" | "weiter" | "neu"

    // Liste
    property string ordner: "eingang"     // "eingang" | "gesendet" | "papierkorb"
    property bool sucht: false            // die Suchzeile ist offen
    property string suche: ""             // wonach die Liste gerade gefiltert ist
    property bool waehlt: false           // mehrere markieren
    property var markiert: ({})           // id -> true
    readonly property int zahl: Object.keys(markiert).length
    property var verworfen: null          // { fach, entwurf }: eben gelöschter Entwurf, unten zurückzuholen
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
    property var entwuerfe: ({})          // id oder "neu" -> { an, betreff, text, anhaenge }
    property var adressbuch: ({})         // { von, signiert, adressen: [{ name, adresse }] }
    property string adressBild: ""
    property string versand: ""           // "ok" | "wartet": die eben geschriebene neue Mail
    property var abgelegt: ({})           // id/nr -> true
    property int ablage: 0                // Zähler, damit Bindungen auf abgelegt neu rechnen
    property int anhang: 0

    // Eine wartende Mail kam nicht durch: der Entwurf kommt zurück, unten steht, warum
    property var absage: null             // { kennung, satz, fach, entwurf }
    property string hinweis: ""
    function holeAbsage() {
        netz.hole("/abgelehnt", function(s, o) {
            if (s !== 200 || !o) return
            const a = o.find(function(x) { return x.pfad === "post/neu" || x.pfad === "post/antwort" })
            if (!a) { absage = null; return }
            if (absage && absage.kennung === a.kennung) return
            const e = a.entwurf && a.entwurf.anhaenge ? a.entwurf : null
            const fach = !e ? "" : e.fach || e.id || "neu"
            if (e && entwuerfe[fach]) return      // dort liegt schon ein anderer Entwurf, erst danach
            if (e) entwuerfe[fach] = e
            absage = { kennung: a.kennung, satz: a.satz, fach: fach }
        })
    }
    function absageWeg(fach) {
        if (fach !== undefined && (!absage || absage.fach !== fach)) return
        if (absage) netz.sende("/abgelehnt/weg", { kennung: absage.kennung })
        absage = null
        hinweis = ""
    }
    function zurAbsage() {
        if (!absage && liegt) { const f = liegt; liegt = ""; hinweis = ""; return zumEntwurf(f) }
        if (!absage || !absage.fach) return absageWeg()
        zumEntwurf(absage.fach)
    }
    function zumEntwurf(fach) {           // "neu", id, "alle:" + id oder "weiter:" + id
        if (fach === "neu") return schreibe()
        const t = /^(?:(alle|weiter):)?(.*)$/.exec(fach)
        offen = t[2]
        holeMail()
        if (t[1] === "weiter") buch()
        ansicht = t[1] || "antwort"
    }
    function holeEntwurf() {
        const v = verworfen
        verworfen = null
        entwuerfe[v.fach] = v.entwurf
        sichere()
        zumEntwurf(v.fach)
    }

    onAktivChanged: {
        if (!aktiv) return
        zeige()
        if (ansicht === "mail" && (!mail || mailLage !== "")) holeMail()
    }
    Component.onCompleted: {
        if (aktiv) zeige()
        // Entwürfe von vor dem Neustart: liegen wieder in ihren Fächern, unten steht ein Hinweis
        netz.entwurf("post", function(o) {
            let erster = ""
            for (const f in o) if (!entwuerfe[f]) { entwuerfe[f] = o[f]; if (!erster) erster = f }
            if (erster && ansicht === "liste" && !absage && !verworfen) { liegt = erster; hinweis = "Entwurf liegt bereit" }
        })
    }
    property string liegt: ""              // Fach eines wiedergefundenen Entwurfs
    function sichere() { netz.merkeEntwurf("post", entwuerfe) }

    function zeige() {
        const s = seite, ord = ordner, w = suche, fach = ord + s + " " + w
        versand = ""
        const b = blaetter[fach]
        if (b) setze(b.o)
        else { mails = []; hat = false }
        if (!aktiv) return
        if (!b) lage = "laden"
        netz.lade("post?seite=" + s + (ord === "eingang" ? "" : "&ordner=" + ord) + (w ? "&suche=" + encodeURIComponent(w) : ""), b ? b.bild : "", function(o, bild) {
            blaetter[fach] = { o: o, bild: bild }
            if (s === seite && ord === ordner && w === suche) setze(o)
        }, function(l, t) {
            if (s !== seite || ord !== ordner || w !== suche) return
            lage = l === "" && mails.length === 0 ? "leer" : l
            satz = t
        })
        holeAbsage()
    }
    onAnsichtChanged: if (ansicht !== "liste") verworfen = null
    function schreibe() {
        ansicht = "neu"
        buch()
    }
    function leiteWeiter() {
        if (!mail) return
        ansicht = "weiter"
        buch()
    }
    function buch() {
        netz.lade("post/adressen", adressBild, function(o, bild) { adressbuch = o; adressBild = bild }, function() {})
    }
    function setze(o) {
        mails = (o.mails || []).filter(function(m) { return !weg[m.id] })
        seiten = Math.max(1, o.seiten || 1)
        // Die letzte Mail der letzten Seite ist weg: nicht auf einer leeren Seite hinter dem Ende stehen bleiben
        if (seite > seiten) { seite = seiten; sel = 0; Qt.callLater(zeige); return }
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
        ansicht = "mail"
        holeMail()
        const id = m.id
        if (m.neu && !gelesen[id]) {
            gelesen[id] = true
            netz.sende("/z/post/gelesen", { id: id })
            m.neu = false
            mails = mails.slice()
        }
    }
    function holeMail() {
        const id = offen
        if (!briefe[id] && Object.keys(briefe).length > 30) briefe = ({})
        mail = briefe[id] ? briefe[id].o : null
        mailLage = mail ? "" : "laden"
        netz.lade("post/mail?id=" + encodeURIComponent(id), briefe[id] ? briefe[id].bild : "", function(o, bild) {
            briefe[id] = { o: o, bild: bild }
            if (id === offen) mail = o
        }, function(l, t) {
            if (id !== offen) return
            mailLage = l
            mailSatz = t
        })
    }
    function zeigeOrdner(o) {
        ordner = o
        waehlt = false
        markiert = ({})
        seite = 1
        sel = 0
        zeige()
    }
    // Löschen heißt: in den Papierkorb des Kontos. Im Papierkorb holt dieselbe Taste die Mail zurück.
    function verschiebe(liste) {
        const ids = liste.filter(function(id) { return id && !weg[id] })
        if (!ids.length) return
        for (const id of ids) weg[id] = true
        netz.sende("/z/post/verschieben", { ids: ids, ziel: ordner === "papierkorb" ? "zurueck" : "papierkorb" }, function(s, o) {
            if (s === 200 || s === 202) {
                if (s === 200) { blaetter = ({}); zeige() }
                return
            }
            for (const id of ids) delete weg[id]
            zeige()
            hinweis = o && o.fehler ? o.fehler : "Nicht verschoben"      // lage räumt das Neuladen gleich wieder weg
        })
        mails = mails.filter(function(m) { return ids.indexOf(m.id) < 0 })
        if (sel >= mails.length) sel = Math.max(0, mails.length - 1)
        if (ansicht === "mail") ansicht = "liste"
    }
    function markiere(i) {
        const m = mails[i]
        if (!m) return
        sel = i
        waehlt = true
        const neu = Object.assign({}, markiert)
        if (neu[m.id]) delete neu[m.id]; else neu[m.id] = true
        markiert = neu
    }
    function waehleFertig() { waehlt = false; markiert = ({}) }
    function raeume() { const ids = Object.keys(markiert); waehleFertig(); verschiebe(ids) }
    function oeffneSuche() { waehleFertig(); sucht = true; suchzeile.fasse() }
    function filtere(w) {
        w = w.trim()
        if (w === suche) return
        suche = w
        seite = 1
        sel = 0
        zeige()
    }
    function sucheZu() {
        suchzeile.text = ""
        sucht = false
        post.forceActiveFocus()
        filtere("")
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
        if (ev.key === Qt.Key_F && stil.strg(ev)) return oeffneSuche()
        if (lenke(ev)) return
        // Die Suche ist offen, der Cursor steht aber nicht mehr im Feld (nach einem Treffer): Buchstaben tippen weiter
        if (sucht && stil.taste(ev) !== Qt.Key_Escape && suchzeile.nimm(ev)) return
        switch (stil.taste(ev)) {
        case Qt.Key_Left: blaettere(-1); break
        case Qt.Key_Right: blaettere(1); break
        case Qt.Key_Return: case Qt.Key_Enter: case Qt.Key_Space: if (waehlt) markiere(sel); else oeffne(sel); break
        case Qt.Key_X: markiere(sel); break
        case Qt.Key_S: case Qt.Key_Slash: oeffneSuche(); break
        case Qt.Key_E: zeigeOrdner("eingang"); break
        case Qt.Key_N: schreibe(); break
        case Qt.Key_R: zeige(); break
        case Qt.Key_G: zeigeOrdner("gesendet"); break
        case Qt.Key_P: zeigeOrdner("papierkorb"); break
        case Qt.Key_Z: if (verworfen) holeEntwurf(); else if (absage || hinweis) zurAbsage(); break
        // Die Rücktaste löscht hier nicht: in der Mail heißt sie "zurück", zweimal gedrückt wäre die Mail sonst weg
        case Qt.Key_Delete: case Qt.Key_D: if (waehlt) raeume(); else if (mails[sel]) verschiebe([mails[sel].id]); break
        case Qt.Key_Escape:
            if (waehlt) waehleFertig()
            else if (sucht) sucheZu()
            else if (ordner !== "eingang") zeigeOrdner("eingang")
            else schliessen()
            break
        default: ev.accepted = false
        }
    }
    function lenke(ev) {                  // gilt auch, während der Cursor in der Suche steht
        switch (ev.key) {
        case Qt.Key_Down: case Qt.Key_Tab: waehle(1); return true
        case Qt.Key_Up: case Qt.Key_Backtab: waehle(-1); return true
        case Qt.Key_PageUp: blaettere(-1); return true
        case Qt.Key_PageDown: blaettere(1); return true
        }
        return false
    }

    // ---------------------------------------------------------------- Liste
    Item {
        anchors.fill: parent
        visible: post.ansicht === "liste"

        Kopf {
            stil: post.stil
            titel: post.zahl + " gewählt"
            reiter: post.waehlt ? [] : [{ w: "Eingang", n: "eingang" }, { w: "Gesendet", n: "gesendet" }, { w: "Papierkorb", n: "papierkorb" }]
            reiterAn: post.ordner
            eingabe: post.sucht ? suchzeile.fasse : null
            onReiterGetippt: function(n) { post.zeigeOrdner(n) }
            gewaehlt: post.sucht ? "suche" : ""
            lage: post.lage === "laden" ? (post.hat ? "" : "wartet") : post.versand === "wartet" ? "wartet" : post.lage === "netz" ? "netz" : post.lage === "fehler" && post.hat ? "fehler" : post.versand
            taten: post.waehlt ? [{ s: "x", n: "fertig" }, { s: post.ordner === "papierkorb" ? "restore" : "trashcan", n: "weg", aus: !post.zahl }, { s: "chevron_left", n: "vor", aus: post.seite <= 1 }, { s: "chevron_right", n: "nach", aus: post.seite >= post.seiten }]
                : [{ s: "text_edit", n: "neu" }, { s: "lens", n: "suche" }, { s: "checkbox_checked", n: "waehlen", aus: !post.mails.length }, { s: "chevron_left", n: "vor", aus: post.seite <= 1 }, { s: "chevron_right", n: "nach", aus: post.seite >= post.seiten }, { s: "rotate", n: "frisch" }]
            onTat: function(n) {
                if (n === "vor") post.blaettere(-1)
                else if (n === "nach") post.blaettere(1)
                else if (n === "neu") post.schreibe()
                else if (n === "suche") { if (post.sucht) post.sucheZu(); else post.oeffneSuche() }
                else if (n === "waehlen") post.waehlt = true
                else if (n === "fertig") post.waehleFertig()
                else if (n === "weg") post.raeume()
                else post.zeige()
            }
        }
        Suchzeile {
            id: suchzeile
            visible: post.sucht
            stil: post.stil
            persisch: post.persisch
            schliessbar: true
            lenke: post.lenke
            onLos: {
                if (text.trim() === post.suche && post.suche !== "") { if (post.lage === "") post.oeffne(post.sel) }
                else post.filtere(text)
            }
            onZu: post.sucheZu()
        }
        Item {
            id: liste
            y: stil.kopf + (post.sucht ? 88 : 0)
            width: parent.width
            height: parent.height - y - stil.fuss
            clip: true
            readonly property int reihe: Math.max(100, Math.min(post.quer ? 140 : 180, Math.floor(height / 9)))   // hochkant füllen die neun Zeilen die Seite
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
                    Image {
                        visible: post.waehlt
                        x: stil.rand - 14
                        anchors.verticalCenter: parent.verticalCenter
                        source: "qrc:/ark/icons/" + (post.markiert[zeile.modelData.id] ? "checkbox_checked" : "checkbox_unchecked")
                        sourceSize.width: 40; sourceSize.height: 40
                    }
                    Rectangle { visible: !!zeile.modelData.neu && !post.waehlt; x: stil.rand; y: parent.height / 2 - 33; width: 14; height: 14; radius: 7; color: "black" }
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
                    MouseArea {
                        anchors.fill: parent
                        onClicked: { if (post.waehlt) post.markiere(zeile.index); else post.oeffne(zeile.index) }
                        onPressAndHold: post.markiere(zeile.index)
                    }
                }
            }
            Zustand {
                stil: post.stil
                anchors.fill: parent
                lage: post.mails.length > 0 ? "" : post.lage === "laden" ? (post.suche ? "laden" : "") : post.lage === "leer" && post.suche ? "nichts" : post.lage
                satz: lage === "nichts" ? "Keine Mail" : post.lage === "leer" ? "" : post.satz
            }
        }
        Row {
            id: fuss
            x: stil.rand
            y: parent.height - stil.fuss
            height: stil.fuss
            spacing: 12
            readonly property string absage: post.verworfen ? "Entwurf gelöscht, zurückholen" : !post.absage ? post.hinweis : (post.absage.fach ? "Nicht gesendet: " : "") + post.absage.satz
            visible: post.gestoert.length > 0 || absage !== ""
            TapHandler { enabled: fuss.absage !== ""; margin: 20; onTapped: { if (post.verworfen) post.holeEntwurf(); else post.zurAbsage() } }
            Image { anchors.verticalCenter: parent.verticalCenter; source: "qrc:/ark/icons/" + (post.verworfen ? "undo" : "warning_circle"); sourceSize.width: 32; sourceSize.height: 32 }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: fuss.absage || post.gestoert.join(", ")
                width: Math.min(implicitWidth, post.width - 260)
                elide: Text.ElideRight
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
                if (k === Qt.Key_Escape || k === Qt.Key_Backspace) post.ansicht = "liste"
                else if (k === Qt.Key_Delete || k === Qt.Key_D) post.verschiebe([post.offen])      // das Type Folio hat kein Entf
                else if (k === Qt.Key_Right || k === Qt.Key_Down || k === Qt.Key_Space || k === Qt.Key_PageDown) blatt.vor()
                else if (k === Qt.Key_Left || k === Qt.Key_Up || k === Qt.Key_PageUp) blatt.zurueck()
                else if (k === Qt.Key_A) { if (post.mail) post.ansicht = (ev.modifiers & Qt.ShiftModifier) && (mv.m.alle || []).length ? "alle" : "antwort" }
                else if (k === Qt.Key_W && !stil.strg(ev)) post.leiteWeiter()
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
                       .concat((mv.m.alle || []).length ? [{ s: "arrow_bend_up_left", n: "alle", z: "alle" }] : [])
                       .concat([{ s: "arrow_bend_up_right", n: "weiter", aus: !post.mail }])
                       .concat(mv.anh.length ? [{ s: "import", n: "ablegen" }] : [])
                       .concat([{ s: post.ordner === "papierkorb" ? "restore" : "trashcan", n: "weg" }])
                onTat: function(n) {
                    if (n === "zu") post.ansicht = "liste"
                    else if (n === "antwort" || n === "alle") post.ansicht = n
                    else if (n === "weiter") post.leiteWeiter()
                    else if (n === "weg") post.verschiebe([post.offen])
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
                neben: post.anhangText(ab.a) + (ab.anh.length > 1 ? "  ·  " + (post.anhang + 1) + " / " + ab.anh.length : "")
                lage: ab.lage
                taten: [{ s: "arrow_left", n: "zu" }].concat(ab.anh.length > 1 ? [{ s: "chevron_left", n: "vor", aus: post.anhang === 0 }, { s: "chevron_right", n: "nach", aus: post.anhang >= ab.anh.length - 1 }] : [])
                onTat: function(n) {
                    if (n === "zu") post.ansicht = "mail"
                    else post.anhang += n === "vor" ? -1 : 1
                }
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

    // ---------------------------------------------------------------- Schreiben: neue Mail oder Antwort
    Loader {
        anchors.fill: parent
        active: ["antwort", "alle", "weiter", "neu"].indexOf(post.ansicht) >= 0
        focus: active
        sourceComponent: Schreiben {
            persisch: post.persisch
            focus: true
            stil: post.stil
            netz: post.netz
            readonly property bool neu: post.ansicht === "neu"
            fach: neu ? "neu" : (post.ansicht === "antwort" ? "" : post.ansicht + ":") + post.offen
            readonly property var m: post.mail || ({})
            antwortAuf: neu || post.ansicht === "weiter" ? "" : post.offen
            alle: post.ansicht === "alle"
            weiter: post.ansicht === "weiter" ? post.offen : ""
            titel: neu ? "Neue Mail" : weiter ? "Weiterleiten" : m.von || m.adresse || ""
            adresse: neu ? post.adressbuch.von || "" : weiter ? m.eigene || "" : (m.antwort_an || m.adresse || "") + (alle ? ", " + (m.alle || []).join(", ") : "")
            signiert: neu ? !!post.adressbuch.signiert : !!m.signiert
            adressen: post.adressbuch.adressen || []
            Component.onCompleted: beginne(post.entwuerfe[fach] || (!weiter ? null : {
                an: "", betreff: /^\s*(fwd?|wg)\s*:/i.test(m.betreff || "") ? m.betreff : "Fwd: " + (m.betreff || ""), text: "",
                anhaenge: (m.anhaenge || []).map(function(a) { return { id: "mail:" + a.nr, nr: a.nr, name: a.name, art: "mail", als: a.art, groesse: a.groesse } }) }))
            onVerwirf: function(entwurf) {
                if (entwurf.an || entwurf.text || !weiter && (entwurf.betreff || entwurf.anhaenge.length)) post.verworfen = { fach: fach, entwurf: entwurf }
                delete post.entwuerfe[fach]
                post.sichere()
                post.absageWeg(fach)
                post.ansicht = "liste"
            }
            onGetippt: function(entwurf) {
                if (entwurf.an || entwurf.text || !weiter && (entwurf.betreff || entwurf.anhaenge.length)) post.entwuerfe[fach] = entwurf
                else delete post.entwuerfe[fach]
                post.sichere()
            }
            onZu: function(entwurf) {
                if (entwurf.an || entwurf.text || !weiter && entwurf.anhaenge.length) post.entwuerfe[fach] = entwurf
                else { delete post.entwuerfe[fach]; post.absageWeg(fach) }
                post.sichere()
                post.ansicht = neu ? "liste" : "mail"
            }
            onHinaus: function(wie, hinweis) {
                delete post.entwuerfe[fach]
                post.sichere()
                post.absageWeg(fach)
                post.hinweis = hinweis
                post.blaetter = ({})
                if (neu) {
                    post.ansicht = "liste"
                    post.zeige()
                    post.versand = wie
                } else {
                    post.beantwortet[post.offen] = wie
                    post.ansicht = "mail"
                }
            }
        }
    }
}
