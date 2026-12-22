import QtQuick

// Wurzel der Bereiche. Die Seiten entstehen beim ersten Aufruf und bleiben danach im Speicher.
FocusScope {
    id: folio
    property string seite: ""             // "kalender" | "post" | "claude" | "anki" | "fachtexte" | "wlan"
    property bool aktiv: false
    property alias bote: dasNetz.bote
    property alias importeur: dasNetz.importeur
    signal schliessen()

    property bool hatKalender: false
    property bool hatPost: false
    property bool hatClaude: false
    property bool hatAnki: false
    property bool hatFachtexte: false
    property bool hatWlan: false
    function merke() {
        if (seite === "kalender") hatKalender = true
        else if (seite === "post") hatPost = true
        else if (seite === "claude") hatClaude = true
        else if (seite === "anki") hatAnki = true
        else if (seite === "fachtexte") hatFachtexte = true
        else if (seite === "wlan") hatWlan = true
    }
    onSeiteChanged: merke()
    Component.onCompleted: merke()

    Rectangle { anchors.fill: parent; color: "white" }
    FontLoader { id: vazir; source: "Vazirmatn-Regular.ttf" }
    Stil { id: derStil; persisch: vazir.status === FontLoader.Ready ? vazir.font.family : sans }
    Netz { id: dasNetz; objectName: "netz"; aktiv: folio.aktiv }

    Loader {
        anchors.fill: parent
        active: folio.hatKalender
        visible: folio.seite === "kalender"
        focus: visible
        sourceComponent: Kalender { objectName: "kalender"; stil: derStil; netz: dasNetz; aktiv: folio.aktiv && folio.seite === "kalender"; focus: true; onSchliessen: folio.schliessen() }
    }
    Loader {
        anchors.fill: parent
        active: folio.hatPost
        visible: folio.seite === "post"
        focus: visible
        sourceComponent: Post { objectName: "post"; stil: derStil; netz: dasNetz; aktiv: folio.aktiv && folio.seite === "post"; focus: true; onSchliessen: folio.schliessen() }
    }
    Loader {
        anchors.fill: parent
        active: folio.hatClaude
        visible: folio.seite === "claude"
        focus: visible
        sourceComponent: Claude { objectName: "claude"; stil: derStil; netz: dasNetz; aktiv: folio.aktiv && folio.seite === "claude"; focus: true; onSchliessen: folio.schliessen() }
    }
    Loader {
        anchors.fill: parent
        active: folio.hatAnki
        visible: folio.seite === "anki"
        focus: visible
        sourceComponent: Anki { objectName: "anki"; stil: derStil; netz: dasNetz; aktiv: folio.aktiv && folio.seite === "anki"; focus: true; onSchliessen: folio.schliessen() }
    }
    Loader {
        anchors.fill: parent
        active: folio.hatFachtexte
        visible: folio.seite === "fachtexte"
        focus: visible
        sourceComponent: Fachtexte { objectName: "fachtexte"; stil: derStil; netz: dasNetz; aktiv: folio.aktiv && folio.seite === "fachtexte"; focus: true; onSchliessen: folio.schliessen() }
    }
    Loader {
        anchors.fill: parent
        active: folio.hatWlan
        visible: folio.seite === "wlan"
        focus: visible
        sourceComponent: Wlan { objectName: "wlan"; stil: derStil; netz: dasNetz; aktiv: folio.aktiv && folio.seite === "wlan"; focus: true; onSchliessen: folio.schliessen() }
    }
}
