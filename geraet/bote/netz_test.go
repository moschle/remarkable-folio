package main

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"testing"
)

// Die Warteschlange behält Aufträge über Ausfälle und Neustarts, wahrt die Reihenfolge und wiederholt nichts Unklares.
func TestSchlange(t *testing.T) {
	dir := t.TempDir()
	datei := filepath.Join(dir, "schlange.json")
	var gesendet []string
	status, fehler := 0, errors.New("kein Netz")
	senden := func(_ context.Context, w wartend) (int, []byte, error) {
		pfad, k := w.Pfad, w.Kennung
		if fehler != nil {
			return 0, nil, fehler
		}
		gesendet = append(gesendet, pfad+" "+k)
		if pfad == "post/antwort" && status == 502 {
			return 502, []byte(`{"fehler":"x","unklar":true}`), nil
		}
		return status, []byte(`{}`), nil
	}
	s := neueSchlange(datei, senden)
	s.dazu(wartend{Pfad: "post/antwort", Kennung: "k1", Daten: []byte(`{"id":"a","text":"b"}`)})
	s.dazu(wartend{Pfad: "anki/antwort", Kennung: "k2", Daten: []byte(`{}`)})
	s.leere()
	if s.laenge() != 2 || len(gesendet) != 0 {
		t.Fatal("ohne Netz muss alles warten")
	}
	// Neustart: die Aufträge sind noch da, mit derselben Kennung
	s = neueSchlange(datei, senden)
	fehler, status = nil, 503
	s.leere()
	if s.laenge() != 2 || len(gesendet) != 1 {
		t.Fatal("vorübergehender Fehler: vorne bleibt stehen, nichts überholt", gesendet)
	}
	// unklar gesendet: nie von selbst wiederholen, aber aufheben; der Rest geht in der Reihenfolge hinaus
	status = 502
	s.leere()
	if s.laenge() != 1 || gesendet[len(gesendet)-1] != "anki/antwort k2" || gesendet[1] != "post/antwort k1" {
		t.Fatal("unklare Mail darf nicht stehen bleiben oder wiederholt werden", gesendet, s.laenge())
	}
	if d, err := os.ReadFile(filepath.Join(dir, "abgelehnt.jsonl")); err != nil || len(d) == 0 {
		t.Fatal("abgelehnte Antwort muss aufgehoben werden")
	}
	status = 200
	s.leere()
	if s.laenge() != 0 || len(neueSchlange(datei, senden).liste) != 0 {
		t.Fatal("erledigt und gespeichert")
	}
	// Ein gestörtes Mailkonto (502) hält Anki und Kalender nicht auf; die Mails bleiben in ihrer Reihenfolge liegen
	gesendet = nil
	senden502 := func(_ context.Context, w wartend) (int, []byte, error) {
		gesendet = append(gesendet, w.Kennung)
		if w.Pfad == "post/gelesen" || w.Pfad == "post/neu" {
			return 502, []byte(`{"fehler":"Das Konto ist nicht erreichbar."}`), nil
		}
		return 200, []byte(`{}`), nil
	}
	s = neueSchlange(datei, senden502)
	for _, w := range []wartend{{Pfad: "post/gelesen", Kennung: "m1"}, {Pfad: "anki/antwort", Kennung: "a1"}, {Pfad: "post/neu", Kennung: "m2"}, {Pfad: "kalender", Kennung: "t1"}, {Pfad: "anki/antwort", Kennung: "a2"}} {
		s.dazu(w)
	}
	s.leere()
	if len(gesendet) != 4 || gesendet[0] != "m1" || gesendet[1] != "a1" || gesendet[2] != "t1" || gesendet[3] != "a2" || s.laenge() != 2 || s.liste[0].Kennung != "m1" || s.liste[1].Kennung != "m2" {
		t.Fatal("gestörter Bereich bleibt liegen, der Rest geht hinaus", gesendet, s.liste)
	}
	// Zurücknehmen streicht die jüngste wartende Anki-Antwort, nichts anderes
	s.dazu(wartend{Pfad: "anki/antwort", Kennung: "a3"})
	s.dazu(wartend{Pfad: "post/gelesen", Kennung: "m3"})
	if weg, hat := s.nimmLetzte("anki/antwort", "anki/weglegen"); weg != "a3" || !hat || s.laenge() != 3 || s.liste[2].Kennung != "m3" {
		t.Fatal("nimmLetzte", s.liste)
	}
	if weg, hat := s.nimmLetzte("anki/antwort"); weg != "" || hat {
		t.Fatal("nimmLetzte ohne wartende Antwort")
	}
}
