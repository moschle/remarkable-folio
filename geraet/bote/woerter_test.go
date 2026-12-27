package main

import (
	"os"
	"strings"
	"testing"
)

const um = "This is one of the central con-\ntentions of the book. The claim that\nthe state was weak has been contested by many authors. It is not"

// Dieselben Fälle wie in zentrale/tests/test_nachschlag.py
func TestWortUndSatz(t *testing.T) {
	gleich := func(ist, soll string) {
		t.Helper()
		if ist != soll {
			t.Errorf("ist %q, soll %q", ist, soll)
		}
	}
	gleich(wortAus(" „ﬁnden“, "), "finden")
	for w, soll := range map[string]string{"con": "contentions", "tentions": "contentions", "claim": "claim", "contes": "contested", "fehlend": "fehlend"} {
		gleich(ganzes(w, um), soll)
	}
	gleich(satzUm("weak", um), "The claim that the state was weak has been contested by many authors.")
	gleich(satzUm("fehlt", um), "")
	gleich(satzUm("گاو", "او رفت. گاو در باغ بزرگ علف تازه می‌خورد و آرام بود. بعد خوابید."), "گاو در باغ بزرگ علف تازه می‌خورد و آرام بود.")
	for text, soll := range map[string]string{um: "en", "Die Gabe ist nicht nur ein Geschenk": "de", "c'est un des enjeux de la guerre": "fr", "Habermas": ""} {
		gleich(sprache("Habermas", text), soll)
	}
	gleich(schluessel("Straße Œuvre É"), "strasse oeuvre e")
}

// Mit dem echten Wörterbuch: FOLIO_WOERTER=/pfad/woerter.dat go test
func TestWoerterbuch(t *testing.T) {
	datei := os.Getenv("FOLIO_WOERTER")
	if datei == "" {
		t.Skip("FOLIO_WOERTER fehlt")
	}
	b := &woerterbuch{datei: datei}
	const de, en, fr, la = "Das ist der Satz mit dem Wort und nicht mehr", "this is the sentence with the word", "c'est le mot dans la phrase", "et in arcadia est non sed"
	for _, f := range []struct{ wort, um, soll, teil string }{
		{"contentions", en, "contention", ""}, {"went", en, "go", "gehen"}, {"studies", en, "study", ""}, {"l’enjeu", fr, "enjeu", ""}, {"parlait", fr, "parler", "sprechen"},
		{"regibus", la, "rex", "König"}, {"Heuchelei", de, "Heuchelei", "Vortäuschen"}, {"ging", de, "gehen", "fortbewegen"}, {"Bären", de, "Bär", ""},
		{"Häuser", de, "Haus", ""}, {"Gehen", de, "Gehen", ""}, {"abscheulichen", de, "abscheulich", ""}, {"کتاب‌ها", "", "کتاب‌ها", "book"}, {"باتک", "", "کتاب", "book"}, {"tentions", um, "contention", ""},
	} {
		r := b.schlage(f.wort, f.um)
		if r == nil {
			t.Errorf("%s: nichts gefunden", f.wort)
			continue
		}
		alles := ""
		for _, z := range r.Zeilen {
			alles += z["text"].(string) + "\n"
		}
		t.Logf("%s -> %s (%s, %s) %q", f.wort, r.Wort, r.Zusatz, r.Quelle, alles)
		if r.Wort != f.soll || !strings.Contains(alles, f.teil) {
			t.Errorf("%s: %s statt %s", f.wort, r.Wort, f.soll)
		}
	}
	if r := b.schlage("xyzzyq", en); r != nil {
		t.Error(r)
	}
	lo := "eine kollektive Heuchelei hereinfällt, die sich darauf versteht, die\nProbleme falsch darzustellen, um besser die abscheulichen Lö\nsungen zu rechtfertigen, die man für sie zur Anwendung bringt.\nDas heißt mit anderen Worten, dass die soge\nnannte Zivilisation und\nder Rest"
	for w, soll := range map[string]string{"Lö-": "Lösung", "sungen": "Lösung", "soge-": "sogenannt"} {
		if r := b.schlage(w, lo); r == nil || r.Wort != soll {
			t.Error(w, r)
		}
	}
}

func BenchmarkSchlage(b *testing.B) {
	w := &woerterbuch{datei: os.Getenv("FOLIO_WOERTER")}
	for b.Loop() {
		w.schlage("contentions", um)
	}
}
