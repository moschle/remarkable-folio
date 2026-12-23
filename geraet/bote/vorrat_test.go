package main

import (
	"net/http"
	"net/http/httptest"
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
