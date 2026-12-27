#!/usr/bin/env python3
"""Attrappe des Boten auf 127.0.0.1:8877 mit erfundenen Daten, für die Vorschau der Seiten.

    python3 attrappe.py            läuft allein, Lage über GET /_lage?fall=voll&netz=0&vorrat=1&claude=zu
"""
import json, threading, datetime, base64
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

LAGE = {"fall": "normal",      # normal | leer | voll | einrichten | fehler
        "netz": True,          # Zentrale erreichbar
        "vorrat": True,        # Bote hat einen gespeicherten Stand
        "claude": "normal",    # normal | zu | aus | denkt | leer | lang
        "langsam": 0.0}
AUFTRAEGE = []                 # (pfad, kennung, daten) aller POST
ANFRAGEN = []                  # Pfade aller GET
ZUSTAND = {"termine": [], "claude": None, "denkt_bis": 0, "anki": 0, "wlan": 0, "version": 5, "gesendet": []}
# Teile einer erfundenen Anmeldeseite, wie der Bote sie liefert (portal.go)
WLAN = [{"art": "text", "text": "Willkommen im WLAN der Bibliothek", "id": 0},
        {"art": "text", "text": "Bitte melden Sie sich mit Ihrer Ausweisnummer an. Die Verbindung gilt bis zum Ende des Tages und endet, wenn das Gerät länger als zwei Stunden nicht benutzt wird.", "id": 0},
        {"art": "feld", "text": "Ausweisnummer", "id": 2}, {"art": "feld", "text": "Passwort", "id": 3, "geheim": True},
        {"art": "wahl", "text": "Dauer", "id": 4, "wert": "1", "auswahl": ["1 Stunde", "1 Tag"]},
        {"art": "haken", "text": "Ich akzeptiere die Nutzungsbedingungen.", "id": 5}, {"art": "knopf", "text": "Anmelden", "id": 0},
        {"art": "link", "text": "Nutzungsbedingungen", "id": 1}]


def wlan(fall):
    if fall in ("leer", "fertig"): return 200, {"stand": "offen", "name": "Lesesaal"}
    if fall == "fehler": return 502, {"fehler": "Diese Anmeldeseite lässt sich hier nicht öffnen."}
    return 200, {"stand": "anmelden", "name": "Lesesaal", "titel": "Anmeldung", "teile": WLAN}


SATZ = "Die Gabe ist in diesem erfundenen Artikel ein Beispiel für einen Absatz, der über mehrere Zeilen läuft und zeigt, wie der Text auf der Seite steht. "
LEXARTIKEL = {"id": "sep:gifts", "titel": "Gifts and Exchange", "autor": "Ada Beispiel, Max Muster", "stand": "First published Tue Dec 12, 2023",
    "quelle": "Stanford Encyclopedia of Philosophy", "sprache": "en", "url": "https://lexikon.example/gifts/",
    "zitat": "Ada Beispiel, Max Muster: “Gifts and Exchange”, in: The Stanford Encyclopedia of Philosophy, hrsg. von Edward N. Zalta und Uri Nodelman. First published Tue Dec 12, 2023. https://lexikon.example/gifts/, abgerufen am 23.12.2026.",
    "kapitel": [{"titel": "", "absaetze": [{"art": "p", "text": SATZ * 3, "rtl": False}, {"art": "zitat", "text": SATZ, "rtl": False}, {"art": "p", "text": "هدیه", "rtl": True}]}]
        + [{"titel": f"{n}. {t}", "absaetze": [{"art": "h", "text": f"{n}.1 Begriff", "rtl": False}] + [{"art": a, "text": SATZ * m, "rtl": False} for a, m in (("p", 5), ("li", 1), ("li", 2), ("klein", 1), ("p", 6))] * k}
           for n, t, k in ((1, "Geschichte", 1), (2, "Einwände gegen die reine Gabe", 4), (3, "Bibliography", 1))]}


def lexikon(q):
    alle = [("dwds:Gabe", "Gabe", "DWDS", "Substantiv"), ("sep:gifts", "Gifts and Exchange", "Stanford Encyclopedia of Philosophy", ""),
            ("oea:weg", "Gifts", "Open Encyclopedia of Anthropology", "")]
    if not q: treffer = alle[1:2]
    elif q == "gabe": treffer = alle
    elif q == "viele": treffer = [(f"sep:x{i}", f"Eintrag {i}", "Stanford Encyclopedia of Philosophy", "") for i in range(23)]
    elif q == "nur": treffer = [("wiki:Nur", "Nur", "Wikipedia", "Begriff")]
    else: treffer = []
    return {"treffer": [dict(zip(("id", "titel", "quelle", "zusatz"), t)) for t in treffer], "fehler": ["Docupedia-Zeitgeschichte"] if q == "nur" else []}


CHATS = [("!a:k", "Narges", "می‌خوام فردا ببینمت، وقت داری؟", 2, False), ("!b:k", "گروه شعر", "Bild", 0, False),
         ("!c:k", "Jonas Richter", "Bis Sonntag!", 0, False), ("!d:k", "Farhod", "сипос", 0, False), ("!e:k", "Alter Verein", "Danke", 0, True)]


def nachrichten(p, q):
    if p == "nachrichten":
        return {"version": ZUSTAND["version"], "chats": [] if LAGE["fall"] == "leer" else [
            {"id": i, "name": n, "dienst": "telegram", "zeile": z, "zeit": tag(datetime.date.today()) + "T09:12", "neu": u, "archiv": a} for i, n, z, u, a in CHATS]}
    heute = tag(datetime.date.today())
    def m(nr, uhr, von, text, r=True, **mehr): return {"id": f"${nr}", "zeit": f"{heute}T{uhr}", "von": von, "ich": not von, "art": "text", "text": text, "rtl": r} | mehr
    if q.get("vor"):
        return {"vor": "", "nachrichten": [m(f"alt{i}", "07:10", "Narges" if i % 3 else "", f"Ältere Nachricht {i}", False) for i in range(20)]}
    if q.get("id") == ["!b:k"]:      # Gruppe über drei Tage, mehrere Seiten
        g = lambda n: tag(datetime.date.today() - datetime.timedelta(days=n))
        def k(nr, t, uhr, von, text, r=False, **mehr): return {"id": f"$g{nr}", "zeit": f"{t}T{uhr}", "von": von, "ich": not von, "art": "text", "text": text, "rtl": r} | mehr
        return {"vor": "", "nachrichten": [
            k(1, g(2), "19:02", "Parisa", "کسی فردا شب می‌آید کتابخانه؟ می‌خواهم غزل تازه‌ام را بخوانم.", True),
            k(2, g(2), "19:05", "Jonas Richter", "Ich komme, aber erst gegen acht."),
            k(3, g(2), "19:06", "Jonas Richter", "Bringe den Band von Lahuti mit."),
            k(4, g(2), "19:30", "", "Bin dabei."),
            k(5, g(1), "10:14", "Farhod", "Дар бораи вазн: мисраи дуюм як ҳиҷо кам дорад, ба фикрам. Агар «ҳанӯз»-ро пеш оред, дуруст мешавад ва оҳанг ҳам нарм мемонад."),
            k(6, g(1), "10:20", "Parisa", "راست می‌گویی، درستش می‌کنم.", True),
            k(7, g(1), "10:21", "Parisa", "این هم عکس دست‌نویس.", True, art="bild"),
            k(8, g(1), "11:48", "", "Sieht gut aus. Kannst du mir die Fassung von gestern noch einmal schicken? Ich finde sie in meinen Notizen nicht mehr, und ich würde die beiden gern nebeneinander legen."),
            k(9, heute, "08:15", "Jonas Richter", "", art="sprache", dauer="1:04"),
            k(10, heute, "08:31", "Parisa", "فایل را فرستادم.", True),
            k(11, heute, "08:31", "Parisa", "متن.pdf", art="datei"),
            k(12, heute, "08:40", "", "Danke!")]}
    return {"vor": "t1", "nachrichten": [
        m(1, "08:40", "Narges", "سلام عزیزم، خوبی؟ دیروز خیلی منتظرت بودم ولی نیومدی."), m(2, "08:52", "", "سلام! ببخشید، گرفتار بودم."),
        m(3, "08:53", "", "Kommst du am Freitag mit dem Zug um 18:42?", False), m(4, "09:01", "Narges", "", False, art="sprache", dauer="0:12"),
        m(5, "09:02", "Narges", "", False, art="bild"), m(6, "09:12", "Narges", "می‌خوام فردا ببینمت، وقت داری؟")] + ZUSTAND["gesendet"]}


def setze(**kw):
    LAGE.update(kw)
    ZUSTAND.update(termine=[], claude=None, denkt_bis=0, anki=0, version=5, gesendet=[])
    del AUFTRAEGE[:]
    del ANFRAGEN[:]


def tag(d): return d.strftime("%Y-%m-%d")


def kalender(von, bis):
    fall = LAGE["fall"]
    mo = datetime.date.fromisoformat(von)
    if (datetime.date.fromisoformat(bis) - mo).days == 41:      # Monatsübersicht: sechs Wochen am Stück
        w = [kalender(tag(mo + datetime.timedelta(days=7 * i)), tag(mo + datetime.timedelta(days=7 * i + 6))) for i in range(6)]
        return w[0] | {"termine": [t for x in w for t in x["termine"]]}
    T = lambda n: tag(mo + datetime.timedelta(days=n))
    namen = ["Privat", "Uni", "Verein"]
    if fall == "leer":
        return {"stand": "2026-12-22T16:31", "termine": [], "fehler": [], "kalender": namen}
    heute_mo = datetime.date.today() - datetime.timedelta(days=datetime.date.today().weekday())
    t = []
    def e(n, a, b, titel, kal, ort="", notiz=""):
        t.append({"titel": titel, "ort": ort, "notiz": notiz, "kalender": kal, "von": f"{T(n)}T{a}", "bis": f"{T(n)}T{b}", "ganz": False})
    def g(n, m, titel, kal):
        t.append({"titel": titel, "ort": "", "notiz": "", "kalender": kal, "von": T(n), "bis": T(m), "ganz": True})
    if mo != heute_mo:
        e(1, "09:00", "10:30", "Persischunterricht", "Privat", "Sprachenzentrum, Raum 2.14")
        e(3, "18:00", "19:30", "Chorprobe", "Verein")
        g(4, 6, "Tagung Kodikologie", "Uni")
    else:
        g(1, 1, "Abgabe Abstract", "Uni")
        g(3, 3, "Heiligabend", "Privat"); g(4, 4, "1. Feiertag", "Privat"); g(5, 5, "2. Feiertag", "Privat")
        e(0, "10:15", "11:45", "Seminar Handschriftenkunde", "Uni", "Bibliotheca Albertina, Vortragssaal", "Referat Gruppe 3: Wasserzeichen. Folien bis Sonntag schicken.")
        e(0, "14:00", "15:30", "Sprechstunde Lektorat", "Privat")
        e(0, "19:30", "21:30", "Chorprobe Weihnachtsoratorium", "Verein", "Peterskirche")
        e(1, "09:00", "10:30", "Persischunterricht", "Privat", "Sprachenzentrum, Raum 2.14", "Lektion 12, Verben der Bewegung")
        e(1, "13:00", "14:00", "Mittagessen Arbeitsgruppe", "Uni")
        e(1, "16:30", "17:15", "Fernleihe abholen, Lesesaal", "Uni")
        e(1, "19:00", "20:30", "Vorstandssitzung", "Verein")
        e(2, "11:00", "12:30", "Redaktionskonferenz Zeitschrift", "Uni")
        e(2, "18:00", "19:00", "Generalprobe", "Verein")
        e(3, "16:00", "17:00", "Weihnachtskonzert", "Verein")
        e(5, "15:00", "17:00", "Familienkaffee", "Privat")
        e(6, "11:00", "13:00", "Schreibwerkstatt Jahresrückblick", "Verein")
        e(6, "20:15", "22:00", "Kino", "Privat")
    fehler = []
    if fall == "voll" and mo == heute_mo:
        namen = ["Privat", "Uni", "Verein", "Familie", "Feiertage", "Müll"]
        g(2, 8, "Bibliothek geschlossen (Feiertage)", "Familie"); g(-2, 2, "Besuch", "Privat")
        for i, (a, b, titel, kal) in enumerate([
                ("07:30", "08:00", "Zahnarzt", "Familie"), ("08:15", "08:45", "Kita bringen", "Familie"),
                ("11:00", "11:30", "Telefonat Verlag wegen der Druckfahnen und des Registers", "Uni"),
                ("12:00", "12:30", "Bibliotheksausweis verlängern", "Uni"), ("15:00", "15:30", "Paket abholen", "Privat"),
                ("17:30", "18:30", "Donaudampfschifffahrtsgesellschaftskapitänsstammtisch", "Verein"),
                ("21:00", "22:00", "شب یلدا با خانواده", "Familie")]):
            e(1, a, b, titel, kal, "Lesesaal" if i % 2 else "")
        g(0, 0, "Restmüll", "Müll"); g(1, 1, "Wintersonnenwende", "Feiertage"); g(0, 6, "Schulferien", "Familie")
        t.append({"titel": "Nachtzug nach Wien", "kalender": "Privat", "von": f"{T(4)}T22:10", "bis": f"{T(5)}T07:05", "ganz": False})
        t.append({"titel": "", "kalender": "Unbekannt", "von": f"{T(6)}T08:00", "bis": f"{T(6)}T08:30", "ganz": False})
        fehler = ["Müll"]
    t += ZUSTAND["termine"]
    t = [x for x in t if (x["titel"], x["von"], x["kalender"]) not in ZUSTAND.get("weg", [])]   # am Folio gelöscht oder geändert
    t = [x for x in t if x["von"][:10] <= bis and x["bis"][:10] >= von]
    t.sort(key=lambda x: (not x["ganz"], x["von"]))
    return {"stand": "2026-12-22T16:31", "termine": t, "fehler": fehler, "kalender": namen}


MAILS = [
    ("m1", "Uni", "Universitätsbibliothek", "fernleihe@ub.example", "Ihre Fernleihe ist eingetroffen", "T15:48", True, True),
    ("m2", "Privat", "Narges", "narges@post.example", "سلام، برنامهٔ شب یلدا", "T14:02", True, False),
    ("m3", "Uni", "Prof. Dr. Henriette Albrecht-Wiesengrund", "albrecht@uni.example", "Rückmeldung zu Ihrem Abstract für die Tagung „Schrift und Überlieferung im östlichen Mittelmeerraum“, bitte bis Freitag", "T11:20", True, True),
    ("m4", "Verein", "Chor Peterskirche", "vorstand@chor.example", "Aufstellung Weihnachtskonzert", "T09:05", False, True),
    ("m5", "Privat", "Deutsche Bahn", "buchung@bahn.example", "Ihre Buchung: Berlin Hbf – Wien Hbf", "-1T18:40", False, True),
    ("m6", "Uni", "Lektorat Wissenschaftsverlag", "lektorat@verlag.example", "Druckfahnen Kapitel 3", "-1T16:12", False, True),
    ("m7", "Privat", "", "noreply@stadtwerke.example", "Ihre Jahresabrechnung liegt bereit", "-1T08:30", False, False),
    ("m8", "Verein", "Jonas Richter", "jonas@chor.example", "Re: Noten für Sonntag", "-2T21:15", False, False),
    ("m9", "Uni", "Sekretariat Institut", "sekretariat@uni.example", "Raumänderung Seminar am 11. Januar", "-2T10:00", False, False),
]


ARCHIV = [{"id": f"2026-12-2{i}_101500_ab1{i}", "titel": t, "zeile": z, "zeit": f"2026-12-2{i}T10:15"} for i, t, z in (
    (2, "Stimmt die Datierung der Handschrift?", "Nur für die Lagen 1 bis 3. Für die späteren fehlt ein Beleg."),
    (1, "Was heißt دانشگاه?", "Universität, wörtlich „Ort des Wissens“."), (0, "Fasse Kapitel 3 zusammen", "Das Kapitel beschreibt den Einband."))]


def post_liste(seite, ordner="eingang", suche=""):
    fall = LAGE["fall"]
    if fall == "leer":
        return {"stand": "2026-12-22T16:31", "mails": [], "seiten": 1, "fehler": []}
    heute = datetime.date.today()
    def zeit(z):
        n, uhr = z.split("T")
        return tag(heute + datetime.timedelta(days=int(n or 0))) + "T" + uhr
    mails = []
    for i, (id, konto, von, adr, betr, z, neu, anh) in enumerate(MAILS):
        if seite > 1:
            id, neu, betr, z = f"{id}-{seite}", False, f"{betr} ({seite})", f"-{seite * 3 + i // 3}T12:00"
        mails.append({"id": id, "konto": konto, "von": von, "adresse": adr, "betreff": betr, "zeit": zeit(z), "neu": neu, "anhang": anh})
    if seite == 3:
        mails = mails[:4]
    fort = {i for a in AUFTRAEGE if a[0] == "/z/post/verschieben" for i in a[2]["ids"]}
    mails = [m for m in mails if m["id"] not in fort]
    if suche:
        return {"stand": "", "mails": [m for m in mails if suche.lower() in (m["von"] + m["betreff"]).lower()], "seiten": 1, "fehler": []}
    if ordner != "eingang":
        return {"stand": "2026-12-22T16:31", "mails": [m | {"id": m["id"] + "-" + ordner} for m in mails[4:7]], "seiten": 1, "fehler": []}
    return {"stand": "2026-12-22T16:31", "mails": mails, "seiten": 3, "fehler": ["Verein"] if fall == "voll" else []}


def post_mail(id):
    basis = id.split("-")[0]
    m = next((x for x in MAILS if x[0] == basis), MAILS[0])
    heute = tag(datetime.date.today())
    o = {"id": id, "konto": m[1], "von": m[2], "adresse": m[3], "an": "robin@post.example", "betreff": m[4], "zeit": heute + "T15:48",
         "absaetze": [], "frueher": [], "anhaenge": []}
    if basis == "m2":
        o["absaetze"] = [{"text": "سلام عزیزم،", "rtl": True},
                         {"text": "برای شب یلدا همه ساعت هشت خانهٔ مادربزرگ جمع می‌شویم. لطفاً انار و آجیل را فراموش نکن. کتاب حافظ را هم بیاور تا فال بگیریم.", "rtl": True},
                         {"text": "Der Zug kommt um 18:42 an, Gleis 7.", "rtl": False},
                         {"text": "می‌بوسمت", "rtl": True}]
    elif basis == "m3":
        text = ("vielen Dank für die Einreichung. Das Programmkomitee hat Ihr Abstract mit Interesse gelesen und bittet um zwei kleine Präzisierungen, "
                "bevor wir es in das gedruckte Programm aufnehmen.")
        o["absaetze"] = [{"text": "Sehr geehrter Herr Kollege,", "rtl": False}, {"text": text, "rtl": False}] + [
            {"text": f"{n}. " + s, "rtl": False} for n, s in enumerate([
                "Im zweiten Absatz schreiben Sie, die Handschrift stamme aus dem Besitz des Klosters. Der Aufsatz von 1987, auf den Sie sich stützen, formuliert das deutlich vorsichtiger. Könnten Sie die Stelle angleichen oder eine weitere Quelle nennen?",
                "Die Datierung „um 1340“ wirkt ohne Hinweis auf das Wasserzeichen etwas unvermittelt. Ein halber Satz dazu würde genügen.",
                "Bitte prüfen Sie die Schreibung der Signatur; in unserem Verzeichnis steht Ms. or. fol. 3127, bei Ihnen 3172.",
                "Für das Programmheft benötigen wir außerdem eine Kurzbiographie von höchstens 600 Zeichen sowie die Angabe, ob Sie einen Projektor benötigen.",
                "Die Tagungsgebühr entfällt für Vortragende. Reisekosten können wir bis zu einer Höhe von 250 Euro gegen Belege erstatten; das Formular dazu hängt an.",
                "Sollten Sie Ihren Vortrag lieber am Freitagvormittag halten wollen, geben Sie uns bitte bis zum Jahresende Bescheid, danach steht die Reihenfolge fest."], 1)] + [
            {"text": "Mit den besten Grüßen und guten Wünschen für die Feiertage\nHenriette Albrecht-Wiesengrund", "rtl": False}]
        o["frueher"] = [{"text": "Sehr geehrte Frau Professor Albrecht-Wiesengrund, anbei sende ich Ihnen mein Abstract für die Tagung im März. Über eine kurze Rückmeldung würde ich mich freuen.", "rtl": False},
                        {"text": "Mit freundlichen Grüßen", "rtl": False}]
        o["anhaenge"] = [{"nr": 1, "name": "Reisekostenformular_Tagung_Schrift_und_Ueberlieferung_2027_final.docx", "art": "Word", "groesse": 48211, "seiten": 2},
                         {"nr": 2, "name": "Programmentwurf.pdf", "art": "PDF", "groesse": 310224, "seiten": 6},
                         {"nr": 3, "name": "Lageplan.jpg", "art": "Bild", "groesse": 2411724, "seiten": 0}]
    elif basis == "m7":
        del o["von"]; o["absaetze"] = [{"text": "Ihre Jahresabrechnung 2026 steht im Kundenportal bereit.", "rtl": False}]
        del o["anhaenge"]
    else:
        o["alle"] = ["kollege@uni.example", "lesesaal@ub.example"]
        o["absaetze"] = [{"text": "Guten Tag,", "rtl": False},
                         {"text": "der bestellte Band liegt ab morgen im Lesesaal für Sie bereit. Er darf nicht außer Haus gegeben werden. Das gewünschte Kapitel haben wir für Sie gescannt und dieser Nachricht beigefügt.", "rtl": False},
                         {"text": "Die Leihfrist beträgt vier Wochen. Eine Verlängerung ist einmal möglich, wenn keine Vormerkung vorliegt.", "rtl": False},
                         {"text": "Mit freundlichen Grüßen\nIhre Fernleihstelle", "rtl": False}]
        o["frueher"] = [{"text": "Ich bitte um Bereitstellung des Bandes Ms. or. fol. 3127 sowie um einen Scan von Kapitel 3.", "rtl": False}]
        o["anhaenge"] = [{"nr": 1, "name": "Kapitel 3, Scan.pdf", "art": "PDF", "groesse": 5242880, "seiten": 24},
                         {"nr": 2, "name": "Leihschein.docx", "art": "Word", "groesse": 20480, "seiten": 1}]
    return o


def claude():
    import time
    art = LAGE["claude"]
    if ZUSTAND["claude"] is None:
        v = [] if art == "leer" else [
            {"wer": "ich", "text": "Stimmt der zweite Absatz mit dem Aufsatz überein?", "rtl": False},
            {"wer": "claude", "text": "Fast. Der Aufsatz spricht auf S. 12 von einer Vermutung, dein Satz macht daraus eine Tatsache.", "rtl": False},
            {"wer": "claude", "aenderung": {"id": "a1", "alt": "Die Handschrift stammt aus dem Besitz des Klosters.", "neu": "Die Handschrift stammt vermutlich aus dem Besitz des Klosters.", "stand": "offen"}},
        ]
        if art == "lang":
            v = [{"wer": "ich", "text": "Was heißt «دانشگاه» und wie spricht man es aus?", "rtl": False},
                 {"wer": "claude", "text": "دانشگاه (dānešgāh) heißt Universität, wörtlich „Ort des Wissens“: دانش (Wissen) + گاه (Ort).", "rtl": False},
                 {"wer": "ich", "text": "این جمله درست است؟ من دیروز به کتابخانه رفتم.", "rtl": True},
                 {"wer": "claude", "text": "بله، جمله درست است.", "rtl": True},
                 {"wer": "claude", "aenderung": {"id": "a0", "alt": "Das Wasserzeichen ist ein Ochsenkopf.", "neu": "Das Wasserzeichen zeigt einen Ochsenkopf mit Stange.", "stand": "ja"}},
                 {"wer": "ich", "text": "Fasse mir bitte den dritten Abschnitt in drei Sätzen zusammen und sag, wo die Argumentation am schwächsten ist. Ich habe den Eindruck, dass der Übergang zur Datierung nicht trägt.", "rtl": False},
                 {"wer": "claude", "text": "Der Abschnitt beschreibt zuerst den Einband, dann die Lagenstruktur und schließt mit der Datierung über das Wasserzeichen.\n\nAm schwächsten ist der Übergang: Du schließt von einem einzelnen Wasserzeichen auf die ganze Handschrift, obwohl du zwei Absätze vorher zeigst, dass die Lagen 4 bis 6 später eingefügt wurden. Für diese Lagen bräuchtest du einen eigenen Beleg oder eine Einschränkung.\n\nAußerdem fehlt bei der Angabe „um 1340“ der Verweis auf das Repertorium.", "rtl": False},
                 {"wer": "claude", "aenderung": {"id": "a9", "alt": "Die Datierung ergibt sich aus dem Wasserzeichen.", "neu": "Die Datierung der Lagen 1 bis 3 ergibt sich aus dem Wasserzeichen.", "stand": "nein"}},
                 ] + v
        ZUSTAND["claude"] = v
    v = ZUSTAND["claude"]
    denkt = art == "denkt" or time.time() < ZUSTAND["denkt_bis"]
    if ZUSTAND["denkt_bis"] and not denkt:
        ZUSTAND["denkt_bis"] = 0
        v.append({"wer": "claude", "text": "Ja, so stimmt es mit dem Aufsatz überein.", "rtl": False})
    return {"verlauf": v, "denkt": denkt, "frei": 0 if art == "aus" else 42, "zu": art in ("zu", "aus")}


DOKUMENTE = [{"id": f"d{i}", "name": n, "ordner": o, "geaendert": g} for i, (n, o, g) in enumerate([
    ("Abstract Tagung", "Uni", "2026-12-22T14:10"), ("Kapitel 3, Fassung B", "Dissertation", "2026-12-21T22:40"),
    ("Tagebuch", "", "2026-12-21T07:15"), ("Vortrag Kodikologie", "Uni", "2026-12-19T10:00"),
    ("یادداشت‌های فارسی", "Persisch", "2026-12-18T09:30"), ("Einleitung", "Dissertation", "2026-12-15T18:05"),
    ("Exposé Stipendium, lange Fassung mit Literaturverzeichnis und Zeitplan", "Uni/Anträge/2027", "2026-12-12T11:11"),
    ("Brief an Oma", "Privat", "2026-12-10T20:00"), ("Rezension", "Uni", "2026-12-02T16:45"),
    ("Leseliste", "", "2026-11-30T08:00"), ("Protokoll Vorstand", "Verein", "2026-11-28T21:30"), ("Notizen Archivreise", "Dissertation", "2026-11-20T13:00")])]

DOKUMENTE = [d | {"art": "text"} for d in DOKUMENTE]
MIT_PDF = DOKUMENTE[:3] + [
    {"id": "p1", "name": "Druckfahnen Kapitel 3", "ordner": "Dissertation", "geaendert": "2026-12-20T09:00", "art": "pdf", "groesse": 3_400_000},
    {"id": "p2", "name": "Scan der ganzen Handschrift", "ordner": "Fachtexte", "geaendert": "2026-12-19T09:00", "art": "pdf", "groesse": 17_000_000},
] + DOKUMENTE[3:]
ADRESSEN = [{"name": n, "adresse": a} for n, a in [
    ("Prof. Dr. Henriette Albrecht-Wiesengrund", "albrecht@uni.example"), ("Jonas Richter", "jonas@chor.example"), ("", "fernleihe@ub.example"),
    ("نرگس", "narges@post.example"), ("Anna Müller", "anna.mueller@post.example"), ("Institut", "sekretariat@uni.example")]]

def _bild(name):
    """Kartenseiten, wie die Zentrale sie zeichnet (vorschau/karten, erzeugt von karten_malen.py)."""
    roh = (Path(__file__).parent / "karten" / f"{name}.png").read_bytes()
    return {"text": name, "rtl": False, "gross": False, "bild": "data:image/png;base64," + base64.b64encode(roh).decode(),
            "b": int.from_bytes(roh[16:20], "big"), "h": int.from_bytes(roh[20:24], "big")}


KARTEN = [
    {"id": 1, "frage": [{"text": "کِتابخانه", "rtl": True, "gross": True}, {"text": "کِتابخانه اِمروز بَسته اَست.", "rtl": True, "gross": False}],
     "antwort": [{"text": "die Bibliothek", "rtl": False, "gross": True}, {"text": "Die Bibliothek ist heute geschlossen.", "rtl": False, "gross": False}],
     "stufen": ["1 Min.", "10 Min.", "2 T.", "4 T."]},
    {"id": 2, "frage": [{"text": "der Granatapfel", "rtl": False, "gross": True}],
     "antwort": [{"text": "اَنار", "rtl": True, "gross": True}, {"text": "شَبِ یَلدا اَنار می‌خوریم.", "rtl": True, "gross": False}, {"text": "In der Yalda-Nacht essen wir Granatäpfel.", "rtl": False, "gross": False}],
     "stufen": ["1 Min.", "6 Min.", "10 Min.", "4 T."]},
    {"id": 3, "frage": [{"text": "دانِشگاه", "rtl": True, "gross": True}],
     "antwort": [{"text": "die Universität", "rtl": False, "gross": True}], "stufen": ["10 Min.", "3 T.", "8 T.", "15 T."]},
    {"id": 4, "frage": [{"text": "خُداحافِظ", "rtl": True, "gross": True}, {"text": "خُداحافِظ، تا فَردا!", "rtl": True, "gross": False}],
     "antwort": [{"text": "auf Wiedersehen", "rtl": False, "gross": True}, {"text": "Auf Wiedersehen, bis morgen!", "rtl": False, "gross": False}],
     "stufen": ["10 Min.", "1 T.", "3 T.", "6 T."]},
    {"id": 5, "frage": [{"text": "Übersetze: Ich habe gestern in der Bibliothek ein sehr altes Buch über die Geschichte der persischen Dichtung gelesen.", "rtl": False, "gross": False}],
     "antwort": [{"text": "مَن دیروز دَر کِتابخانه یِک کِتابِ خِیلی قَدیمی دَربارهٔ تاریخِ شِعرِ فارسی خواندَم.", "rtl": True, "gross": True}],
     "stufen": ["1 Min.", "10 Min.", "2 T.", "4 T."]},
    {"id": 6, "frage": [_bild("frage")], "antwort": [_bild("loesung")], "stufen": ["1 Min.", "10 Min.", "2 T.", "4 T."]},
    {"id": 7, "frage": [_bild("verdeckt")], "antwort": [_bild("offen")], "statt": True, "stufen": ["1 Min.", "10 Min.", "2 T.", "4 T."]},
    {"id": 8, "frage": [{"text": "Der Kanon ist von Avicenna & Co.", "rtl": False, "gross": True, "reich": "Der <b>[...]</b> ist von <i>Avicenna</i> &amp; Co."}],
     "antwort": [{"text": "کتاب", "rtl": True, "gross": True, "reich": "<b>کتاب</b>"}, {"text": "das Buch", "rtl": False, "gross": False, "reich": "<u>das Buch</u>"}],
     "stufen": ["1 Min.", "10 Min.", "2 T.", "4 T."]},
]


def anki_stapel():
    if LAGE["fall"] == "leer":
        return {"stapel": [], "stand": "2026-12-22T08:00"}
    return {"stapel": [{"id": 1, "name": "Persisch", "kurz": "Persisch", "ebene": 0, "kinder": True, "zu": False, "neu": 12, "lernen": 3, "wiederholen": 142},
                       {"id": 2, "name": "Persisch::Verben", "kurz": "Verben", "ebene": 1, "kinder": False, "zu": False, "neu": 0, "lernen": 0, "wiederholen": 31},
                       {"id": 3, "name": "Paläographie, Abkürzungen", "neu": 5, "lernen": 0, "wiederholen": 0},
                       {"id": 4, "name": "واژگان", "neu": 0, "lernen": 0, "wiederholen": 0}], "stand": "2026-12-22T08:00"}


def anki_karten(stapel):
    if stapel == "4" or LAGE["fall"] == "leer":
        return {"stapel": stapel, "karten": [], "rest": 0}
    k = KARTEN[ZUSTAND["anki"]:]
    return {"stapel": stapel, "karten": k, "rest": len(k)}


TEXTE = [("Berg 2001 Ismaili Poetry in Tajik Badakhshan: A Safavid Connection", "Tadschikische Literatur", "läuft"),
         ("Hanaway 1989 Blood and Wine: Sacrifice and Celebration in Manūchihrī’s Wine Poetry", "Moderne persische Lyrik", "offen"),
         ("فرخزاد ۱۳۴۳ تولدی دیگر", "Moderne persische Lyrik", "offen")] + [
         (f"Muster {1990 + i} Beispieltitel Nummer {i}", "Übersetzungstheorie", "gelesen" if i > 15 else "offen") for i in range(22)]


def antwort_get(pfad, q):
    """-> (status, objekt)"""
    if pfad.startswith("nachrichten"):
        if LAGE["fall"] in ("einrichten", "fehler"): return (409, {"fehler": "Nicht eingerichtet", "einrichten": True}) if LAGE["fall"] == "einrichten" else (500, {"fehler": "Interner Fehler"})
        return 200, nachrichten(pfad, q)
    fall = LAGE["fall"]
    if fall == "einrichten":
        return 409, {"fehler": "In Home Assistant noch nicht eingerichtet", "einrichten": True}
    if fall == "fehler":
        return 500, {"fehler": "Die Zentrale meldet einen Fehler"}
    if pfad == "kalender" and q.get("suche"):
        w = q["suche"][0].lower()
        return 200, {"termine": [t for t in kalender(tag(datetime.date.today() - datetime.timedelta(days=datetime.date.today().weekday())), "2099-01-01")["termine"] if w in t["titel"].lower()], "fehler": [], "kalender": []}
    if pfad == "claude/archiv":
        w = q.get("suche", [""])[0].lower()
        return 200, {"gespraeche": [g for g in ARCHIV if w in (g["titel"] + g["zeile"]).lower()]}
    if pfad == "kalender": return 200, kalender(q.get("von", ["2026-12-21"])[0], q.get("bis", ["2026-12-27"])[0])
    if pfad == "post": return 200, post_liste(int(q.get("seite", ["1"])[0]), q.get("ordner", ["eingang"])[0], q.get("suche", [""])[0])
    if pfad == "post/adressen": return 200, {"von": "robin@post.example", "signiert": True, "adressen": ADRESSEN}
    if pfad == "post/mail": return 200, post_mail(q.get("id", ["m1"])[0])
    if pfad == "claude": return 200, claude()
    if pfad == "anki": return 200, anki_stapel()
    if pfad == "anki/karten": return 200, anki_karten(q.get("stapel", ["1"])[0])
    if pfad == "bereiche": return 200, {"kalender": True, "post": True, "claude": True, "anki": True}
    if pfad == "lexikon": return 200, lexikon(q.get("q", [""])[0])
    if pfad == "lexikon/artikel":
        if q.get("id") == ["oea:weg"]: return 502, {"fehler": "Die Quelle ist gerade nicht erreichbar."}
        return 200, LEXARTIKEL
    if pfad == "fachtexte":
        if fall == "leer": return 200, {"texte": []}
        return 200, {"texte": [{"id": f"t{i}", "titel": t, "gruppe": g, "stand": s, "art": "pdf", "groesse": 1400000 * (i + 1)} for i, (t, g, s) in enumerate(TEXTE)]}
    return 404, {"fehler": "Unbekannt"}


class Bote(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a): pass

    def aus(self, status, o=None, kopf=None):
        daten = b"" if o is None else json.dumps(o, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(daten)))
        for k, v in (kopf or {}).items(): self.send_header(k, v)
        try:
            self.end_headers()
            self.wfile.write(daten)
        except OSError:
            pass                    # die Seite hat die Abfrage abgebrochen

    def do_GET(self):
        import time
        u = urlparse(self.path); q = parse_qs(u.query); p = u.path
        if p == "/_lage":
            setze(**{k: (v[0] not in ("0", "false") if k in ("netz", "vorrat") else v[0]) for k, v in q.items()})
            return self.aus(200, LAGE)
        ANFRAGEN.append(self.path)
        if LAGE["langsam"]: time.sleep(float(LAGE["langsam"]))
        if p == "/stand": return self.aus(200, {"netz": LAGE["netz"], "wartet": 0})
        if p == "/wlan/seite": return self.aus(*wlan(LAGE["fall"]))
        if p == "/fachtexte/geladen": return self.aus(200, ["Muster 1991 Beispieltitel Nummer 1"])
        if LAGE.get("zaeh") and p.startswith("/z/"): __import__("time").sleep(LAGE["zaeh"])
        if p == "/tippen": return self.aus(200, LAGE.get("tippen") or {})
        if p == "/entwuerfe": return self.aus(200, LAGE.get("entwuerfe") or {})
        if p == "/abgelehnt": return self.aus(200, LAGE.get("absagen") or [])
        if p == "/dokumente": return self.aus(200, [] if LAGE["fall"] == "leer" else MIT_PDF)
        if p.startswith("/vorrat/"):
            if not LAGE["vorrat"] or LAGE["fall"] in ("einrichten", "fehler"): return self.aus(204)
            s, o = antwort_get(p[8:], q)
            return self.aus(s, o, {"X-Stand": "2026-12-22T16:31"})
        if p.startswith("/z/"):
            if not LAGE["netz"]: return self.aus(503, {"fehler": "Zentrale nicht erreichbar"})
            if p == "/z/nachrichten/warten":
                for _ in range(100):
                    if str(ZUSTAND["version"]) != q["seit"][0]: break
                    time.sleep(0.1)
                return self.aus(200, {"version": ZUSTAND["version"], "neues": str(ZUSTAND["version"]) != q["seit"][0]})
            if p == "/z/nachrichten/bild":
                from PySide6.QtCore import QBuffer
                from PySide6.QtGui import QImage
                b = QImage(900, 600, QImage.Format_Grayscale8); b.fill(170)
                puffer = QBuffer(); puffer.open(QBuffer.WriteOnly); b.save(puffer, "JPEG"); daten = bytes(puffer.data())
                self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(daten))); self.end_headers()
                self.wfile.write(daten); return
            return self.aus(*antwort_get(p[3:], q))
        self.aus(404, {"fehler": "Unbekannt"})

    def do_POST(self):
        import time
        n = int(self.headers.get("Content-Length") or 0)
        try: d = json.loads(self.rfile.read(n) or b"{}")
        except ValueError: d = {}
        p = urlparse(self.path).path
        AUFTRAEGE.append((p, self.headers.get("X-Kennung"), d))
        if LAGE["langsam"]: time.sleep(float(LAGE["langsam"]))
        if not self.headers.get("X-Kennung"): return self.aus(400, {"fehler": "Kennung fehlt"})
        if LAGE["fall"] == "einrichten": return self.aus(409, {"fehler": "In Home Assistant noch nicht eingerichtet", "einrichten": True})
        if not LAGE["netz"]:
            if p in ("/z/kalender", "/z/post/antwort", "/post/senden", "/z/post/gelesen", "/z/post/verschieben", "/z/anki/antwort"): return self.aus(202, {"wartet": True})
            return self.aus(503, {"fehler": "Zentrale nicht erreichbar"})
        if p == "/tippen": return self.aus(200, {"ok": True})
        if p == "/entwuerfe": return self.aus(200, {"ok": True})
        if p == "/abgelehnt/weg":
            LAGE["absagen"] = [a for a in LAGE["absagen"] if a["kennung"] != d.get("kennung")]
            return self.aus(200, {"ok": True})
        if p == "/wlan/tat":
            if d.get("werte", {}).get("3") == "falsch": return self.aus(502, {"fehler": "Die Anmeldeseite antwortet nicht."})
            return self.aus(*wlan("fertig" if d.get("id") == 0 else "normal"))
        if p in ("/z/kalender/loeschen", "/z/kalender/aendern"):
            a = d.get("alt") or d
            v = datetime.date.fromisoformat(str(a.get("von", ""))[:10] or "2026-01-01")
            mo = v - datetime.timedelta(days=v.weekday())
            da = [t for t in kalender(tag(mo), tag(mo + datetime.timedelta(days=6)))["termine"]
                  if t["titel"] == a.get("titel") and t["von"] == a.get("von") and t["kalender"] == a.get("kalender")]
            if "Serie" in a.get("titel", ""): return self.aus(422, {"fehler": "Serientermine lassen sich hier nicht ändern oder löschen."})
            if len(da) != 1: return self.aus(404, {"fehler": "Der Termin ist am Kalenderserver nicht zu finden."})
            ZUSTAND.setdefault("weg", []).append((da[0]["titel"], da[0]["von"], da[0]["kalender"]))
            if "neu" in d:
                n = d["neu"]
                ZUSTAND["termine"].append({"titel": n["titel"], "ort": n.get("ort", ""), "notiz": n.get("notiz", ""), "kalender": a["kalender"], "von": n["von"], "bis": n["bis"], "ganz": bool(n.get("ganz"))})
            return self.aus(200, {"ok": True})
        if p == "/z/kalender":
            if d.get("kalender") == "Verein": return self.aus(403, {"fehler": "In diesen Kalender darf nicht geschrieben werden"})
            ZUSTAND["termine"].append({"titel": d.get("titel", ""), "ort": "", "notiz": "", "kalender": d.get("kalender", ""), "von": d["von"], "bis": d["bis"], "ganz": bool(d.get("ganz"))})
            return self.aus(200, {"ok": True})
        if p == "/post/senden" and "kaputt" in d.get("an", ""): return self.aus(422, {"fehler": "Der Mailserver nimmt die Mail nicht an."})
        if p in ("/z/post/antwort", "/post/senden"): return self.aus(200, {"ok": True, "an": "fernleihe@ub.example"})
        if p == "/claude/bereit": return self.aus(202, {"ok": True})
        if p == "/claude/frage":
            if LAGE["claude"] in ("zu", "aus"): return self.aus(409, {"fehler": "Claude ist gerade zu"})
            claude(); ZUSTAND["claude"].append({"wer": "ich", "text": d.get("text", ""), "rtl": False}); ZUSTAND["denkt_bis"] = time.time() + 1.0
            return self.aus(202, {"ok": True})
        if p in ("/claude/uebernehmen", "/z/claude/ablehnen"):
            claude()
            for e in ZUSTAND["claude"]:
                if e.get("aenderung", {}).get("id") == d.get("aenderung"): e["aenderung"]["stand"] = "ja" if p == "/claude/uebernehmen" else "nein"
            return self.aus(200, {"ok": True})
        if p == "/z/claude/neu": ZUSTAND["claude"] = []; return self.aus(200, {"ok": True})
        if p == "/z/anki/antwort": ZUSTAND["anki"] += 1; return self.aus(200, {"ok": True})
        if p == "/z/anki/weglegen": ZUSTAND["anki"] += 1; return self.aus(200, {"ok": True})
        if p == "/z/anki/zurueck": ZUSTAND["anki"] = max(0, ZUSTAND["anki"] - 1); return self.aus(200, {"ok": True})
        if p == "/z/anki/klappen": return self.aus(200, {"ok": True})
        if p == "/z/anki/abgleich":
            if LAGE["fall"] == "voll": return self.aus(409, {"fehler": "Voller Abgleich nötig, bitte am Rechner"})
            return self.aus(200, {"ok": True, "stand": "2026-12-22T16:40"})
        if p == "/satz":
            time.sleep(0.2)
            if d.get("id") == DOKUMENTE[1]["id"]: return self.aus(409, {"fehler": "„" + DOKUMENTE[1]["name"] + "“ ist leer."})
            return self.aus(200, {"ok": True, "datei": "/tmp/x.pdf", "ordner": "o", "name": "x", "hinweis": "Fußnote ohne Gegenstück: 3" if d.get("stil") == "brief" else ""})
        if p == "/fachtexte/laden":
            if d.get("id") == "t2": return self.aus(404, {"fehler": "Diesen Text gibt es nicht mehr."})
            return self.aus(200, {"ok": True, "datei": "/tmp/x.pdf", "ordner": "o", "name": d.get("titel")})
        if p == "/z/wort":
            z = lambda *t: [{"text": x, "rtl": x[0] > "\u0600"} for x in t]
            grund = {"gesucht": d["wort"], "satz": "", "gestoert": False, "claude": True}
            if d["wort"][:1] > "\u0600": return self.aus(200, grund | {"wort": d["wort"], "zusatz": "ketâb", "zeilen": z("book", "letter, epistle"), "quelle": "Wiktionary, Persisch", "sprache": "fa"})
            if len(d["wort"]) < 4: return self.aus(200, grund | {"wort": d["wort"], "zusatz": "", "zeilen": [], "quelle": "", "sprache": "de"})
            return self.aus(200, grund | {"wort": "contention", "zusatz": "/kəntˈɛnʃən/  ·  Substantiv", "zeilen": z("Auseinandersetzung, Streit, Streitigkeit", "Behauptung, Vorbringen [jur.]", *(["Zeile"] * 20 if LAGE["fall"] == "voll" else [])), "quelle": "FreeDict, Englisch", "sprache": "en"})
        if p == "/wort/claude":
            if d.get("dokument") == "gesperrt": return self.aus(403, {"fehler": "Diesen Ordner liest Claude nicht."})
            time.sleep(0.2)
            return self.aus(200, {"wort": "contention", "zusatz": "", "zeilen": [{"text": "These, strittige Behauptung", "rtl": False}, {"text": "Hier die Behauptung, die der Autor gegen andere verteidigt, nicht der Streit selbst.", "rtl": False}], "quelle": "Claude, ohne Quelle", "sprache": "en", "karte": "These, strittige Behauptung", "gesucht": d["wort"], "satz": ""})
        if p == "/z/wort/karte": return self.aus(200, {"ok": True, "neu": d["wort"][:1] < "\u0600"})
        if p == "/z/persisch":
            if "fehler" in d["text"]: return self.aus(504, {"fehler": "Claude ist gerade nicht erreichbar."})
            time.sleep(0.2); return self.aus(200, {"text": "دلم برات تنگ شده"})
        if p == "/z/nachrichten/senden":
            if d["text"] == "kaputt": return self.aus(502, {"fehler": "Der Nachrichten-Server antwortet gerade nicht."})
            ZUSTAND["gesendet"].append({"id": f"$neu{len(ZUSTAND['gesendet'])}", "zeit": tag(datetime.date.today()) + "T09:20", "von": "", "ich": True, "art": "text", "text": d["text"], "rtl": d["text"][0] > "\u0600"})
            ZUSTAND["version"] += 1
            return self.aus(200, {"ok": True, "id": ZUSTAND["gesendet"][-1]["id"]})
        if p == "/ablegen": return self.aus(200, {"ok": True})
        self.aus(200, {"ok": True})


def starte(port=8877):
    s = ThreadingHTTPServer(("127.0.0.1", port), Bote)
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


if __name__ == "__main__":
    print("Attrappe auf http://127.0.0.1:8877")
    ThreadingHTTPServer(("127.0.0.1", 8877), Bote).serve_forever()
