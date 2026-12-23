package main

import (
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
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
