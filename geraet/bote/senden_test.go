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

// Texte und PDFs gehen zusammen an die Zentrale, auch aus gesperrten Ordnern; ohne Netz wartet die fertige Mail samt Anhängen.
func TestMailSenden(t *testing.T) {
	const text, pdf, geheim, ordner = "00000000-0000-4000-8000-000000000001", "00000000-0000-4000-8000-000000000002", "00000000-0000-4000-8000-000000000003", "00000000-0000-4000-8000-000000000004"
	const blatt1 = "00000000-0000-4000-8000-00000000000a"
	dir := t.TempDir()
	schreib := func(name, inhalt string) {
		p := filepath.Join(dir, name)
		os.MkdirAll(filepath.Dir(p), 0o700)
		if err := os.WriteFile(p, []byte(inhalt), 0o600); err != nil {
			t.Fatal(err)
		}
	}
	schreib(text+".metadata", `{"visibleName":"Kapitel","type":"DocumentType","parent":"","lastModified":"2"}`)
	schreib(text+".content", `{"fileType":"notebook","cPages":{"pages":[{"id":"`+blatt1+`"}]}}`)
	schreib(text+"/"+blatt1+".rm", kopf+strings.Repeat(" ", 43-len(kopf))+"\x00\x00\x00\x00\x00\x00\x00\x07")
	schreib(pdf+".metadata", `{"visibleName":"Aufsatz","type":"DocumentType","parent":"","lastModified":"1","lastOpened":"5","lastOpenedPage":0}`)
	schreib(pdf+".pdf", "%PDF-1.4")
	schreib(pdf+".content", `{"fileType":"pdf","cPages":{"pages":[{"id":"`+blatt1+`","redir":{"value":0}},{"id":"`+text+`"},{"id":"`+ordner+`","redir":{"value":1},"deleted":{"value":1}}]}}`)
	schreib(pdf+"/"+blatt1+".rm", "tinte")
	schreib(geheim+".content", `{"fileType":"pdf","pages":["`+blatt1+`"]}`)
	schreib(geheim+".metadata", `{"visibleName":"Bescheid","type":"DocumentType","parent":"`+ordner+`","lastModified":"3"}`)
	schreib(geheim+".pdf", "%PDF-1.4")
	schreib(ordner+".metadata", `{"visibleName":"Verwaltung","type":"CollectionType","parent":""}`)

	var pfad string
	var kam struct {
		ID, An   string
		Anhaenge []struct {
			Name, Art string
			PDF       []byte
			Blaetter  []blatt
			Seiten    []seite
		}
	}
	z := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		pfad = r.URL.Path
		d, _ := io.ReadAll(r.Body)
		json.Unmarshal(d, &kam)
		w.Write([]byte(`{"ok":true}`))
	}))
	b := &bote{netz: z.Client(), dok: &dokumente{dir: dir}}
	b.e.Zentrale = z.URL
	b.schlange = neueSchlange(filepath.Join(dir, "s", "schlange.json"), b.reiche)
	b.post = filepath.Join(dir, "post")
	ruf := func(koerper string) int {
		r := httptest.NewRequest("POST", "/post/senden", strings.NewReader(koerper))
		w := httptest.NewRecorder()
		b.mailSenden(w, r)
		return w.Code
	}

	l, _ := b.dok.liste(9, true)
	if len(l) != 3 || l[0].ID != geheim || l[1].Art != "text" || l[2].Art != "pdf" || l[2].Groesse != 8 {
		t.Fatal("Auswahl:", l)
	}
	if l, _ = b.dok.liste(9, false); len(l) != 2 || l[0].ID != pdf || l[0].Art != "pdf" || l[1].ID != text {
		t.Fatal("Claude sieht nichts aus Verwaltung, zuletzt Geöffnetes zuerst:", l)
	}
	beide := `"anhaenge":[{"id":"` + text + `","art":"docx"},{"id":"` + pdf + `","art":"pdf"}]}`
	if s := ruf(`{"an":"a@b.de","text":"x",` + beide); s != 200 || pfad != "/post/neu" {
		t.Fatal(s, pfad)
	}
	if a := kam.Anhaenge; kam.An != "a@b.de" || len(a) != 2 || a[0].Name != "Kapitel" || a[0].Art != "docx" || len(a[0].Seiten) != 1 || string(a[1].PDF) != "%PDF-1.4" {
		t.Fatal(kam)
	}
	if bl := kam.Anhaenge[1].Blaetter; len(bl) != 3 || !bl[2].Weg || bl[0].PDF != 0 || string(bl[0].RM) != "tinte" || bl[1].PDF != -1 || bl[1].RM != nil {
		t.Fatal("Handschrift:", bl)
	}
	if _, err := b.dok.seiten(geheim, false); err == nil {
		t.Fatal("Claude darf Verwaltung nicht lesen")
	}
	if s := ruf(`{"id":"m1","text":"x",` + beide); s != 200 || pfad != "/post/antwort" || kam.ID != "m1" {
		t.Fatal(s, pfad)
	}
	if s := ruf(`{"an":"a@b.de","anhaenge":[{"id":"` + geheim + `"}]}`); s != 200 || len(kam.Anhaenge) != 1 || len(kam.Anhaenge[0].Blaetter) != 1 {
		t.Fatal("Verwaltung geht als Anhang mit:", s, kam)
	}
	z.Close()
	if s := ruf(`{"an":"a@b.de","text":"x",` + beide); s != 202 || b.schlange.laenge() != 1 {
		t.Fatal("ohne Netz muss die Mail warten:", s)
	}
	if l, _ := filepath.Glob(filepath.Join(b.post, "*")); len(l) != 1 {
		t.Fatal("nur die wartende Mail liegt noch auf der Platte:", l)
	}
	// Lehnt die Zentrale sie später ab, kommt der Entwurf zurück
	b.schlange.liste[0].Entwurf = json.RawMessage(`{"an":"a@b.de"}`)
	z = httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		d, _ := io.ReadAll(r.Body)
		if json.Unmarshal(d, &kam) != nil || len(kam.Anhaenge) != 2 {
			t.Error("Auftrag von der Platte unvollständig")
		}
		w.WriteHeader(422)
		w.Write([]byte(`{"fehler":"zu groß"}`))
	}))
	defer z.Close()
	b.e.Zentrale = z.URL
	b.schlange.leere()
	a := b.schlange.absagen()
	if l, _ := filepath.Glob(filepath.Join(b.post, "*")); len(l) != 0 || b.schlange.laenge() != 0 || len(a) != 1 || a[0].Satz != "zu groß" || string(a[0].Entwurf) != `{"an":"a@b.de"}` {
		t.Fatal(l, a)
	}
	b.schlange.erledigt(a[0].Kennung)
	if len(b.schlange.absagen()) != 0 {
		t.Fatal("Absage bleibt stehen")
	}
}

func TestSatz(t *testing.T) {
	const text, blatt1, ordner = "00000000-0000-4000-8000-000000000001", "00000000-0000-4000-8000-00000000000a", "00000000-0000-4000-8000-000000000004"
	dir := t.TempDir()
	os.MkdirAll(filepath.Join(dir, text), 0o700)
	for n, i := range map[string]string{
		ordner + ".metadata":        `{"visibleName":"Schreiben","type":"CollectionType","parent":""}`,
		text + ".metadata":          `{"visibleName":"` + strings.Repeat("ü", 90) + `","type":"DocumentType","parent":"` + ordner + `"}`,
		text + ".content":           `{"fileType":"notebook","cPages":{"pages":[{"id":"` + blatt1 + `"}]}}`,
		text + "/" + blatt1 + ".rm": "seite",
	} {
		os.WriteFile(filepath.Join(dir, n), []byte(i), 0o600)
	}
	var kam struct {
		Name, Stil string
		Seiten     []seite
	}
	status := 200
	z := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		json.NewDecoder(r.Body).Decode(&kam)
		w.WriteHeader(status)
		w.Write([]byte(`{"pdf":"JVBERi0x","stil":"Aufsatz","hinweis":"h","fehler":"nein"}`))
	}))
	b := &bote{netz: z.Client(), dok: &dokumente{dir: dir}, eingang: filepath.Join(dir, "ein")}
	b.e.Zentrale = z.URL
	ruf := func(id string) (int, map[string]any) {
		w := httptest.NewRecorder()
		b.satz(w, httptest.NewRequest("POST", "/satz", strings.NewReader(`{"id":"`+id+`","stil":"aufsatz"}`)))
		var o map[string]any
		json.Unmarshal(w.Body.Bytes(), &o)
		return w.Code, o
	}
	s, o := ruf(text)
	if s != 200 || o["ordner"] != ordner || o["hinweis"] != "h" || !strings.Contains(o["name"].(string), ", Aufsatz ") {
		t.Fatal(s, o)
	}
	if d, _ := os.ReadFile(o["datei"].(string)); string(d) != "%PDF-1" || filepath.Ext(o["datei"].(string)) != ".pdf" {
		t.Fatal(string(d))
	}
	if kam.Stil != "aufsatz" || len(kam.Seiten) != 1 || string(kam.Seiten[0].RM) != "seite" {
		t.Fatal(kam)
	}
	if s, _ := ruf(ordner); s != 409 {
		t.Fatal(s)
	}
	status = 422
	if s, o := ruf(text); s != 422 || o["fehler"] != "nein" {
		t.Fatal(s, o)
	}
	z.Close()
	if s, _ := ruf(text); s != 503 {
		t.Fatal(s)
	}
}
