package main

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

type probe struct {
	*ankiVorrat
	t   *testing.T
	nun time.Time
	n   int
}

func neueProbe(t *testing.T, p ankiPlan) *probe {
	a := neuerAnkiVorrat(t.TempDir())
	x := &probe{a, t, time.Unix(1_800_000_000, 0), 0}
	a.uhr = func() time.Time { return x.nun }
	a.plan = &p
	for _, k := range p.Karten {
		os.WriteFile(a.datei(k.ID, "f"), fmt.Appendf(nil, `{"id":%d,"frage":[],"antwort":[]}`, k.ID), 0o600)
		a.seiten[k.ID] = "f"
	}
	return x
}

func (x *probe) antworte(karte int64, note int) string {
	x.n++
	k := fmt.Sprint("k", x.n)
	x.tat("anki/antwort", k, fmt.Appendf(nil, `{"karte":%d,"note":%d}`, karte, note))
	return k
}

func (x *probe) soll(stapel string, ids string, neuZ, lern, wdh int) {
	x.t.Helper()
	var o struct {
		Karten []struct {
			ID     int64
			Stufen []string
		}
	}
	d, _ := json.Marshal(x.karten(stapel))
	json.Unmarshal(d, &o)
	ist := []string{}
	for _, k := range o.Karten {
		ist = append(ist, fmt.Sprint(k.ID))
		if len(k.Stufen) != 4 {
			x.t.Error("Stufen fehlen", k)
		}
	}
	var l struct{ Stapel []ankiZeile }
	d, _ = json.Marshal(x.liste())
	json.Unmarshal(d, &l)
	for _, s := range l.Stapel {
		if fmt.Sprint(s.ID) == stapel && (strings.Join(ist, " ") != ids || s.Neu != neuZ || s.Lernen != lern || s.Wiederholen != wdh) {
			x.t.Errorf("Karten %v statt %s, Zahlen %d %d %d statt %d %d %d", ist, ids, s.Neu, s.Lernen, s.Wiederholen, neuZ, lern, wdh)
		}
	}
}

func stapel(id int64, name string, neuH, wdhH, neuT, wdhT int, vergraben bool) ankiStapel {
	return ankiStapel{ankiZeile: ankiZeile{ID: id, Name: name}, NeuHeute: neuH, WdhHeute: wdhH, NeuTag: neuT, WdhTag: wdhT,
		Lern: []int64{60, 600}, Wieder: []int64{600}, Vergraben: [3]bool{vergraben, vergraben}}
}

// Mehrere Tage ohne Netz: Grenzen je Tag, Lernschritte, Unterstapel, Zurücknehmen, Neustart.
func TestAnkiOhneNetz(t *testing.T) {
	const nun, bis = 1_800_000_000, 1_800_000_000 + 36000
	k := func(id, stapel, notiz int64, art int, ab int64) ankiKarte {
		return ankiKarte{ID: id, Stapel: stapel, Notiz: notiz, Art: art, Ab: ab, F: "f"}
	}
	x := neueProbe(t, ankiPlan{Bis: bis, Stapel: []ankiStapel{stapel(1, "A", 2, 9, 1, 9, false), stapel(2, "A::B", 1, 9, 1, 9, false)},
		Karten: []ankiKarte{k(10, 1, 10, wiederholung, 0), k(11, 1, 11, neu, 0), k(12, 1, 12, neu, 0), k(13, 1, 13, neu, 0),
			k(20, 2, 20, wiederholung, 0), k(21, 2, 21, wiederholung, bis), k(22, 2, 22, neu, 0)}})
	x.soll("1", "11 10 12 20", 2, 0, 2)
	x.soll("2", "22 20", 1, 0, 1)
	x.antworte(11, 1)                   // nochmal: in einer Minute, bis dahin am Ende der Reihe
	x.soll("1", "10 12 20 11", 1, 1, 2) // eine neue ist verbraucht
	x.nun = x.nun.Add(2 * time.Minute)
	x.soll("1", "11 10 12 20", 1, 1, 2)
	x.antworte(11, 3) // zweiter Schritt, zehn Minuten
	x.antworte(10, 3)
	z := x.antworte(20, 1) // vergessen: zehn Minuten
	x.soll("1", "12 11 20", 1, 2, 0)
	x.zurueck(z)
	x.soll("1", "20 12 11", 1, 1, 1) // die zurückgenommene steht vorn
	x.antworte(20, 1)
	// Neustart des Boten
	b := neuerAnkiVorrat(x.dir)
	if len(b.taten) != len(x.taten) || len(b.seiten) != len(x.seiten) {
		t.Fatal("Neustart", len(b.taten), len(b.seiten))
	}
	x.nun = x.nun.Add(11 * time.Minute)
	x.antworte(11, 3) // fertig gelernt
	x.antworte(20, 3)
	x.antworte(12, 4)
	x.soll("1", "", 0, 0, 0)
	x.nun = time.Unix(bis+5, 0) // nächster Tag: eine neue je Stapel, die Wiederholung von heute
	x.soll("1", "13 21", 1, 0, 1)
	x.tat("anki/weglegen", "w1", []byte(`{"karte":21,"art":"zurueckstellen"}`))
	x.tat("anki/weglegen", "w2", []byte(`{"karte":13,"art":"aussetzen"}`))
	x.soll("1", "22", 1, 0, 0)
	x.nun = x.nun.Add(24 * time.Hour)
	x.soll("1", "22 21", 1, 0, 1)
	if x.karten("5") != nil || x.karten("") != nil {
		t.Error("fremder Stapel")
	}
}

func TestAnkiGeschwister(t *testing.T) {
	x := neueProbe(t, ankiPlan{Bis: 1_800_036_000, Stapel: []ankiStapel{stapel(1, "A", 9, 9, 9, 9, true)}, Karten: []ankiKarte{
		{ID: 1, Stapel: 1, Notiz: 7, Art: wiederholung}, {ID: 2, Stapel: 1, Notiz: 7, Art: neu}, {ID: 3, Stapel: 1, Notiz: 8, Art: neu}}})
	x.soll("1", "3 1", 1, 0, 1)
	x.antworte(1, 3)
	x.soll("1", "3", 1, 0, 0)
	x.nun = x.nun.Add(24 * time.Hour)
	x.soll("1", "2 3", 2, 0, 0)
}

func TestSchritt(t *testing.T) {
	s := &ankiStapel{Lern: []int64{60, 600}, Wieder: []int64{600}}
	for _, f := range []struct {
		k          ankiKarte
		note, rest int
		in         int64
	}{{ankiKarte{Art: neu}, 1, 2, 60}, {ankiKarte{Art: neu}, 2, 2, 330}, {ankiKarte{Art: neu}, 3, 1, 600}, {ankiKarte{Art: neu}, 4, 0, 0},
		{ankiKarte{Art: lernend, Rest: 1}, 3, 0, 0}, {ankiKarte{Art: lernend, Rest: 1}, 2, 1, 600}, {ankiKarte{Art: wiederholung}, 1, 1, 600},
		{ankiKarte{Art: wiederholung}, 3, 0, 0}, {ankiKarte{Art: lernend, Nochmal: true, Rest: 1}, 2, 1, 900}} {
		if in, rest := schritt(&f.k, s, f.note); in != f.in || rest != f.rest {
			t.Error(f, in, rest)
		}
	}
	if s := stufenVon(&ankiKarte{Art: neu}, s); strings.Join(s, ",") != "<1 Min.,<6 Min.,<10 Min.," {
		t.Error(s)
	}
}

// Der Plan kommt, Kartenseiten nur einmal; eine Antwort während des Holens verwirft ihn; ohne Netz gilt der Vorrat.
func TestAnkiHolen(t *testing.T) {
	var inhalt, plaene atomic.Int32
	var b *bote
	stoere := false
	z := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.Path {
		case "/anki/plan":
			plaene.Add(1)
			if stoere {
				b.anki.tat("anki/antwort", "mitten", []byte(`{"karte":1,"note":3}`))
			}
			w.Write([]byte(`{"bis":4000000000,"stand":null,"stapel":[{"id":5,"name":"A","kurz":"A","neu_heute":9,"frei":true}],"karten":[{"id":1,"stapel":5,"notiz":1,"f":"x"},{"id":2,"stapel":5,"notiz":2,"f":"y"},{"id":3,"stapel":5,"notiz":3,"f":"z"}]}`))
		case "/anki/inhalt":
			inhalt.Add(1)
			if strings.Contains(r.URL.RawQuery, "1") { // die Zeit reicht nicht für alle
				w.Write([]byte(`{"karten":{"1":{"id":1,"frage":[],"antwort":[]},"2":null}}`))
			} else {
				w.Write([]byte(`{"karten":{"3":{"id":3,"frage":[],"antwort":[]}}}`))
			}
		}
	}))
	defer z.Close()
	b = &bote{e: einstellung{Zentrale: z.URL}, netz: z.Client(), anki: neuerAnkiVorrat(t.TempDir()), schlange: &schlange{}}
	if !b.holeAnki(context.Background()) || inhalt.Load() != 2 {
		t.Fatal("holen", inhalt.Load())
	}
	da := func() string { d, _ := json.Marshal(b.anki.karten("5")); return string(d) }
	if s := da(); !strings.Contains(s, `"id":1`) || strings.Contains(s, `"id":2`) || !strings.Contains(s, `"id":3`) {
		t.Fatal(s)
	}
	if !b.holeAnki(context.Background()) || inhalt.Load() != 2 {
		t.Fatal("unveränderte Seiten nicht noch einmal holen", inhalt.Load())
	}
	stoere = true
	if b.holeAnki(context.Background()) || strings.Contains(da(), `"id":1`) {
		t.Fatal("ein Plan von vor der Antwort darf sie nicht aufheben")
	}
	stoere = false
	vorher := plaene.Load()
	b.schlange.liste = []wartend{{Pfad: "anki/antwort"}}
	b.anki.unterwegs(1)
	if b.holeAnki(context.Background()) || plaene.Load() != vorher {
		t.Fatal("solange Antworten warten, kein Plan")
	}
}
