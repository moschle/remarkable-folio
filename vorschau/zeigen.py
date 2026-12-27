#!/usr/bin/env python3
"""Vorschau und Prüfung der Seiten ohne Gerät (PySide6, offscreen, Software-Zeichnung).

    python3 zeigen.py <seite> [breite hoehe] [--hoch] [--fall voll] [--ohne-netz] [--ohne-vorrat]
                      [--claude zu] [--tasten "Down,Return,text:Hallo,Ctrl+Return"]   -> bild_<seite>.png
    python3 zeigen.py alle       alle Zustände quer und hochkant nach bilder/
    python3 zeigen.py pruefen [quer|hoch|rest|tippen]    Tastaturbedienung mit QTest
"""
import os, sys, glob, time, faulthandler
if os.environ.get("FOLIO_FRIST"): faulthandler.dump_traceback_later(int(os.environ["FOLIO_FRIST"]), exit=True)
HIER = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HIER, "lib")
if os.path.isdir(LIB) and LIB not in os.environ.get("LD_LIBRARY_PATH", ""):
    os.environ["LD_LIBRARY_PATH"] = LIB + ":" + os.environ.get("LD_LIBRARY_PATH", "")
    os.execv(sys.executable, [sys.executable] + sys.argv)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.fonts.warning=false")
for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"):
    os.environ.pop(k, None)
os.environ["no_proxy"] = "127.0.0.1,localhost"

from PySide6.QtGui import QGuiApplication, QFontDatabase
from PySide6.QtQuick import QQuickView
from PySide6.QtCore import QResource, QUrl, Qt, QObject, QEventLoop, QTimer, qInstallMessageHandler
from PySide6.QtNetwork import QNetworkProxy
from PySide6.QtTest import QTest
sys.path.insert(0, HIER)
import attrappe

MELDUNGEN = []


def meldung(art, ort, text):
    if "xofm.libs.epaper" in text or "Zeichenart" in text:
        return                      # gibt es nur auf dem Gerät
    MELDUNGEN.append(text)
    print("QML:", text, file=sys.stderr)


def warte(ms):
    schleife = QEventLoop()
    QTimer.singleShot(ms, schleife.quit)
    schleife.exec()


class Fenster:
    def __init__(self, seite, breite=1872, hoehe=1404, aktiv=True):
        self.v = QQuickView()
        self.v.setResizeMode(QQuickView.SizeRootObjectToView)
        self.v.resize(breite, hoehe)
        self.v.setSource(QUrl.fromLocalFile(os.path.join(HIER, "Rahmen.qml")))
        for e in self.v.errors():
            MELDUNGEN.append(e.toString()); print(e.toString(), file=sys.stderr)
        self.folio = self.v.rootObject().findChild(QObject, "folio")
        self.folio.setProperty("aktiv", aktiv)
        self.folio.setProperty("seite", seite)
        self.v.show()
        self.v.requestActivate()
        self.folio.forceActiveFocus()
        warte(450)

    def seite(self, name=None):
        return self.folio.findChild(QObject, name or self.folio.property("seite"))

    def taste(self, t):
        if t.startswith("text:"):
            for z in t[5:]:
                QTest.keyClick(self.v, z) if z.isascii() else self.tippe(z)
            warte(40)
            return
        mod = Qt.NoModifier
        while "+" in t and len(t) > 1:
            m, t = t.split("+", 1)
            mod |= {"Ctrl": Qt.ControlModifier, "Shift": Qt.ShiftModifier}[m]
        if len(t) == 1:
            QTest.keyClick(self.v, t.lower() if mod == Qt.NoModifier else t, mod)
        else:
            QTest.keyClick(self.v, getattr(Qt, "Key_" + t), mod)
        warte(140)

    def tippe(self, zeichen):
        from PySide6.QtGui import QKeyEvent
        from PySide6.QtCore import QEvent
        for art in (QEvent.KeyPress, QEvent.KeyRelease):
            QGuiApplication.sendEvent(self.v, QKeyEvent(art, 0, Qt.NoModifier, zeichen))

    def tasten(self, folge):
        for t in folge.split(","):
            if t:
                self.taste(t.strip() if not t.startswith("text:") else t)
        warte(250)

    def tipp(self, x, y):
        from PySide6.QtCore import QPoint
        QTest.mouseClick(self.v, Qt.LeftButton, Qt.NoModifier, QPoint(x, y))
        warte(200)

    def bild(self, pfad):
        warte(120)
        self.v.grabWindow().save(pfad)

    def zu(self):
        self.v.hide(); self.v.deleteLater(); warte(30)


# Name, Seite, Lage der Attrappe, Tasten
ZUSTAENDE = [
    ("kalender", "kalender", {}, ""),
    ("kalender_gewaehlt", "kalender", {}, "Down,Down"),
    ("kalender_monat", "kalender", {"fall": "voll"}, "M"),
    ("kalender_termin", "kalender", {}, "Down,Return"),
    ("kalender_neu", "kalender", {}, "n,text:Zahnarzt,Tab,Right,Tab,text:930,Tab,text:1015,Tab,Right"),
    ("kalender_voll", "kalender", {"fall": "voll"}, ""),
    ("kalender_naechste_woche", "kalender", {}, "Right"),
    ("kalender_leer", "kalender", {"fall": "leer"}, ""),
    ("kalender_ohne_netz", "kalender", {"netz": False}, ""),
    ("kalender_ohne_netz_ohne_vorrat", "kalender", {"netz": False, "vorrat": False}, ""),
    ("kalender_nicht_eingerichtet", "kalender", {"fall": "einrichten"}, ""),
    ("post", "post", {}, ""),
    ("post_seite3", "post", {"fall": "voll"}, "Right,Right"),
    ("post_mail", "post", {}, "Return"),
    ("post_mail_persisch", "post", {}, "Down,Return"),
    ("post_mail_lang", "post", {}, "Down,Down,Return"),
    ("post_mail_lang_seite2", "post", {}, "Down,Down,Return,Right"),
    ("post_mail_ohne_absender", "post", {}, "Down,Down,Down,Down,Down,Down,Return"),
    ("post_ablegen", "post", {}, "Return,l,Right"),
    ("post_antwort", "post", {}, "Return,a,text:Guten Tag,Return,Return,text:vielen Dank. Ich komme morgen um zehn in den Lesesaal.,Return,Return,text:Freundliche Gruesse"),
    ("post_neu", "post", {}, "n,text:uni"),
    ("post_neu_voll", "post", {}, "n,text:jon,Return,Return,text:Kapitel 3,Return,Ctrl+D,Return,Right,text:fahnen,Return,Ctrl+Return,text:Lieber Jonas,Return,Return,text:anbei die neue Fassung."),
    ("post_anhaenge", "post", {}, "n,Ctrl+D,Return,Right,Down,Down,Down,Return"),
    ("post_leer", "post", {"fall": "leer"}, ""),
    ("post_ohne_netz", "post", {"netz": False}, ""),
    ("post_ohne_netz_ohne_vorrat", "post", {"netz": False, "vorrat": False}, ""),
    ("post_nicht_eingerichtet", "post", {"fall": "einrichten"}, ""),
    ("claude", "claude", {}, ""),
    ("claude_tippen", "claude", {}, "text:Und der dritte Absatz? Passt die Datierung zu dem,Shift+Return,text:was im Repertorium steht?"),
    ("claude_aenderung_gewaehlt", "claude", {}, "Tab,Right"),
    ("claude_denkt", "claude", {"claude": "denkt"}, ""),
    ("claude_lang", "claude", {"claude": "lang"}, ""),
    ("claude_lang_seite1", "claude", {"claude": "lang"}, "Up"),
    ("claude_dokumente", "claude", {}, "@dok,Down,Down"),
    ("claude_zu", "claude", {"claude": "zu"}, ""),
    ("claude_zeit_aus", "claude", {"claude": "aus"}, ""),
    ("claude_leer", "claude", {"claude": "leer"}, ""),
    ("claude_ohne_netz_ohne_vorrat", "claude", {"netz": False, "vorrat": False}, ""),
    ("claude_nicht_eingerichtet", "claude", {"fall": "einrichten"}, ""),
    ("lexikon", "lexikon", {}, ""),
    ("lexikon_treffer", "lexikon", {}, "text:gabe,Return,Down"),
    ("lexikon_nichts", "lexikon", {}, "text:qqq,Return"),
    ("lexikon_rueckfall", "lexikon", {}, "text:nur,Return"),
    ("lexikon_artikel", "lexikon", {}, "text:gabe,Return,Down,Return"),
    ("lexikon_artikel_teil2", "lexikon", {}, "text:gabe,Return,Down,Return,Right"),
    ("lexikon_inhalt", "lexikon", {}, "text:gabe,Return,Down,Return,i,Down"),
    ("lexikon_spicker", "lexikon", {}, "Ctrl+Space,text:o"),
    ("claude_spicker", "claude", {}, "Ctrl+Space,text:sghl"),
    ("post_neu_spicker", "post", {}, "n,text:a@b.example,Return,Return,Ctrl+Space,text:sghl"),
    ("nachrichten", "nachrichten", {}, ""),
    ("nachrichten_chat", "nachrichten", {}, "Return"),
    ("nachrichten_spicker", "nachrichten", {}, "Return,Ctrl+Space,text:sghl"),
    ("nachrichten_umschrift", "nachrichten", {}, "Return,text:delam barat tang shode"),
    ("nachrichten_suche", "nachrichten", {}, "text:a"),
    ("post_suche", "post", {}, "Ctrl+F,text:noten,Return"),
    ("post_waehlen", "post", {}, "X,Down,X"),
    ("post_alle", "post", {}, "Ctrl+F,text:noten,Return,Return,Shift+A,text:Ja"),
    ("post_weiter", "post", {}, "Ctrl+F,text:noten,Return,Return,W"),
    ("claude_archiv", "claude", {}, "Ctrl+F"),
    ("kalender_suche", "kalender", {}, "S,text:chor,Return"),
    ("finger_claude", "claude", {"finger": 500}, ""),
    ("finger_nachrichten", "nachrichten", {"finger": 500}, "Return"),
    ("finger_post_neu", "post", {"finger": 500}, "N"),
    ("finger_kalender_neu", "kalender", {"finger": 500}, "n"),
    ("pdf", "pdf", {}, "Return,Down"),
    ("pdf_hinweis", "pdf", {}, "Tab,Return"),
    ("finger_fachtexte", "fachtexte", {"finger": 0}, ""),
    ("finger_lexikon", "lexikon", {"finger": 500}, ""),
    ("nachrichten_leer", "nachrichten", {"fall": "leer"}, ""),
    ("nachrichten_nicht_eingerichtet", "nachrichten", {"fall": "einrichten", "vorrat": False}, ""),
    ("tippen", "tippen", {}, ""),
    ("tippen_lektionen", "tippen", {"tippen": {"de": {"lektion": 6, "weit": 6, "z": {}}, "fa": {"lektion": 2, "weit": 2, "z": {}}}}, "Tab"),
    ("anki", "anki", {}, ""),
    ("anki_karte", "anki", {}, "Return"),
    ("anki_karte_offen", "anki", {}, "Return,Space"),
    ("anki_karte2_offen", "anki", {}, "Return,Space,3,Space"),
    ("anki_karte5_offen", "anki", {}, "Return,Space,3,Space,3,Space,3,Space,3,Space"),
    ("anki_formel_offen", "anki", {}, "Return,Space,3,Space,3,Space,3,Space,3,Space,3,Space"),
    ("anki_verdeckt", "anki", {}, "Return,Space,3,Space,3,Space,3,Space,3,Space,3,Space,3"),
    ("anki_verdeckt_offen", "anki", {}, "Return,Space,3,Space,3,Space,3,Space,3,Space,3,Space,3,Space"),
    ("anki_reich_offen", "anki", {}, "Return,Space,3,Space,3,Space,3,Space,3,Space,3,Space,3,Space,3,Space"),
    ("anki_fertig", "anki", {}, "Down,Down,Down,Return"),
    ("anki_leer", "anki", {"fall": "leer"}, ""),
    ("anki_ohne_netz", "anki", {"netz": False}, "Return,Space"),
    ("anki_nicht_eingerichtet", "anki", {"fall": "einrichten"}, ""),
]


def zeige(name, seite, lage, tasten, hoch, ziel):
    lage = dict(lage)
    finger = lage.pop("finger", None)       # ohne Type Folio; Zahl: Höhe der Bildschirmtastatur
    attrappe.setze(**dict({"fall": "normal", "netz": True, "vorrat": True, "claude": "normal"}, **lage))
    f = Fenster(seite, 1404 if hoch else 1872, 1872 if hoch else 1404)
    if finger is not None:
        f.folio.setProperty("typeFolio", False)
        f.folio.setProperty("tastatur", finger)
    for t in tasten.split(","):
        if t.startswith("@"):
            # Symbolknopf der Titelzeile über die Seite auslösen (Fingertipp)
            if t == "@dok": f.seite().waehleDokument()
            warte(300)
        elif t:
            f.taste(t)
    warte(350)
    f.bild(ziel)
    f.zu()


def alle(nur=None):
    os.makedirs(os.path.join(HIER, "bilder"), exist_ok=True)
    for name, seite, lage, tasten in ZUSTAENDE:
        if nur and not any(n in name for n in nur):
            continue
        for hoch in (False, True):
            ziel = os.path.join(HIER, "bilder", f"{name}_{'hoch' if hoch else 'quer'}.png")
            zeige(name, seite, lage, tasten, hoch, ziel)
            print(ziel)


def haupt():
    app = QGuiApplication(sys.argv[:1])
    QNetworkProxy.setApplicationProxy(QNetworkProxy(QNetworkProxy.NoProxy))
    qInstallMessageHandler(meldung)
    QResource.registerResource(os.path.join(HIER, "ark.rcc"))
    for f in sorted(glob.glob(os.path.join(HIER, "schriften", "*.ttf"))):
        QFontDatabase.addApplicationFont(f)
    attrappe.starte()
    a = sys.argv[1:]
    if not a:
        print(__doc__); return 2
    if a[0] == "alle":
        alle(a[1:])
    elif a[0] == "pruefen":
        import pruefen
        return pruefen.laufe(Fenster, attrappe, warte, MELDUNGEN, a[1] if len(a) > 1 else "")
    else:
        seite = a[0]
        hoch = "--hoch" in a
        zahlen = [int(x) for x in a[1:] if x.isdigit()]
        lage = {}
        tasten = ""
        for i, x in enumerate(a):
            if x == "--fall": lage["fall"] = a[i + 1]
            if x == "--claude": lage["claude"] = a[i + 1]
            if x == "--ohne-netz": lage["netz"] = False
            if x == "--ohne-vorrat": lage["vorrat"] = False
            if x == "--tasten": tasten = a[i + 1]
        attrappe.setze(**dict({"fall": "normal", "netz": True, "vorrat": True, "claude": "normal"}, **lage))
        b, h = (zahlen + [0, 0])[:2] if len(zahlen) >= 2 else ((1404, 1872) if hoch else (1872, 1404))
        f = Fenster(seite, b, h)
        f.tasten(tasten)
        f.bild(os.path.join(HIER, f"bild_{seite}.png"))
        print(os.path.join(HIER, f"bild_{seite}.png"))
    if MELDUNGEN:
        print(f"{len(MELDUNGEN)} Meldungen von QML", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(haupt())
