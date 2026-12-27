package main

import (
	"net/http"
	"net/http/httptest"
	"slices"
	"testing"
)

func TestMerkbar(t *testing.T) {
	zentrale := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.Write([]byte("{}")) }))
	defer zentrale.Close()
	b := &bote{e: einstellung{Zentrale: zentrale.URL}, netz: zentrale.Client(), vorrat: &vorrat{dir: t.TempDir()}, schlange: &schlange{}}
	m := http.NewServeMux()
	m.HandleFunc("GET /z/{pfad...}", b.live)
	for pfad, soll := range map[string]bool{
		"nachrichten": true, "nachrichten/chat?id=a": true, "nachrichten/chat?id=a&vor=x": false,
		"nachrichten/warten?seit=3": false, "nachrichten/bild?id=a&nachricht=b": false, "kalender?von=x": true, "post?seite=1&suche=x": false,
	} {
		w := httptest.NewRecorder()
		m.ServeHTTP(w, httptest.NewRequest("GET", "/z/"+pfad, nil))
		if _, _, da := b.vorrat.hole(pfad); w.Code != 200 || da != soll {
			t.Error(pfad, w.Code, da)
		}
	}
}

func TestMailsVorholen(t *testing.T) {
	b := &bote{vorrat: &vorrat{dir: t.TempDir()}}
	b.vorrat.lege("post/mail?id=0-1-7", []byte(`{"alt":true}`))
	var gefragt []string
	hole := func(p string) ([]byte, bool) {
		gefragt = append(gefragt, p)
		switch p {
		case "post?seite=1":
			return []byte(`{"mails":[{"id":"0-1-7"},{"id":"a b/ü"}],"seiten":2}`), true
		case "post?seite=2":
			return []byte(`{"mails":[{"id":"0-1-5"}],"seiten":2}`), true
		}
		b.vorrat.lege(p, []byte(`{}`))
		return []byte(`{}`), true
	}
	b.mailsVorholen(hole)
	soll := []string{"post?seite=1", "post/mail?id=a%20b%2F%C3%BC", "post?seite=2", "post/mail?id=0-1-5"}
	if !slices.Equal(gefragt, soll) {
		t.Fatalf("gefragt %q", gefragt)
	}
	if d, _, _ := b.vorrat.hole("post/mail?id=0-1-7"); string(d) != `{"alt":true}` {
		t.Fatal("vorhandene Mail neu geholt")
	}
	gefragt = nil
	b.mailsVorholen(func(p string) ([]byte, bool) { gefragt = append(gefragt, p); return nil, false })
	if len(gefragt) != 1 {
		t.Fatalf("ohne Netz weitergefragt: %q", gefragt)
	}
}
