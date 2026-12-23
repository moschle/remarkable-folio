import QtQuick
import com.remarkable
import common
import xofm.libs.library
import xofm.libs.sceneview

// Ein PDF rechts neben dem Notizbuch, nur zum Lesen. Der Editor links bleibt das Original und behält die Tastatur.
Item {
    id: bei
    property string notizbuch: ""     // Kennung des offenen Notizbuchs
    property bool moeglich: false     // quer, Notizbuchseite, Tastatur dran
    property bool leiste: true        // Werkzeugleiste ausgeklappt; ohne sie bleibt auch der Knopf weg
    property bool offen: false
    property var dokument: null
    property int seite: 0
    readonly property bool sichtbar: moeglich && offen
    readonly property int anzahl: dokument ? dokument.pageCount : 0
    property Stil stil: Stil {}
    property var editor: null         // DeviceSceneView des Notizbuchs
    readonly property var flaeche: editor ? editor.sceneView : null
    property int listenseite: 0
    property var gelesen: ({})        // Kennung -> zuletzt gezeigte Seite

    // Der Text links behält seine Zeilen, die Ansicht wird nur so weit verkleinert, dass sie ganz zu sehen sind.
    function einpassen() {
        const f = flaeche, t = editor ? editor.tileManager : null
        if (!f || !t || editor.status !== SceneView.Active || !editor.notePage) return
        const breit = f.textContentBoundary.width
        const mass = sichtbar && breit > 0 ? Math.min(1, (editor.width - 48) / (breit * editor.defaultScale)) * editor.defaultScale : editor.defaultScale
        if (Math.abs(t.scale - mass) < 0.001) return
        const oben = t.viewToScene(Qt.point(0, 0)).y
        const x = sichtbar && breit > 0 ? f.textContentBoundary.x + breit / 2 : editor.defaultCenter.x
        f.setFocalPoint(Qt.point(x, oben + editor.height / 2 / mass), mass)
    }
    Timer { id: gleich; interval: 60; onTriggered: bei.einpassen() }
    onSichtbarChanged: gleich.restart()
    Connections {
        target: bei.sichtbar ? bei.editor : null
        function onWidthChanged() { gleich.restart() }
        function onSceneViewChanged() { gleich.restart() }
        function onStatusChanged() { gleich.restart() }
    }
    // Im Original folgt die Ansicht dem Cursor schon 200 Punkte vor dem Rand, das schöbe den schmalen Text seitlich weg
    Binding {
        target: bei.flaeche
        property: "cursorTrackingArea"
        when: bei.sichtbar && bei.flaeche !== null
        value: bei.editor && bei.editor.textMode && bei.editor.viewTracksTextCursor
            ? Qt.rect(4, 200, bei.editor.width - 8, bei.editor.height * 0.85 - 200) : Qt.rect(0, 0, 0, 0)
    }

    onNotizbuchChanged: offen = false
    onMoeglichChanged: if (!moeglich) blatt.weg(); else if (offen && dokument) blatt.neu()

    function zeige(id) {
        dokument = Library.entryForId(id)
        seite = dokument ? Math.max(0, Math.min(dokument.pageCount - 1, gelesen[id] ?? (dokument.lastOpenedPage || 0))) : 0
        blatt.neu()
    }
    function blaettern(n) {
        const s = Math.max(0, Math.min(anzahl - 1, seite + n))
        if (s !== seite) { seite = s; gelesen[dokument.id] = s; blatt.neu() }
    }
    function auf() { offen = true; if (dokument) blatt.neu() }
    function zu() { offen = false; blatt.weg() }

    LibrarySearch {
        id: zuletzt
        library: Library
        filter: LibraryView.Documents
        sortOrder: LibraryView.RecentlyOpenedDate
        showRecentsIfTermEmpty: false
        maximumResults: 200
    }
    readonly property var pdfs: {
        if (!sichtbar) return []
        return zuletzt.entryIds.filter(function(i) {
            const d = Library.entryForId(i)
            return i !== bei.notizbuch && d && d.fileType !== Document.Notebook && !d.lockedByPassword && !d.archived
        }).map(function(i) {
            const d = Library.entryForId(i)
            return [Math.max(Number(d.lastOpened) || 0, Number(d.lastModified) || 0), i]
        }).sort(function(a, b) { return b[0] - a[0] }).map(function(x) { return x[1] })
    }

    readonly property int listenseiten: Math.max(1, Math.ceil(pdfs.length / 12))

    Rectangle {
        visible: bei.sichtbar
        anchors.fill: parent
        color: "white"
        Rectangle { width: 2; height: parent.height; color: "black" }
        MouseArea { anchors.fill: parent }     // Finger hier blättern nicht im Notizbuch

        Item {
            id: kopf
            anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: 24 }
            height: 100
            Text {
                anchors { left: parent.left; right: knoepfe.left; verticalCenter: parent.verticalCenter }
                text: bei.dokument ? bei.dokument.visibleName : ""
                elide: Text.ElideRight
                textFormat: Text.PlainText
                font.family: bei.stil.schrift(text, bei.stil.sans)
                font.pixelSize: bei.stil.klein
            }
            Row {
                id: knoepfe
                anchors { right: parent.right; rightMargin: 100; verticalCenter: parent.verticalCenter }
                Knopf {
                    symbol: "chevron_left"
                    enabled: bei.dokument ? bei.seite > 0 : bei.listenseite > 0
                    onGetippt: { if (bei.dokument) bei.blaettern(-1); else bei.listenseite-- }
                }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: bei.dokument ? (bei.seite + 1) + " / " + bei.anzahl : (bei.listenseite + 1) + " / " + bei.listenseiten
                    color: bei.stil.grau
                    font.family: bei.stil.sans
                    font.pixelSize: bei.stil.klein
                }
                Knopf {
                    symbol: "chevron_right"
                    enabled: bei.dokument ? bei.seite < bei.anzahl - 1 : bei.listenseite < bei.listenseiten - 1
                    onGetippt: { if (bei.dokument) bei.blaettern(1); else bei.listenseite++ }
                }
                Knopf { visible: bei.dokument !== null; symbol: "document"; onGetippt: { blatt.weg(); bei.dokument = null } }
            }
        }

        Item {
            id: blatt
            property var ansicht: null
            visible: bei.dokument !== null
            anchors { left: parent.left; right: parent.right; top: kopf.bottom; bottom: parent.bottom; leftMargin: 2 }
            clip: true
            function weg() { if (ansicht) { ansicht.visible = false; ansicht.destroy(); ansicht = null } }
            function neu() {
                weg()
                if (bei.sichtbar && bei.dokument && width > 0)
                    ansicht = art.createObject(blatt, { pageId: bei.dokument.idForPage(bei.seite), document: bei.dokument })
            }
            Component {
                id: art
                SceneView {
                    width: blatt.width
                    height: blatt.height
                    viewportType: SceneView.DeviceViewport
                    limitScrollingToPaper: true
                    tileImageFormat: EPFramebuffer.format ?? SceneView.Format_RGB32
                    tileSize: Qt.size(blatt.width / 2, blatt.height / 2)
                    focus: false
                }
            }
            MouseArea {
                anchors.fill: parent
                z: 1
                property real x0
                onPressed: function(m) { x0 = m.x }
                onReleased: function(m) {
                    if (Math.abs(m.x - x0) > 80) bei.blaettern(m.x < x0 ? 1 : -1)
                    else bei.blaettern(m.x > width / 2 ? 1 : -1)
                }
            }
        }

        Column {
            visible: bei.dokument === null
            anchors { left: parent.left; right: parent.right; top: kopf.bottom; leftMargin: 24; rightMargin: 24 }
            Repeater {
                model: bei.dokument === null ? bei.pdfs.slice(bei.listenseite * 12, bei.listenseite * 12 + 12) : []
                Item {
                    required property var modelData
                    readonly property var eintrag: Library.entryForId(modelData)
                    width: parent.width
                    height: 100
                    Rectangle { width: parent.width; height: 1; color: "black" }
                    Text {
                        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter }
                        text: parent.eintrag ? parent.eintrag.visibleName : ""
                        elide: Text.ElideRight
                        textFormat: Text.PlainText
                        font.family: bei.stil.schrift(text, bei.stil.sans)
                        font.pixelSize: bei.stil.text
                    }
                    MouseArea { anchors.fill: parent; onClicked: bei.zeige(parent.modelData) }
                }
            }
        }
    }

    // Ein Knopf öffnet und schließt
    Rectangle {
        visible: bei.sichtbar || bei.moeglich && bei.leiste
        anchors { right: parent.right; top: parent.top; topMargin: bei.sichtbar ? 6 : 106; rightMargin: 6 }
        width: 88; height: 88
        color: "white"
        Knopf { symbol: bei.sichtbar ? "x" : "open_book"; onGetippt: bei.sichtbar ? bei.zu() : bei.auf() }
    }
}
