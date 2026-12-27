package main

import (
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// Aus gesperrten Ordnern geht kein Wort an Claude; aus den eigenen Seiten (ohne Dokument) und aus freien Ordnern schon.
func TestWortClaude(t *testing.T) {
	var kam []string
	z := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		d, _ := io.ReadAll(r.Body)
		kam = append(kam, r.URL.Path+string(d))
		w.Write([]byte(`{}`))
	}))
	defer z.Close()
	dir := t.TempDir()
	os.WriteFile(filepath.Join(dir, "o.metadata"), []byte(`{"visibleName":"Unterlagen","type":"CollectionType","parent":""}`), 0o600)
	os.WriteFile(filepath.Join(dir, "a.metadata"), []byte(`{"visibleName":"Bescheid","type":"DocumentType","parent":"o"}`), 0o600)
	os.WriteFile(filepath.Join(dir, "b.metadata"), []byte(`{"visibleName":"Roman","type":"DocumentType","parent":""}`), 0o600)
	b := &bote{netz: z.Client(), dok: &dokumente{dir: dir}}
	b.e.Zentrale = z.URL
	for id, soll := range map[string]int{"a": 403, "fehlt": 403, "b": 200, "": 200} {
		w := httptest.NewRecorder()
		b.wortClaude(w, httptest.NewRequest("POST", "/wort/claude", strings.NewReader(`{"wort":"x","umfeld":"y","dokument":"`+id+`"}`)))
		if w.Code != soll {
			t.Errorf("%q: %d statt %d", id, w.Code, soll)
		}
	}
	if len(kam) != 2 || strings.Contains(kam[0], "dokument") {
		t.Fatal(kam)
	}
}

// Ohne Netz und bei einer trägen Zentrale kommt die Bedeutung vom Gerät, sonst von der Zentrale.
func TestWortOhneNetz(t *testing.T) {
	datei := os.Getenv("FOLIO_WOERTER")
	if datei == "" {
		t.Skip("FOLIO_WOERTER fehlt")
	}
	defer func(g time.Duration) { wortGeduld = g }(wortGeduld)
	wortGeduld = 200 * time.Millisecond
	warte, status := time.Duration(0), 200
	z := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		time.Sleep(warte)
		w.WriteHeader(status)
		w.Write([]byte(`{"wort":"fern"}`))
	}))
	defer z.Close()
	b := &bote{netz: z.Client(), woerter: &woerterbuch{datei: datei}, schlange: &schlange{}}
	b.e.Zentrale = z.URL
	frage := func(wort string) (int, string) {
		w := httptest.NewRecorder()
		r := httptest.NewRequest("POST", "/z/wort", strings.NewReader(`{"wort":"`+wort+`","umfeld":"this is the `+wort+` of the book"}`))
		r.SetPathValue("pfad", "wort")
		b.auftrag(w, r)
		return w.Code, w.Body.String()
	}
	soll := func(wort string, code int, teil string) {
		t.Helper()
		if c, s := frage(wort); c != code || !strings.Contains(s, teil) {
			t.Error(wort, c, s)
		}
	}
	soll("claims", 200, "fern")
	warte = 600 * time.Millisecond
	soll("claims", 200, "FreeDict")
	soll("xyzzyq", 200, "fern") // hier unbekannt: dann doch warten
	warte, status = 0, 502
	soll("claims", 200, "FreeDict")
	z.Close()
	soll("claims", 200, `"wort":"claim"`)
	soll("xyzzyq", 503, "erreichbar")
}
