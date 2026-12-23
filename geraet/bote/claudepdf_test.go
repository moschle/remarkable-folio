package main

import (
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestClaudePDF(t *testing.T) {
	const pdf, geheim, ordner = "00000000-0000-4000-8000-000000000002", "00000000-0000-4000-8000-000000000003", "00000000-0000-4000-8000-000000000004"
	const s1, s2, s3 = "00000000-0000-4000-8000-00000000000a", "00000000-0000-4000-8000-00000000000b", "00000000-0000-4000-8000-00000000000c"
	dir := t.TempDir()
	schreib := func(name, inhalt string) {
		p := filepath.Join(dir, name)
		os.MkdirAll(filepath.Dir(p), 0o700)
		if err := os.WriteFile(p, []byte(inhalt), 0o600); err != nil {
			t.Fatal(err)
		}
	}
	block := func(art string) string {
		return kopf + strings.Repeat(" ", 43-len(kopf)) + "\x00\x00\x00\x00\x00\x00\x00" + art
	}
	schreib(pdf+".metadata", `{"visibleName":"Aufsatz","type":"DocumentType","parent":"","lastModified":"1"}`)
	schreib(pdf+".pdf", "%PDF-1.4")
	schreib(pdf+".content", `{"fileType":"pdf","cPages":{"lastOpened":{"value":"`+s3+`"},"pages":[
		{"id":"`+s3+`","idx":{"value":"bc"},"redir":{"value":2}},{"id":"`+s1+`","idx":{"value":"ba"},"redir":{"value":0}},
		{"id":"`+s2+`","idx":{"value":"bb"},"redir":{"value":1},"deleted":{"value":1}}]}}`)
	schreib(pdf+"/"+s1+".rm", block("\x03"))
	schreib(pdf+"/"+s3+".rm", block("\x01")) // aufgeschlagen, aber leer
	schreib(geheim+".metadata", `{"visibleName":"Bescheid","type":"DocumentType","parent":"`+ordner+`","lastModified":"3"}`)
	schreib(geheim+".pdf", "%PDF-1.4")
	schreib(geheim+".content", `{"fileType":"pdf"}`)
	schreib(ordner+".metadata", `{"visibleName":"Verwaltung","type":"CollectionType","parent":""}`)

	da, hinauf, gefragt := false, 0, 0
	var kam struct{ Dokument pdfDokument }
	z := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		d, _ := io.ReadAll(r.Body)
		switch r.Method + r.URL.Path {
		case "GET/claude/pdf":
			antwort(w, 200, map[string]bool{"da": da})
		case "PUT/claude/pdf":
			if string(d) != "%PDF-1.4" || !strings.HasPrefix(r.URL.Query().Get("stand"), pdf+"_8-") {
				t.Error("falsches PDF:", string(d), r.URL)
			}
			da, hinauf = true, hinauf+1
			antwort(w, 200, map[string]bool{"ok": true})
		case "POST/claude/frage":
			gefragt++
			json.Unmarshal(d, &kam)
			antwort(w, 202, map[string]bool{"ok": true})
		}
	}))
	defer z.Close()
	b := &bote{netz: z.Client(), dok: &dokumente{dir: dir}}
	b.e.Zentrale = z.URL
	ruf := func(f http.HandlerFunc, koerper string) int {
		w := httptest.NewRecorder()
		f(w, httptest.NewRequest("POST", "/", strings.NewReader(koerper)))
		return w.Code
	}
	for range 2 {
		if s := ruf(b.frage, `{"text":"x","dokument":"`+pdf+`"}`); s != 202 {
			t.Fatal(s)
		}
	}
	d := kam.Dokument
	if hinauf != 1 || d.Hier != 2 || len(d.Blaetter) != 3 || d.Blaetter[0].RM == nil || !d.Blaetter[1].Weg || d.Blaetter[2].RM != nil || d.Blaetter[2].PDF != 2 {
		t.Fatal(hinauf, d)
	}
	if l := b.dok.notizseiten(pdf); len(l) != 1 || l[0] != s1 {
		t.Fatal("Seiten mit Notizen:", l)
	}
	if l := b.dok.notizseiten("../" + pdf); len(l) != 0 {
		t.Fatal(l)
	}
	if s := ruf(b.frage, `{"text":"x","dokument":"`+geheim+`"}`); s != 409 || gefragt != 2 || hinauf != 1 {
		t.Fatal("Verwaltung bleibt gesperrt:", s, gefragt, hinauf)
	}
	if s := ruf(b.claudeBereit, `{"dokument":"`+geheim+`"}`); s != 403 {
		t.Fatal("Verwaltung bleibt gesperrt:", s)
	}
}
