"""Tastatur- und Fingerbedienung der Seiten, aufgerufen über: python3 zeigen.py pruefen"""
import datetime

FEHLER = []
ZAHL = [0]


def gleich(was, ist, soll):
    ZAHL[0] += 1
    if ist != soll:
        FEHLER.append(f"{was}: ist {ist!r}, soll {soll!r}")
        print("  FEHLER", was, "ist", repr(ist), "soll", repr(soll))


def QTestHalt(f, x, y):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    QTest.mousePress(f.v, Qt.LeftButton, Qt.NoModifier, QPoint(x, y)); QTest.qWait(1000)
    QTest.mouseRelease(f.v, Qt.LeftButton, Qt.NoModifier, QPoint(x, y)); QTest.qWait(200)


def wahr(was, ist):
    gleich(was, bool(ist), True)


def laufe(Fenster, attrappe, warte, meldungen, teil=""):
    """teil: "quer", "hoch", "rest" oder "tippen"; leer = alles"""
    schluss = lambda: (gleich("Meldungen von QML", meldungen, []), print(f"{ZAHL[0]} Prüfungen, {len(FEHLER)} Fehler"), [print(" ", x) for x in FEHLER], 1 if FEHLER else 0)[-1]
    normal = dict(fall="normal", netz=True, vorrat=True, claude="normal")
    auftraege = lambda pfad: [a for a in attrappe.AUFTRAEGE if a[0] == pfad]
    if teil == "tippen":
        tippen(Fenster, attrappe, warte, normal, auftraege)
        gleich("Meldungen von QML", meldungen, [])
        print(f"{ZAHL[0]} Prüfungen, {len(FEHLER)} Fehler")
        return 1 if FEHLER else 0
    if teil == "chat":
        chat(Fenster, attrappe, warte, normal, auftraege)
        return schluss()
    if teil == "nachschlag":
        nachschlagen(Fenster, attrappe, warte, normal, auftraege)
        return schluss()
    heute = datetime.date.today()
    montag = heute - datetime.timedelta(days=heute.weekday())

    for hoch in {"": (False, True), "quer": (False,), "hoch": (True,)}.get(teil, ()):
        b, h = (1404, 1872) if hoch else (1872, 1404)
        lage = "hoch" if hoch else "quer"

        print("Kalender", lage)
        attrappe.setze(**normal)
        f = Fenster("kalender", b, h); k = f.seite(); z = f.v.rootObject()
        gleich("Woche", k.property("montag").toString("yyyy-MM-dd"), montag.isoformat())
        wahr("Vorrat vor live gefragt", attrappe.ANFRAGEN and attrappe.ANFRAGEN[0].startswith("/vorrat/kalender"))
        f.tasten("Right"); gleich("Rechts: nächste Woche", k.property("montag").toString("yyyy-MM-dd"), (montag + datetime.timedelta(days=7)).isoformat())
        f.tasten("Left"); gleich("Links: zurück", k.property("montag").toString("yyyy-MM-dd"), montag.isoformat())
        f.tasten("Left,H"); gleich("H: heute", k.property("montag").toString("yyyy-MM-dd"), montag.isoformat())
        f.tasten("Down"); wahr("Ab: Termin gewählt", k.property("selT") >= 0 and k.property("selE") >= 0)
        f.tasten("Return"); gleich("Enter: Termin offen", k.property("ansicht"), "termin")
        f.tasten("Right,Left,Escape"); gleich("Esc: zurück zur Woche", k.property("ansicht"), "woche")
        f.tasten("N"); gleich("N: neuer Termin", k.property("ansicht"), "neu")
        f.tasten("text:Bücher zurück,Tab,Right,Tab,text:930,Tab,text:1015,Return")
        warte(500)
        a = auftraege("/z/kalender")
        gleich("Termin gesendet", len(a), 1)
        if a:
            wahr("X-Kennung", a[0][1] and len(a[0][1]) == 36)
            gleich("Titel mit Umlaut", a[0][2].get("titel"), "Bücher zurück")
            gleich("von", a[0][2].get("von", "")[11:], "09:30")
            gleich("bis", a[0][2].get("bis", "")[11:], "10:15")
            gleich("ganz", a[0][2].get("ganz"), False)
        gleich("nach dem Anlegen: Woche", k.property("ansicht"), "woche")
        f.tasten("N,text:Feiertag,Tab,Tab,Backspace,Return"); warte(400)
        a = auftraege("/z/kalender")
        wahr("ganztägig", len(a) == 2 and a[1][2].get("ganz") is True and len(a[1][2].get("von", "")) == 10)
        # mehrtägig: unter "ganztägig" zählt das Feld daneben die Tage
        f.tasten("N,text:Tagung,Tab,Tab,Backspace,Tab,Right,Right,Return"); warte(400)
        a = auftraege("/z/kalender")
        wahr("mehrtägig", len(a) == 3 and a[2][2].get("ganz") is True and
             (datetime.date.fromisoformat(a[2][2]["bis"]) - datetime.date.fromisoformat(a[2][2]["von"])).days == 2)
        f.tasten("N,Escape"); gleich("Esc im Formular", k.property("ansicht"), "woche")
        # Finger: Plus in der Titelzeile (vierter Knopf von rechts)
        f.tipp(b - 44 - 88 - 2 * 96 + 44, 114 + 60); gleich("Tipp auf Plus", k.property("ansicht"), "neu")
        f.tasten("Escape")
        f.tasten("S,text:chor,Return"); warte(400); gleich("Suche", k.property("ansicht"), "suche")
        f.tasten("Return"); warte(400); gleich("zum Termin", (k.property("ansicht"), k.property("selT")), ("woche", 0))
        wahr("Termin markiert", "Chor" in k.property("tage").toVariant()[0]["termine"][k.property("selE")]["titel"])
        f.tasten("H,M"); warte(300); m = [x for x in k.childItems() if x.metaObject().className().startswith("Monat")][0]
        gleich("M: Monat", (k.property("ansicht"), m.property("tag").toString("yyyy-MM-dd")), ("monat", heute.isoformat()))
        wahr("Termine im Monat", len(m.property("termine").toVariant()) > 0)
        f.tasten("Down,Right"); gleich("Pfeile gehen durch die Tage", m.property("tag").toString("yyyy-MM-dd"), (heute + datetime.timedelta(days=8)).isoformat())
        f.tasten("Return"); d = heute + datetime.timedelta(days=8)
        gleich("Enter: die Woche des Tages", (k.property("ansicht"), k.property("montag").toString("yyyy-MM-dd")), ("woche", (d - datetime.timedelta(days=d.weekday())).isoformat()))
        f.tasten("M,PageDown,Escape,H"); gleich("Esc: zurück zur Woche", (k.property("ansicht"), k.property("montag").toString("yyyy-MM-dd")), ("woche", montag.isoformat()))
        f.tasten("M,N"); gleich("N im Monat: neuer Termin", k.property("ansicht"), "neu"); f.tasten("Escape")
        f.tasten("S,text:chor,Return"); warte(400); f.tasten("Return"); warte(400)
        f.tasten("Escape"); warte(400)
        gleich("Esc am Treffer: zurück zur Suche", (k.property("ansicht"), k.property("gesucht"), k.property("selT")), ("suche", "chor", -1))
        f.tasten("Escape,Escape"); gleich("Esc in der Suche: erst leeren, dann Woche", (k.property("ansicht"), k.property("ausSuche")), ("woche", False))
        zu = z.property("zu"); f.tasten("Escape"); wahr("Esc oben: schliessen", z.property("zu") > zu)
        f.zu()

        print("Post", lage)
        attrappe.setze(**normal)
        f = Fenster("post", b, h); p = f.seite(); z = f.v.rootObject()
        gleich("Mails geladen", len(p.property("mails").toVariant()), 9)
        f.tasten("Down"); gleich("Ab", p.property("sel"), 1)
        f.tasten("Right"); gleich("Rechts: Seite 2", p.property("seite"), 2)
        f.tasten("Left"); gleich("Links: Seite 1", (p.property("seite"), p.property("sel")), (1, 0))
        f.tasten("Up"); gleich("Auf am Anfang bleibt", (p.property("seite"), p.property("sel")), (1, 0))
        f.tasten("Return"); gleich("Enter: Mail", p.property("ansicht"), "mail"); warte(300)
        gleich("gelesen gemeldet", len(auftraege("/z/post/gelesen")), 1)
        f.tasten("A"); gleich("A: Antwort", p.property("ansicht"), "antwort")
        f.tasten("text:Danke schön,Return,text:Gruß,Ctrl+Return"); warte(400)
        a = auftraege("/post/senden")
        gleich("Antwort gesendet", len(a), 1)
        if a: gleich("Antworttext", a[0][2].get("text"), "Danke schön\nGruß")
        gleich("nach dem Senden: Mail", p.property("ansicht"), "mail")
        f.tasten("A,text:Entwurf,Escape"); gleich("Esc in der Antwort", p.property("ansicht"), "mail")
        gleich("kein zweiter Versand", len(auftraege("/post/senden")), 1)
        f.tasten("A,Ctrl+D"); warte(300); f.tasten("text:fahnen,Return,Ctrl+Return,Ctrl+Return"); warte(400)
        a = auftraege("/post/senden")
        gleich("Antwort mit PDF, Entwurf noch da", (a[-1][2].get("id"), a[-1][2].get("text"), a[-1][2].get("anhaenge")), ("m1", "Entwurf", [{"id": "p1", "art": "pdf"}]))
        f.tasten("L"); gleich("L: Ablegen", p.property("ansicht"), "ablegen")
        f.tasten("Right,Return"); warte(400)
        a = auftraege("/ablegen")
        gleich("abgelegt", len(a), 1)
        if a: gleich("Ziel", (a[0][2].get("ziel"), a[0][2].get("anhang")), ("fachtexte", 1))
        gleich("nach dem Ablegen: Mail", p.property("ansicht"), "mail")
        f.tasten("L,Escape"); gleich("Esc im Ablegen", p.property("ansicht"), "mail")
        f.tasten("Escape"); gleich("Esc: Liste", p.property("ansicht"), "liste")
        f.tasten("Down,Down,Return,Right"); gleich("lange Mail", p.property("ansicht"), "mail")
        f.tasten("Escape")
        erste = p.property("mails").toVariant()[p.property("sel")]["id"]
        f.tasten("Backspace"); warte(400); gleich("Rücktaste löscht in der Liste nicht", len(auftraege("/z/post/verschieben")), 0)
        f.tasten("D"); warte(400)
        a = auftraege("/z/post/verschieben")
        gleich("D: Papierkorb", [x[2] for x in a], [{"ids": [erste], "ziel": "papierkorb"}])
        wahr("aus der Liste verschwunden", erste not in [m["id"] for m in p.property("mails").toVariant()])
        f.tasten("Return"); warte(300); f.tasten("Backspace"); gleich("Rücktaste in der Mail: zurück", (p.property("ansicht"), len(auftraege("/z/post/verschieben"))), ("liste", 1))
        f.tasten("Return"); warte(300); f.tasten("Delete"); warte(400)
        gleich("in der Mail gelöscht: Liste", (p.property("ansicht"), len(auftraege("/z/post/verschieben"))), ("liste", 2))
        n = len(auftraege("/post/senden"))
        f.tasten("N"); warte(400); gleich("N: neue Mail", p.property("ansicht"), "neu")
        f.tasten("Ctrl+Return"); warte(200); gleich("ohne Empfänger geht nichts", len(auftraege("/post/senden")), n)
        f.tasten("text:unsinn,Return,text:x,Ctrl+Return"); warte(200); gleich("falsche Adresse geht nicht", len(auftraege("/post/senden")), n)
        f.tasten("Escape,N"); warte(300); f.tasten("Up,Up,Backspace,Backspace,Backspace,Backspace,Backspace,Backspace")
        f.tasten("text:uni,Down,Return,text:Jon,Return,text:neu@fern.example,Return"); warte(200)
        f.tasten("Ctrl+D"); warte(400)
        f.tasten("Return,Right,Down,Down,Return,text:hand,Return,Ctrl+Return"); warte(200)
        f.tasten("text:Anbei zwei Texte.,Escape"); gleich("Esc: Liste", p.property("ansicht"), "liste")
        f.tasten("N"); warte(300); f.tasten("Ctrl+Return"); warte(500)
        a = auftraege("/post/senden")
        gleich("neue Mail gesendet", len(a), n + 1)
        if len(a) > n:
            d = a[-1][2]
            gleich("Empfänger", d.get("an"), "sekretariat@uni.example, jonas@chor.example, neu@fern.example")
            gleich("Text und Betreff", (d.get("text"), d.get("betreff")), ("Anbei zwei Texte.", "x"))
            gleich("Anhänge gemischt", d.get("anhaenge"), [{"id": "d0", "art": "docx"}, {"id": "d2", "art": "pdf"}, {"id": "p2", "art": "pdf"}])
        gleich("danach: Liste", (p.property("ansicht"), p.property("versand")), ("liste", "ok"))
        f.tasten("N"); warte(300); f.tasten("text:kaputt@x.example,Return,Return,text:y,Ctrl+Return"); warte(400)
        gleich("abgelehnt: Entwurf bleibt offen", p.property("ansicht"), "neu"); f.tasten("Escape")
        f.tasten("P"); warte(400); gleich("P: Papierkorb", (p.property("ordner"), len(p.property("mails").toVariant())), ("papierkorb", 3))
        f.tasten("D"); warte(400); gleich("zurückholen", auftraege("/z/post/verschieben")[-1][2]["ziel"], "zurueck")
        f.tasten("Escape"); warte(300); gleich("Esc: Eingang", p.property("ordner"), "eingang")
        f.tasten("G"); warte(300); gleich("G: Gesendet", p.property("ordner"), "gesendet")
        f.tipp(100, 114 + 60); warte(300); gleich("Tipp auf Eingang", p.property("ordner"), "eingang")
        f.tipp(500, 114 + 60); warte(300); gleich("Tipp auf Papierkorb", p.property("ordner"), "papierkorb")
        f.tipp(100, 114 + 60); warte(300)
        n = len(auftraege("/z/post/verschieben"))
        zeile = lambda i: (400, 114 + 120 + 122 * i + 60)
        QTestHalt(f, *zeile(0)); wahr("lange gedrückt: markiert", p.property("waehlt") and p.property("zahl") == 1)
        f.tipp(*zeile(1)); gleich("zweite dazu", p.property("zahl"), 2)
        ids = [m["id"] for m in p.property("mails").toVariant()[:2]]
        f.tasten("Delete"); warte(500); a = auftraege("/z/post/verschieben")
        gleich("beide gelöscht", (len(a), sorted(a[-1][2]["ids"]), p.property("waehlt")), (n + 1, sorted(ids), False))
        f.tasten("Ctrl+F,text:noten,Return"); warte(500); gleich("Suche", [m["id"] for m in p.property("mails").toVariant()], ["m8"])
        f.tasten("Return"); warte(300); gleich("Treffer offen", (p.property("ansicht"), p.property("offen")), ("mail", "m8"))
        f.tasten("Escape"); gleich("zurück zu den Treffern", (p.property("ansicht"), p.property("suche")), ("liste", "noten"))
        f.tasten("Escape"); warte(400); wahr("Esc: ganze Liste", p.property("suche") == "" and len(p.property("mails").toVariant()) > 3)
        i = [m["id"] for m in p.property("mails").toVariant()].index("m8"); p.setProperty("sel", i); f.tasten("Return"); warte(400)
        f.tasten("Shift+A"); gleich("allen antworten", p.property("ansicht"), "alle"); f.tasten("text:Ja,Ctrl+Return"); warte(400)
        d = auftraege("/post/senden")[-1][2]; gleich("geht an alle", (d.get("id"), d.get("alle")), ("m8", True))
        f.tasten("W"); warte(300); gleich("weiterleiten", p.property("ansicht"), "weiter"); f.tasten("text:jon,Return,Ctrl+Return"); warte(400)
        d = auftraege("/post/senden")[-1][2]; gleich("weitergeleitet", (d.get("weiter"), d.get("mit"), d.get("an"), d["betreff"][:4], d.get("id")), ("m8", [1, 2], "jonas@chor.example", "Fwd:", None))
        f.tasten("A,text:Unsinn"); knopf = f.v.rootObject(); f.tipp(b - 32 + 20 - 88 - 4 * 96 + 44, 114 + 60); warte(200)
        gleich("Entwurf gelöscht", p.property("ansicht"), "liste"); wahr("und zurückzuholen", p.property("verworfen") is not None)
        f.tipp(200, h - 32); warte(300); gleich("zurückgeholt", p.property("ansicht"), "antwort"); f.tasten("Escape,Escape")
        zu = z.property("zu"); f.tasten("Escape"); wahr("Esc oben: schliessen", z.property("zu") > zu)
        f.zu()

        print("Claude", lage)
        attrappe.setze(**normal)
        f = Fenster("claude", b, h); c = f.seite(); z = f.v.rootObject()
        gleich("Verlauf", len(c.property("verlauf").toVariant()), 3)
        f.tasten("text:Stimmt das für Tehran تهران?,Shift+Return,text:Zweite Zeile,Return")
        a = auftraege("/claude/frage")
        gleich("Frage gesendet", len(a), 1)
        if a:
            gleich("Fragetext", a[0][2].get("text"), "Stimmt das für Tehran تهران?\nZweite Zeile")
            gleich("ohne Dokument", a[0][2].get("dokument"), None)
        wahr("denkt", c.property("denkt"))
        n = len(attrappe.ANFRAGEN); warte(4500)
        wahr("fragt alle 2 s nach", len(attrappe.ANFRAGEN) > n)
        wahr("Antwort da", not c.property("denkt") and len(c.property("verlauf").toVariant()) == 5)
        n = len(attrappe.ANFRAGEN); warte(2500); gleich("danach Ruhe", len(attrappe.ANFRAGEN), n)
        f.tasten("Tab"); gleich("Tab: Änderung", c.property("fokus"), "aenderung")
        f.tasten("Right,Left,Return"); warte(400)
        a = auftraege("/claude/uebernehmen")
        gleich("übernommen", (len(a), a[0][2].get("aenderung") if a else None), (1, "a1"))
        gleich("Fokus wieder im Feld", c.property("fokus"), "eingabe")
        f.tasten("Ctrl+F"); warte(300); gleich("frühere Gespräche", (c.property("ansicht"), len(c.property("fruehere").toVariant())), ("archiv", 3))
        f.tasten("text:kapitel"); warte(1000); gleich("Suche im Archiv", len(c.property("fruehere").toVariant()), 1)
        f.tasten("Return"); warte(400); gleich("geöffnet", (c.property("ansicht"), auftraege("/z/claude/oeffnen")[-1][2]["id"][:10]), ("gespraech", "2026-12-20"))
        f.tasten("Ctrl+F"); warte(300); f.tasten("Delete"); warte(300); wahr("weggelegt", c.property("weggelegt").toVariant())
        f.tasten("Delete"); warte(300); gleich("und zurück", [a[2]["zurueck"] for a in auftraege("/z/claude/weglegen")], [False, True]); f.tasten("Escape")
        c.waehleDokument(); warte(300); gleich("Auswahl des Textes", c.property("ansicht"), "dokumente")
        f.tasten("Down,Return"); gleich("Text gewählt", c.property("dokument").toVariant().get("id"), "d0")
        f.tasten("text:Und jetzt?,Return"); warte(300)
        a = auftraege("/claude/frage")
        wahr("Frage mit Dokument", len(a) == 2 and a[1][2].get("dokument") == "d0")
        warte(3500)
        zu = z.property("zu"); f.tasten("Escape"); wahr("Esc oben: schliessen", z.property("zu") > zu)
        f.zu()

        print("Anki", lage)
        attrappe.setze(**normal)
        f = Fenster("anki", b, h); an = f.seite(); z = f.v.rootObject()
        gleich("Stapel", len(an.property("stapel").toVariant()), 4)
        zeilen = lambda: len(an.property("reihen").toVariant())
        f.tasten("Down,Left"); gleich("Links: zum Oberstapel", (an.property("sel"), zeilen()), (0, 4))
        f.tasten("Left"); gleich("Links klappt ein", (zeilen(), auftraege("/z/anki/klappen")[-1][2]), (3, {"stapel": 1, "zu": True}))
        f.tasten("Right"); gleich("Rechts klappt aus", (zeilen(), an.property("ansicht")), (4, "stapel"))
        f.tasten("Down,Up,Return"); gleich("Enter: Karten", an.property("ansicht"), "karte")
        gleich("Karten im Vorrat", len(an.property("karten").toVariant()), 8)
        f.tasten("3"); gleich("verdeckt keine Bewertung", len(auftraege("/z/anki/antwort")), 0)
        f.tasten("Space"); wahr("Leertaste deckt auf", an.property("offen"))
        attrappe.LAGE["netz"] = False                       # nächste Karte ohne Netz
        f.taste("3")
        gleich("nächste Karte sofort", (an.property("nr"), an.property("offen")), (1, False))
        warte(300)
        a = auftraege("/z/anki/antwort")
        gleich("Bewertung", (len(a), a[0][2].get("note") if a else 0, a[0][2].get("karte") if a else 0), (1, 3, 1))
        f.tasten("Space,1,Space,4"); gleich("1 und 4", [x[2].get("note") for x in auftraege("/z/anki/antwort")], [3, 1, 4])
        attrappe.LAGE["netz"] = True
        f.tasten("Z"); gleich("Z nimmt zurück", (an.property("nr"), len(auftraege("/z/anki/zurueck"))), (2, 1))
        f.tasten("text:-"); f.tasten("text:@"); warte(700)       # ein Doppeltipp trifft nur eine Karte
        gleich("Doppeltipp legt eine Karte weg", an.property("nr"), 3)
        f.tasten("text:@"); warte(200)
        gleich("zurückgestellt und ausgesetzt", (an.property("nr"), [(x[2]["karte"], x[2]["art"]) for x in auftraege("/z/anki/weglegen")]),
               (4, [(3, "zurueckstellen"), (4, "aussetzen")]))
        f.tasten("Z"); gleich("Z holt sie wieder", an.property("nr"), 3)
        f.tasten("Space,3,Space,3,Space"); warte(300)
        if b > h:
            wahr("hohe Karte: die Antwort steht im Bild", an.property("ueberhang") > 0 and an.property("schub") > 0)
            f.tasten("Up,Up"); gleich("nach oben", an.property("schub"), 0)
        f.tasten("3,Space"); warte(200); gleich("Bild ersetzt die Frage", an.property("ueberhang"), 0)
        f.tasten("Escape"); gleich("Esc: Stapel", an.property("ansicht"), "stapel")
        zu = z.property("zu"); f.tasten("Escape"); wahr("Esc oben: schliessen", z.property("zu") > zu)
        f.zu()

    if teil in ("quer", "hoch"): return schluss()
    print("Fachtexte")
    attrappe.setze(**normal)
    f = Fenster("fachtexte"); t = f.seite(); z = f.v.rootObject()
    zahl = lambda: len(t.property("treffer").toVariant())
    gleich("alle Texte", zahl(), 25)
    f.tasten("Down"); gleich("Ab", t.property("sel"), 1)
    f.tasten("Right"); wahr("blättert", t.property("seite") == 1)
    f.tasten("text:blood w"); gleich("Tippen sucht", zahl(), 1)
    f.tasten("Return"); warte(400)
    gleich("geladen", [a[2]["id"] for a in auftraege("/fachtexte/laden")], ["t1"])
    f.tasten("Return"); warte(300); gleich("nicht doppelt", len(auftraege("/fachtexte/laden")), 1)
    f.tasten("Escape"); gleich("Esc leert die Suche", zahl(), 25)
    f.tipp(400, 114 + 120 + 44); f.tasten("text:muster"); gleich("Suche mit dem Finger", zahl(), 22)
    f.tipp(1872 - 32 - 68 - 44, 114 + 120 + 44); gleich("Kreuz leert", zahl(), 25)
    f.tasten("Down,Down,Return"); warte(400); gleich("Fehler steht da", t.property("satz"), "Diesen Text gibt es nicht mehr.")
    zu = z.property("zu"); f.tasten("Escape"); wahr("Esc: schliessen", z.property("zu") > zu)
    f.zu()

    print("Lexikon")
    for b, h in ((1872, 1404), (1404, 1872)):
        attrappe.setze(**normal)
        f = Fenster("lexikon", b, h); x = f.seite(); z = f.v.rootObject()
        zahl = lambda: len(x.property("treffer").toVariant())
        gleich("zuletzt gelesen", zahl(), 1)
        f.tasten("text:gabe"); gleich("sucht nicht beim Tippen", zahl(), 1)
        f.tasten("Return"); warte(300); gleich("Treffer", (zahl(), x.property("ansicht")), (3, "suche"))
        f.tasten("Down,Return"); warte(300); gleich("Artikel offen", x.property("ansicht"), "artikel")
        teile = len(x.property("teile").toVariant()); wahr("langes Kapitel in Stücken", teile > 4)
        for _ in range(60): f.taste("Right")
        gleich("bis ans Ende geblättert", x.property("teil"), teile - 1)
        for _ in range(60): f.taste("Left")
        gleich("und zurück", x.property("teil"), 0)
        f.tasten("i,Down,Down,Return"); t = x.property("teile").toVariant()[x.property("teil")]
        gleich("Sprung ins Kapitel", (x.property("ansicht"), t["titel"][:2]), ("artikel", "2."))
        f.tasten("Backspace"); gleich("zurück zur Suche", (x.property("ansicht"), zahl()), ("suche", 3))
        f.tasten("Down,Return"); warte(300); gleich("Fehler steht da", (x.property("ansicht"), x.property("satz")), ("suche", "Die Quelle ist gerade nicht erreichbar."))
        f.tasten("Up,Return"); warte(300); f.tasten("c"); warte(400)
        gleich("zu Claude", f.folio.property("seite"), "claude")
        f.tasten("text:Was heisst das?,Return"); warte(300)
        a = auftraege("/claude/frage"); gleich("Artikel geht mit", a and a[0][2]["dokument"], "lexikon:sep:gifts")
        f.folio.setProperty("seite", "lexikon"); warte(300); gleich("Artikel noch offen", x.property("ansicht"), "artikel")
        f.tasten("Ctrl+W,Ctrl+W"); warte(200); gleich("Strg+W leert die Suche", zahl(), 1)
        zu = z.property("zu"); f.tasten("Ctrl+W"); wahr("und schließt", z.property("zu") > zu)
        f.tasten("text:viele,Return"); warte(300); f.tasten("PageDown"); wahr("blättert", x.property("seite") == 1)
        f.zu()

    print("Zusammenspiel")
    attrappe.setze(**normal)
    f = Fenster("claude"); c = f.seite(); warte(300)
    f.tasten("Tab"); aend = c.property("fokus")
    f.folio.setProperty("seite", "lexikon"); warte(300); x = f.seite()
    f.tasten("text:gabe,Return"); warte(300); f.tasten("Down,Return"); warte(300); f.tasten("c"); warte(400)
    f.tasten("text:Wozu?,Return"); warte(300)
    gleich("nach dem Lexikon gilt Enter der Frage", (aend, len(auftraege("/claude/uebernehmen")), len(auftraege("/claude/frage"))), ("aenderung", 0, 1))
    f.tasten("Escape"); warte(200); gleich("Esc: zurück zum Artikel", (f.folio.property("seite"), x.property("ansicht")), ("lexikon", "artikel"))
    f.folio.setProperty("seite", "claude"); warte(300)
    c.setProperty("denkt", False); c.leere(); warte(400); f.tasten("text:Anderes?,Return"); warte(300)
    gleich("neues Gespräch ohne den Artikel", auftraege("/claude/frage")[-1][2]["dokument"], None)
    zu = f.v.rootObject().property("zu"); f.tasten("Escape"); wahr("Esc danach: schließt", f.v.rootObject().property("zu") > zu)
    f.zu()

    attrappe.setze(**dict(normal, zaeh=1.5))
    f = Fenster("lexikon"); x = f.seite(); warte(1800)
    f.tasten("text:gabe,Return"); warte(1800); f.tasten("Down,Return"); warte(200)
    f.folio.setProperty("aktiv", False); warte(200); f.folio.setProperty("aktiv", True); warte(2000)
    gleich("Seitenleiste während des Ladens: Artikel kommt trotzdem", x.property("ansicht"), "artikel")
    f.folio.setProperty("seite", "post"); warte(1900); p = f.seite()
    f.tasten("Return"); warte(200); f.folio.setProperty("aktiv", False); warte(200); f.folio.setProperty("aktiv", True); warte(3500)
    wahr("ebenso die Mail", p.property("mail") is not None and p.property("mailLage") == "")
    f.zu()

    attrappe.setze(**dict(normal, zaeh=0, langsam=1))
    f = Fenster("post"); p = f.seite(); warte(300)
    f.tasten("N"); warte(400); f.tasten("text:a@b.example,Return,Return,text:x,Ctrl+Return,Escape"); warte(200)
    gleich("Esc während des Sendens: bleibt offen", p.property("ansicht"), "neu"); warte(1300)
    gleich("dann gesendet, einmal", (p.property("ansicht"), len(auftraege("/post/senden"))), ("liste", 1))
    attrappe.setze(langsam=0, absagen=[{"pfad": "post/neu", "kennung": "k1", "satz": "zu groß", "entwurf": {"an": "a@b.example", "betreff": "B", "text": "T", "anhaenge": []}}])
    f.tasten("R"); warte(400); f.tasten("N"); warte(400); f.tasten("Ctrl+Return"); warte(500)
    a = auftraege("/post/senden"); gleich("abgelehnte Mail kommt als Entwurf zurück", a and (a[0][2]["an"], a[0][2]["text"]), ("a@b.example", "T"))
    gleich("und ist danach erledigt", len(auftraege("/abgelehnt/weg")), 1)
    f.zu()

    attrappe.setze(**normal)
    f = Fenster("pdf"); p = f.seite(); z = f.v.rootObject(); warte(300)
    zahl = lambda: len(p.property("treffer").toVariant())
    gleich("nur Texte", zahl(), len([d for d in attrappe.MIT_PDF if d["art"] == "text"]))
    f.tasten("Return"); warte(500)
    gleich("gesetzt", [(a[2]["id"], a[2]["stil"]) for a in auftraege("/satz")], [(attrappe.DOKUMENTE[0]["id"], "aufsatz")])
    f.tasten("Return"); warte(300); gleich("nicht doppelt", len(auftraege("/satz")), 1)
    f.tasten("Tab,Return"); warte(500); gleich("anderer Stil", auftraege("/satz")[-1][2]["stil"], "brief")
    gleich("Hinweis steht da", p.property("satz"), "Fußnote ohne Gegenstück: 3")
    f.tasten("Down,Return"); warte(500); gleich("Fehler steht da", p.property("satz"), "„" + attrappe.DOKUMENTE[1]["name"] + "“ ist leer.")
    f.tasten("Backtab"); gleich("zurück zum ersten Stil", p.property("gewaehlt"), "aufsatz")
    alle = zahl(); f.tasten("text:xyzxyz"); gleich("Tippen sucht", zahl(), 0); f.tasten("Escape"); gleich("Esc leert die Suche", zahl(), alle)
    zu = z.property("zu"); f.tasten("Escape"); wahr("Esc: schliessen", z.property("zu") > zu)
    f.zu()

    attrappe.setze(**dict(normal, absagen=[]))
    f = Fenster("kalender"); k = f.seite(); warte(300)
    f.tasten("N,text:Zahnarzt,Escape,N"); warte(200); f.tasten("Return"); warte(400)
    a = auftraege("/z/kalender"); gleich("Termin überlebt Esc", a and a[0][2]["titel"], "Zahnarzt")
    f.zu()

    print("Persisch und Nachrichten")
    attrappe.setze(**normal)
    from PySide6.QtCore import QObject as Q
    print("Ohne Type Folio")
    for name, taste in (("claude", ""), ("lexikon", ""), ("fachtexte", ""), ("nachrichten", "Return"), ("post", "N"), ("kalender", "n")):
        f = Fenster(name); f.folio.setProperty("typeFolio", False); blenden = []
        stil = f.folio.findChild(Q, "stil"); stil.blende.connect(lambda auf, l=blenden: l.append(auf))
        if taste: f.tasten(taste)
        warte(300); f.tipp(1872 - 12 - 44, 114 + 60); warte(200)
        fokus = f.v.activeFocusItem()
        gleich(name + ": Knopf blendet ein, Feld hat den Fokus", (blenden, fokus is not None and fokus.property("cursorPosition") is not None), ([True], True))
        f.folio.setProperty("tastatur", 500); warte(200); f.tipp(1872 - 12 - 44, 114 + 60); warte(200); gleich(name + ": und aus", blenden, [True, False])
        f.zu()

    attrappe.setze(**normal)
    f = Fenster("nachrichten"); x = f.seite(); warte(400); ps = f.folio.findChild(Q, "persisch")
    gleich("ohne Archiv", len(x.property("chats").toVariant()), 4)
    f.tasten("Return"); warte(500)
    gleich("Chat offen", (x.property("ansicht"), x.property("name")), ("chat", "Narges"))
    gleich("gelesen gemeldet, einmal", [a[2]["nachricht"] for a in auftraege("/z/nachrichten/gelesen")], ["$6"])
    f.tasten("Ctrl+Space,text:sghl"); text = lambda: x.property("entwurf")
    gleich("persische Belegung", (text(), ps.property("spicker")), ("سلام", True))
    f.tasten("Shift+Space"); gleich("Halbabstand", text(), "سلام\u200c")
    f.tasten("Ctrl+K"); gleich("Spicker weg, Belegung bleibt", (ps.property("spicker"), ps.property("an")), (False, True))
    f.tasten("Ctrl+Space,Return"); warte(700)
    gleich("gesendet", [a[2]["text"] for a in auftraege("/z/nachrichten/senden")], ["سلام\u200c"]); gleich("Feld leer", text(), "")
    f.tasten("text:delam barat tang shode,Ctrl+P"); warte(700); gleich("Umschrift gewandelt", text(), "دلم برات تنگ شده")
    f.tasten("Ctrl+P"); gleich("und zurück", text(), "delam barat tang shode")
    f.tasten("Shift+Return,text:fehler,Ctrl+P"); warte(500); gleich("Fehler lässt den Text", (text(), ps.property("satz")), ("delam barat tang shode\nfehler", "Claude ist gerade nicht erreichbar."))
    f.tasten("Ctrl+W"); warte(200); gleich("zur Liste", x.property("ansicht"), "liste")
    f.tasten("Down,Return"); warte(400); gleich("anderer Chat, leeres Feld", text(), "")
    f.tasten("text:kaputt,Return"); warte(500); gleich("Fehlschlag behält den Text", (x.property("lage"), text()), ("fehler", "kaputt"))
    f.tasten("Ctrl+W,Up,Return"); warte(400); gleich("Entwurf bleibt je Chat", text(), "delam barat tang shode\nfehler")
    n = len(attrappe.ANFRAGEN); attrappe.ZUSTAND["version"] += 1; warte(900)
    wahr("Neues kommt von selbst", any(a.startswith("/z/nachrichten/chat") for a in attrappe.ANFRAGEN[n:]))
    for _ in range(6): f.tasten("PageUp")
    warte(600); wahr("Älteres nachgeladen", len(x.property("verlauf").toVariant()) >= 26)
    wahr("und eine Seite davor gezeigt", x.property("ansicht") == "chat")
    f.tasten("Ctrl+W,Ctrl+W"); f.folio.setProperty("aktiv", False); warte(300); n = len(attrappe.ANFRAGEN); attrappe.ZUSTAND["version"] += 1; warte(1500)
    gleich("Ruhe, wenn nicht aktiv", len(attrappe.ANFRAGEN), n)
    f.zu()

    chat(Fenster, attrappe, warte, normal, auftraege)

    print("Ruhe, wenn nicht aktiv")
    for seite in ("kalender", "post", "claude", "anki"):
        attrappe.setze(**dict(normal, claude="denkt"))
        f = Fenster(seite, aktiv=False)
        warte(2600)
        # der Blick in die abgelegten Entwürfe geht nur an den Boten, nicht ins Netz
        gleich(f"{seite}: keine Anfrage", len([a for a in attrappe.ANFRAGEN if not a.startswith("/entwuerfe")]), 0)
        f.folio.setProperty("aktiv", True); warte(700)
        wahr(f"{seite}: fragt, sobald aktiv", len(attrappe.ANFRAGEN) > 0)
        f.folio.setProperty("aktiv", False); warte(300)
        n = len(attrappe.ANFRAGEN); warte(2600)
        gleich(f"{seite}: wieder Ruhe", len(attrappe.ANFRAGEN), n)
        f.zu()

    print("Seiten bleiben im Speicher")
    attrappe.setze(**normal)
    f = Fenster("kalender")
    for s in ("post", "claude", "anki", "lexikon", "kalender"):
        f.folio.setProperty("seite", s); warte(400)
    wahr("alle vier geladen", all(f.seite(s) is not None for s in ("kalender", "post", "claude", "anki")))
    f.folio.setProperty("seite", "post"); warte(300)
    f.tasten("Down"); gleich("Tasten gehen an die sichtbare Seite", f.seite("post").property("sel"), 1)
    f.zu()

    print("WLAN")
    attrappe.setze(**normal)
    f = Fenster("wlan"); w = f.seite()
    gleich("erstes Feld", w.property("stelle"), 2)
    f.tasten("text:4711,Return,text:falsch,Tab,Return,Tab,Space,Tab,Return"); warte(400)
    a = auftraege("/wlan/tat")
    gleich("Werte", a and a[0][2], {"id": 0, "werte": {"2": "4711", "3": "falsch", "4": "0", "5": "1"}})
    gleich("Fehler neben dem Titel", w.property("satz"), "Die Anmeldeseite antwortet nicht.")
    f.tasten("Up,Up,Up,Backspace,Return,Return"); warte(400)      # letztes Feld: über den Haken hinweg abschicken
    gleich("verbunden", w.property("lage"), "leer")
    zu = f.v.rootObject().property("zu"); f.tasten("Ctrl+W"); wahr("Strg+W schließt", f.v.rootObject().property("zu") > zu)
    f.zu()
    attrappe.setze(**dict(normal, fall="fehler"))
    f = Fenster("wlan"); gleich("nicht lesbar", f.seite().property("lage"), "fehler"); f.zu()

    tippen(Fenster, attrappe, warte, normal, auftraege)

    print("Zeitüberschreitung")
    attrappe.setze(**dict(normal, vorrat=False, langsam=3))
    f = Fenster("post", aktiv=False)
    from PySide6.QtCore import QObject
    f.folio.findChild(QObject, "netz").setProperty("frist", 1000)
    f.folio.setProperty("aktiv", True); warte(400)
    gleich("wartet noch", f.seite().property("lage"), "laden")
    warte(2200)
    gleich("nach der Frist: ohne Netz", f.seite().property("lage"), "netz")
    # Auftrag ohne Antwort und gleich noch einmal: dieselbe Kennung, damit keine Mail und kein Termin doppelt entsteht
    from PySide6.QtCore import QMetaObject, Q_ARG, Qt
    n = f.folio.findChild(QObject, "netz")
    sende = lambda daten: QMetaObject.invokeMethod(n, "sende", Qt.DirectConnection, Q_ARG("QVariant", "/z/post/antwort"), Q_ARG("QVariant", daten),
                                                   Q_ARG("QVariant", None), Q_ARG("QVariant", 500))
    sende({"id": "a", "text": "x"}); warte(2500); sende({"id": "a", "text": "x"}); sende({"id": "a", "text": "anders"}); warte(4500)
    a = auftraege("/z/post/antwort")
    wahr("Wiederholung trägt dieselbe Kennung", len(a) == 3 and a[0][1] == a[1][1] != a[2][1])
    attrappe.setze(**dict(normal, langsam=0))
    sende({"id": "a", "text": "x"}); warte(600); sende({"id": "a", "text": "x"}); warte(600)
    a = auftraege("/z/post/antwort")
    wahr("nach einer Antwort wieder neue Kennung", len(a) == 2 and a[0][1] != a[1][1])
    f.zu(); warte(3000)

    return schluss()


def chat(Fenster, attrappe, warte, normal, auftraege):
    print("Nachrichten: nur zeichnen, was sich ändert")
    attrappe.setze(**normal)
    f = Fenster("nachrichten"); x = f.seite(); warte(400)
    from PySide6.QtQuick import QQuickItem
    def kinder(e):
        for k in e.childItems():
            yield k
            yield from kinder(k)
    blasen = lambda: [k for k in kinder(x) if k.property("mid") is not None]
    rolle = lambda: [k for k in kinder(x) if k.property("ersteOben") is not None][0]
    feld = lambda: f.v.activeFocusItem()
    f.tasten("Down,Return"); warte(500)
    gleich("Gruppe: zwölf Nachrichten", len(blasen()), 12)
    gleich("Namen nur am Anfang einer Folge", [k.property("kopf") for k in blasen()], [True, True, False, False, True, True, False, False, True, True, False, False])
    gleich("Tage", [k.property("tag") for k in blasen() if k.property("tag")], ["%s., %d. %s" % (("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")[(datetime.date.today() - datetime.timedelta(days=2)).weekday()], (datetime.date.today() - datetime.timedelta(days=2)).day, ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember")[(datetime.date.today() - datetime.timedelta(days=2)).month - 1]) if (datetime.date.today() - datetime.timedelta(days=2)).year == datetime.date.today().year else blasen()[0].property("tag"), "Gestern", "Heute"])
    r = rolle(); gleich("steht am Ende", (r.property("seite"), r.property("amEnde")), (r.property("seiten") - 1, True))
    letzte = blasen()[-1]; p = letzte.mapToItem(r, 0, letzte.height())
    wahr("Neuestes direkt über dem Feld", abs(p.y() - r.height()) < 2)
    f.tasten("Ctrl+W,Up,Return"); warte(500)
    for k in blasen(): k.setProperty("marke", 1)
    n0 = len(blasen()); hoch = r.height()
    n = len(attrappe.ANFRAGEN); attrappe.ZUSTAND["version"] += 1; warte(900)
    wahr("Neues anderswo: der Chat fragt nach", any(a.startswith("/z/nachrichten/chat") for a in attrappe.ANFRAGEN[n:]))
    wahr("und fragt die Liste dahinter nicht", not any(a == "/z/nachrichten" for a in attrappe.ANFRAGEN[n:]))
    gleich("aber keine Nachricht entsteht neu", [k.property("marke") for k in blasen()], [1] * n0)
    f.tasten("text:Eine Zeile"); gleich("Tippen lässt den Verlauf stehen", (r.height(), [k.property("marke") for k in blasen()]), (hoch, [1] * n0))
    f.tasten("Shift+Return,text:zweite"); gleich("auch in der zweiten Zeile", r.height(), hoch)
    f.tasten("Shift+Return,text:dritte"); wahr("erst die dritte rückt ihn", r.height() < hoch)
    for _ in range(30): f.tasten("Backspace")
    eingang = lambda nr, text: {"id": f"$ein{nr}", "zeit": attrappe.tag(datetime.date.today()) + "T09:30", "von": "Narges", "ich": False, "art": "text", "text": text, "rtl": False}
    attrappe.ZUSTAND["gesendet"].append(eingang(1, "Bist du da?")); attrappe.ZUSTAND["version"] += 1; warte(900)
    gleich("Eine neue Nachricht: eine neue Zeile, die alten bleiben", [k.property("marke") for k in blasen()], [1] * n0 + [None])
    gleich("gelesen gemeldet", auftraege("/z/nachrichten/gelesen")[-1][2]["nachricht"], "$ein1")
    for k in blasen(): k.setProperty("marke", 2)
    n2 = len(blasen()); s2 = r.property("seiten")
    for _ in range(s2): f.tasten("PageUp")
    warte(700); gleich("Älteres kommt davor, das Übrige bleibt", [k.property("marke") for k in blasen()], [None] * 20 + [2] * n2)
    gleich("gezeigt wird die Seite davor", (r.property("seite"), r.property("amEnde")), (r.property("seiten") - s2 - (1 if s2 == 1 else 0), False))
    gleich("alles in zeitlicher Folge", [k.property("mid") for k in blasen()], [m["id"] for m in x.property("verlauf").toVariant()])
    seite = r.property("seite"); n1 = len(blasen())
    attrappe.ZUSTAND["gesendet"].append(eingang(2, "Hallo?")); attrappe.ZUSTAND["version"] += 1; warte(900)
    gleich("Zurückgeblättert: Neues wartet, die Seite bleibt", (x.property("neuesUnten"), r.property("seite"), len(blasen())), (True, seite, n1))
    wahr("und gilt nicht als gelesen", auftraege("/z/nachrichten/gelesen")[-1][2]["nachricht"] == "$ein1")
    for _ in range(r.property("seiten")): f.tasten("PageDown")
    warte(300); gleich("Am Ende kommt es", (x.property("neuesUnten"), len(blasen()), r.property("amEnde")), (False, n1 + 1, True))
    gleich("jetzt gelesen", auftraege("/z/nachrichten/gelesen")[-1][2]["nachricht"], "$ein2")
    f.tasten("text:Antwort,Return"); warte(700)
    gleich("Gesendetes steht einmal da", [k.property("m").toVariant()["text"] for k in blasen()][-2:], ["Hallo?", "Antwort"])
    attrappe.ZUSTAND["version"] += 1; warte(900); gleich("und bleibt einmal", [k.property("m").toVariant()["text"] for k in blasen()][-2:], ["Hallo?", "Antwort"])
    f.zu()


def tippen(Fenster, attrappe, warte, normal, auftraege):
    import json, os, re
    from PySide6.QtCore import QMetaObject, Q_ARG, Qt, QObject
    seiten = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "geraet", "seiten")
    # persisches Zeichen -> Taste, unabhängig von der Seite aus Belegung.js gelesen
    text = open(os.path.join(seiten, "Belegung.js"), encoding="utf-8").read().replace("HALB", '"\\u200c"')
    listen = [json.loads(x) for x in re.findall(r"\[(?:\"(?:[^\"\\]|\\.)*\"(?:, )?)+\]", text)]
    zeilen = [z for z in listen if len(z) > 5]
    taste = {}
    for i in range(0, len(zeilen), 4):
        de, deU, fa, faU = zeilen[i:i + 4]
        taste.update({f: d for d, f in list(zip(deU, faU)) + list(zip(de, fa)) if f})
    ruf = lambda t, name, *a: QMetaObject.invokeMethod(t, name, Qt.DirectConnection, *[Q_ARG("QVariant", x) for x in a])

    for hoch in (False, True):
        b, h = (1404, 1872) if hoch else (1872, 1404)
        print("Tippen", "hoch" if hoch else "quer")
        attrappe.setze(**dict(normal, netz=False, tippen={}))
        f = Fenster("tippen", b, h); t = f.seite()
        gleich("Lektion 1 ohne Netz", (t.property("sprache"), t.property("lektion"), t.property("ansicht")), ("de", 0, "ueben"))
        wahr("nur f d j k", set(t.property("vorlage")) <= set("fjdk "))
        erst = t.property("soll")
        f.taste("text:" + ("j" if erst != "j" else "f")); gleich("falsch rückt nicht vor", (t.property("pos"), t.property("falsch"), t.property("fehler")), (0, True, 1))
        f.taste("text:ü"); gleich("noch einmal falsch zählt einmal", t.property("fehler"), 1)
        f.taste("text:" + erst); gleich("richtig rückt vor", (t.property("pos"), t.property("falsch")), (1, False))
        f.tasten("Return,Backspace"); gleich("Enter und Rücktaste ohne Wirkung", (t.property("pos"), t.property("fehler")), (1, 1))
        # Die Zeichenart wechselt in Tipppausen nicht, sonst zeichnete das Display die Fläche jedes Mal neu
        art = f.folio.findChild(QObject, "schnell"); wechsel = []; art.anChanged.connect(lambda: wechsel.append(1))
        warte(1900); f.taste("text:" + t.property("soll")); gleich("Zeichenart bleibt in der Pause", (art.property("an"), wechsel), (True, []))
        t.setProperty("pos", 1)
        # Die Uhr wartet auf eine Pause
        uhr = f.v.rootObject().findChild(QObject, "uhr"); takt = uhr.findChild(QObject, "takt")
        wahr("Taste gemerkt", f.v.rootObject().property("folioTaste") > 0)
        uhr.setProperty("text", "x"); takt.setProperty("interval", 50); warte(200); gleich("Uhr wartet beim Tippen", uhr.property("text"), "x")
        f.v.rootObject().setProperty("folioTaste", 1.0); takt.setProperty("interval", 50); warte(200); wahr("Uhr geht nach der Pause", ":" in uhr.property("text"))
        f.tasten("Tab"); gleich("Tab: Lektionen", t.property("ansicht"), "lektionen"); gleich("Zeichenart aus", art.property("an"), False)
        f.tasten("Tab"); gleich("Tab: zurück an dieselbe Stelle", (t.property("ansicht"), t.property("pos")), ("ueben", 1))
        n = 0
        while t.property("ansicht") == "ueben" and n < 600:
            f.tippe(t.property("soll")); n += 1
        gleich("Runde fertig", t.property("ansicht"), "ergebnis"); warte(200)
        a = auftraege("/tippen")
        wahr("Stand gemerkt", a and a[-1][2]["de"]["weit"] == 1 and a[-1][2]["de"]["z"]["f"][2] > 5)
        f.tasten("Return"); gleich("weiter: Lektion 2", (t.property("lektion"), t.property("ansicht")), (1, "ueben"))
        # schlechte Runde: dieselbe Lektion noch einmal, ohne die Einzelzeichen
        n = 0
        while t.property("ansicht") == "ueben" and n < 900:
            if n % 3 == 0: f.tippe("%")
            else: f.tippe(t.property("soll"))
            n += 1
        gleich("nicht geschafft", t.property("ergebnis").toVariant()["geschafft"], False)
        f.bild(os.path.join(os.path.dirname(os.path.abspath(__file__)), "bilder", "tippen_ergebnis_%s.png" % ("hoch" if hoch else "quer")))
        f.tasten("Return"); gleich("noch einmal Lektion 2, nur Wörter", (t.property("lektion"), len(t.property("zeilen").toVariant())), (1, 4))
        # persisch mit den echten Tasten
        f.tasten("Tab,Right,Right"); f.tasten("Return") if t.property("selS") == "fa" else None
        gleich("persisch", (t.property("sprache"), t.property("lektion") < 11), ("fa", True))
        n = 0
        while t.property("ansicht") == "ueben" and n < 900:
            z = t.property("soll"); f.tippe(" " if z == " " else taste[z]); n += 1
        gleich("persische Runde ohne Fehler", (t.property("ansicht"), t.property("fehler")), ("ergebnis", 0))
        # alle Lektionen: Zeilen vorhanden, tippbar, nicht breiter als die Seite
        satz = f.folio.findChild(QObject, "satz"); eng = []; leer = []; fremd = set()
        for s, anzahl in (("de", 17), ("fa", 19)):
            for l in range(anzahl + 1):
                for mal in range(3):
                    ruf(t, "beginne", s, l)
                    z = t.property("zeilen").toVariant()
                    if len(z) < 4 or any(not x.strip() or "  " in x or x != x.strip() for x in z): leer.append((s, l, z))
                    if s == "fa": fremd |= set("".join(z)) - set(taste) - {" ", "\u200c"}
                    for i in range(len(z)):
                        t.setProperty("nr", i)
                        if satz.property("width") > b - 40: eng.append((s, l, z[i]))
        gleich("alle Zeilen gefüllt", leer, []); gleich("alle Zeilen passen", eng, []); gleich("alles tippbar", fremd, set())
        ruf(t, "beginne", "fa", 14)
        t.setProperty("nr", 1); warte(50)
        from PySide6.QtTest import QTest
        for i in range(60):
            if t.property("soll") == "\u200c": break
            z = t.property("soll"); f.tippe(" " if z == " " else taste[z])
        p0 = t.property("pos"); QTest.keyClick(f.v, " ", Qt.ShiftModifier); wahr("Umschalt+Leertaste: Halbabstand", t.property("pos") != p0 and not t.property("falsch"))
        zu = f.v.rootObject().property("zu"); f.tasten("Ctrl+W"); wahr("Strg+W schließt", f.v.rootObject().property("zu") > zu)
        f.zu()
    attrappe.setze(**dict(normal, tippen={"sprache": "fa", "fa": {"lektion": 3, "weit": 3, "z": {}}}))
    f = Fenster("tippen"); t = f.seite()
    gleich("Stand geladen", (t.property("sprache"), t.property("lektion")), ("fa", 3)); f.zu()
    attrappe.setze(tippen={})


def nachschlagen(Fenster, attrappe, warte, normal, auftraege):
    import os
    from PySide6.QtCore import QObject, QPoint, Qt
    from PySide6.QtTest import QTest
    bilder = os.environ.get("FOLIO_BILDER")

    def texte(f):
        offen, aus = [f.v.rootObject()], []
        while offen:
            i = offen.pop()
            if i.isVisible():
                offen += i.childItems()
                if i.metaObject().className().startswith("QQuickText") and i.property("lineCount"): aus.append(i)
        return aus

    def halte(f, x, y, ms=700):
        QTest.mousePress(f.v, Qt.LeftButton, Qt.NoModifier, QPoint(x, y)); warte(ms)
        QTest.mouseRelease(f.v, Qt.LeftButton, Qt.NoModifier, QPoint(x, y)); warte(350)

    def tippe(f, name):
        k = f.folio.findChild(QObject, name)
        p = k.mapToScene(k.boundingRect().center()); f.tipp(int(p.x()), int(p.y()))

    for b, h in ((1404, 1872), (1872, 1404)):
        attrappe.setze(**normal)
        f = Fenster("lexikon", b, h); l = f.seite(); n = f.seite("nachschlag")
        f.tasten("text:gabe,Return"); warte(300); f.tasten("Down,Return"); warte(300)
        gleich("Artikel offen", l.property("ansicht"), "artikel")
        teil = l.property("teil")
        # erste Zeile Fließtext suchen
        text = next(t for t in texte(f) if len(t.property("text") or "") > 150)
        p = text.mapToScene(text.boundingRect().topLeft())
        x, y = int(p.x()) + 120, int(p.y()) + 26
        halte(f, x, y, 200)
        wahr("kurzer Tipp schlägt nicht nach", not n.property("offen"))
        l.setProperty("teil", teil); f.tasten("Left"); warte(100)
        halte(f, x, y)
        wahr("langer Druck schlägt nach", n.property("offen"))
        gleich("blättert dabei nicht", l.property("teil"), teil)
        a = auftraege("/z/wort")
        gleich("eine Anfrage", len(a), 1)
        if a:
            print("   Wort:", a[0][2]["wort"], "| am Anfang:", text.property("text")[:40])
            wahr("Wort aus dem Text", a[0][2]["wort"] in text.property("text")[:60] and " " not in a[0][2]["wort"])
        if bilder: f.bild(f"{bilder}/nach_{b}.png")
        tippe(f, "wort-karte"); gleich("Karte angelegt", (len(auftraege("/z/wort/karte")), n.property("karte")), (1, "neu"))
        tippe(f, "wort-karte"); gleich("nur einmal", len(auftraege("/z/wort/karte")), 1)
        tippe(f, "wort-claude"); warte(500); wahr("Claude", n.property("claude").toVariant())
        if bilder: f.bild(f"{bilder}/nach_claude_{b}.png")
        tippe(f, "wort-karte"); gleich("Karte mit Claudes Bedeutung", auftraege("/z/wort/karte")[-1][2]["bedeutung"], "These, strittige Behauptung")
        f.tasten("Ctrl+W"); wahr("Strg+W schließt nur die Karte", not n.property("offen") and l.property("ansicht") == "artikel")
        halte(f, x, y); f.tipp(b // 2, 400 if y > 600 else h - 500 if h > 1500 else 700); wahr("Tipp daneben schließt", not n.property("offen"))
        gleich("Artikel unverändert", (l.property("ansicht"), l.property("teil")), ("artikel", teil))
        f.tasten("Escape"); gleich("Tasten gehen wieder an die Seite", l.property("ansicht"), "suche")
        f.zu()

    attrappe.setze(**normal)
    f = Fenster("nachrichten", 1404, 1872); s = f.seite(); n = f.seite("nachschlag")
    f.tasten("Return"); warte(400)
    text = [t for t in texte(f) if "\u0600" < (t.property("text") or " ").strip("\u200e\u200f ")[:1] and t.property("lineHeight") > 20][-1]
    p = text.mapToScene(text.boundingRect().topRight())
    halte(f, int(p.x()) - 24, int(p.y()) + 26)
    a = auftraege("/z/wort"); wahr("persisches Wort", a and a[0][2]["wort"][:1] > "\u0600")
    if a: print("   Wort:", a[0][2]["wort"], "| Text:", text.property("text"))
    if bilder: f.bild(f"{bilder}/nach_fa.png")
    tippe(f, "wort-karte"); gleich("schon da", n.property("karte"), "da")
    tippe(f, "wort-zu"); wahr("Kreuz schließt", not n.property("offen"))
    f.zu()

    attrappe.setze(**normal)
    f = Fenster("post", 1404, 1872); f.tasten("Return"); warte(300); n = f.seite("nachschlag")
    text = next(t for t in texte(f) if len(t.property("text") or "") > 80)
    p = text.mapToScene(text.boundingRect().topLeft()); halte(f, int(p.x()) + 60, int(p.y()) + 26)
    wahr("in der Mail", n.property("offen"))
    wahr("Mail ohne Claude", not f.folio.findChild(QObject, "wort-claude").property("visible"))
    f.zu()

    attrappe.setze(**(normal | {"netz": False}))
    f = Fenster("post", 1404, 1872); n = f.seite("nachschlag")
    from PySide6.QtCore import QMetaObject, Q_ARG
    QMetaObject.invokeMethod(n, "zeige", Qt.DirectConnection, *[Q_ARG("QVariant", v) for v in ("test", "", 300, 340)]); warte(300)
    gleich("ohne Netz", n.property("lage"), "netz")
    f.zu()
    attrappe.setze(**(normal | {"fall": "voll"}))
    f = Fenster("lexikon", 1404, 1872); n = f.seite("nachschlag")
    QMetaObject.invokeMethod(n, "zeige", Qt.DirectConnection, *[Q_ARG("QVariant", v) for v in ("lang", "", 1500, 1540)]); warte(400)
    if bilder: f.bild(f"{bilder}/nach_voll.png")
    wahr("weicht nach oben aus", n.childItems()[0].y() < 100)
    f.zu()
