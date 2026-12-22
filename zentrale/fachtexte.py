"""Volltextsuche über Fachtexte (PDF, TXT, MD) und, falls vorhanden, MemPalace."""
import logging
import os
import re
import sqlite3
import threading
from contextlib import closing
from pathlib import Path

import pypdf

log = logging.getLogger("zentrale.fachtexte")
logging.getLogger("pypdf").setLevel(logging.CRITICAL)
ARTEN = {".pdf", ".txt", ".md"}
GESPERRT = "verwaltung-eingang"
FUELL = set("aber als auch auf aus bei das dass dem den der des die durch ein eine einem einen einer eines für gibt "
            "hat ich ihr ist kann man mit nach nicht oder sich sie sind über und von war was welche welcher welches "
            "wer werden wie wird wurde zu zum zur the and for from that with what which how".split())


def worte(frage: str) -> list[str]:
    alle = list(dict.fromkeys(w.lower() for w in re.findall(r"\w{3,}", frage)))
    return [w for w in alle if w not in FUELL][:12] or alle[:12]


class Fachtexte:
    def __init__(self, ordner: Path, db: Path, alle_sekunden=600):
        self.ordner, self.db, self.alle = ordner, db, alle_sekunden
        self.sperre, self.halt = threading.Lock(), threading.Event()
        with closing(self._verbinde()) as c, c:
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("CREATE TABLE IF NOT EXISTS dateien(pfad TEXT PRIMARY KEY, stand TEXT)")
            c.execute("CREATE VIRTUAL TABLE IF NOT EXISTS seiten USING fts5(titel, text, seite UNINDEXED,"
                      " pfad UNINDEXED, tokenize='unicode61 remove_diacritics 2')")

    def _verbinde(self):
        return sqlite3.connect(self.db, timeout=30)

    def starten(self):
        threading.Thread(target=self._laufen, name="fachtexte", daemon=True).start()

    def _laufen(self):
        while not self.halt.is_set():
            try:
                with self.sperre:
                    self._abgleichen()
            except Exception as e:
                log.error("Index der Fachtexte: %s", type(e).__name__)
            self.halt.wait(self.alle)

    def _dateien(self):
        return self.dateien(self.ordner, ARTEN)

    @staticmethod
    def dateien(ordner, arten):
        wurzel = ordner.resolve()
        if not wurzel.is_dir() or GESPERRT in wurzel.parts:
            return
        for p in sorted(wurzel.rglob("*")):
            echt = p.resolve()
            if (p.suffix.lower() in arten and not p.name.startswith(".") and echt.is_file()
                    and echt.is_relative_to(wurzel) and GESPERRT not in echt.parts):
                yield p, f"{echt.stat().st_mtime_ns}:{echt.stat().st_size}"

    def _abgleichen(self):
        da = {str(p): stand for p, stand in self._dateien()}
        with closing(self._verbinde()) as c:
            bekannt = dict(c.execute("SELECT pfad, stand FROM dateien"))
            for pfad in bekannt.keys() - da.keys():
                with c:
                    c.execute("DELETE FROM seiten WHERE pfad=?", (pfad,))
                    c.execute("DELETE FROM dateien WHERE pfad=?", (pfad,))
            for pfad, stand in da.items():
                if self.halt.is_set():
                    return
                if bekannt.get(pfad) == stand:
                    continue
                try:
                    seiten = list(self._lies(Path(pfad)))
                except Exception as e:
                    log.warning("Ein Fachtext ist nicht lesbar: %s", type(e).__name__)
                    seiten = []
                with c:
                    c.execute("DELETE FROM seiten WHERE pfad=?", (pfad,))
                    c.executemany("INSERT INTO seiten(titel, text, seite, pfad) VALUES(?,?,?,?)",
                                  [(Path(pfad).stem, text, seite, pfad) for seite, text in seiten])
                    c.execute("INSERT OR REPLACE INTO dateien VALUES(?,?)", (pfad, stand))

    def _lies(self, pfad: Path):
        if pfad.suffix.lower() == ".pdf":
            leser = pypdf.PdfReader(pfad)
            try:
                namen = leser.page_labels
            except Exception:
                namen = []
            for n, seite in enumerate(leser.pages, 1):
                if self.halt.is_set():
                    raise InterruptedError
                try:
                    text = seite.extract_text() or ""
                except Exception:
                    continue
                name = namen[n - 1] if n <= len(namen) else str(n)
                ort = f"PDF-Seite {n}" if name == str(n) else f"Seite {name} (PDF-Seite {n})"
                if text := self._glatt(text):
                    yield ort, text
        else:
            text = pfad.read_text("utf-8", errors="replace")
            for n, i in enumerate(range(0, len(text), 3000), 1):
                if teil := self._glatt(text[i:i + 3000]):
                    yield f"Abschnitt {n}", teil

    @staticmethod
    def _glatt(text):
        text = text.encode("utf-8", "replace").decode("utf-8").replace("\0", "")
        text = re.sub(r"(?<=\w)[-\u00ad]\n(?=[a-zäöüß])", "", text)
        return re.sub(r"\s+", " ", text).strip()

    def da(self) -> bool:
        return next(self._dateien(), None) is not None

    def suchen(self, frage: str, hoechstens=6) -> str:
        # Frisch abgelegtes gleich mitnehmen; läuft der erste Aufbau noch, nicht darauf warten
        fertig = self.sperre.acquire(timeout=5)
        if fertig:
            try:
                self._abgleichen()
            finally:
                self.sperre.release()
        w = worte(frage)
        funde = []
        with closing(self._verbinde()) as c:
            anzahl = c.execute("SELECT count(*) FROM dateien").fetchone()[0]
            for binde in (" AND ", " OR ") if w else ():
                funde = c.execute(
                    "SELECT titel, seite, text, snippet(seiten, 1, '', '', '', 8) FROM seiten WHERE seiten MATCH ?"
                    " ORDER BY bm25(seiten, 2.0, 1.0) LIMIT ?",
                    (binde.join(f'"{x}"*' for x in w), hoechstens)).fetchall()
                if len(funde) >= 3:
                    break
        hinweis = "" if fertig else "Der Index wird noch aufgebaut, Treffer können fehlen.\n\n"
        if not funde:
            return hinweis + (f"Keine Treffer in {anzahl} Fachtexten." if anzahl else "Es liegen keine Fachtexte vor.")
        return hinweis + "\n\n".join(f"Titel: {t}\nOrt: {s}\n{self._ausschnitt(text, stelle)}"
                                     for t, s, text, stelle in funde)

    @staticmethod
    def _ausschnitt(text, stelle, davor=500, danach=1000):
        p = max(text.find(stelle), 0)
        a, b = max(p - davor, 0), p + danach
        return ("… " if a else "") + text[a:b] + (" …" if b < len(text) else "")


class MemPalace:
    """Auszug aus MemPalace, den der Mac liefert: Tabelle texte(text, bereich, quelle), ohne Verwaltung und Zugangsdaten."""

    def __init__(self, datei: Path):
        self.datei = datei

    def da(self) -> bool:
        return self.datei.is_file()

    def lege(self, daten: bytes):
        self.datei.parent.mkdir(parents=True, exist_ok=True)
        neu = self.datei.with_suffix(".teil")
        neu.write_bytes(daten)
        try:
            with closing(self._verbinde(neu)) as c:
                c.execute("SELECT text, bereich, quelle FROM texte LIMIT 1").fetchone()
        except sqlite3.Error:
            neu.unlink()
            raise ValueError("kein Auszug aus MemPalace") from None
        os.replace(neu, self.datei)

    @staticmethod
    def _verbinde(datei):
        return sqlite3.connect(f"{datei.resolve().as_uri()}?mode=ro", uri=True, timeout=10)

    def suchen(self, frage: str, hoechstens=6) -> str:
        w = worte(frage)
        funde = []
        with closing(self._verbinde(self.datei)) as c:
            for binde in (" AND ", " OR ") if w else ():
                funde = c.execute(
                    "SELECT bereich, quelle, text, snippet(texte, 0, '', '', '', 8) FROM texte WHERE texte MATCH ?"
                    " ORDER BY bm25(texte, 1.0, 1.0, 2.0) LIMIT ?", (binde.join(f'"{x}"*' for x in w), hoechstens)).fetchall()
                if len(funde) >= 3:
                    break
        return "\n\n".join(f"Ort: {b}, {q}\n{Fachtexte._ausschnitt(t, stelle, 400, 800)}" for b, q, t, stelle in funde) \
            or "Keine Treffer."
