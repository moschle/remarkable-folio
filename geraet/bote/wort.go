package main

import (
	"encoding/json"
	"net/http"
	"time"
)

// wortClaude reicht ein nachgeschlagenes Wort samt Satz an Claude weiter, aber nichts aus gesperrten Ordnern.
func (b *bote) wortClaude(w http.ResponseWriter, r *http.Request) {
	var q struct {
		Wort     string `json:"wort"`
		Umfeld   string `json:"umfeld"`
		Dokument string `json:"dokument"`
	}
	if json.NewDecoder(r.Body).Decode(&q) != nil {
		fehler(w, 400, "Die Frage ist unlesbar.")
		return
	}
	if q.Dokument != "" {
		m, err := b.dok.alle()
		if err != nil || !frei(m, q.Dokument, false) {
			fehler(w, 403, "Diesen Ordner liest Claude nicht.")
			return
		}
	}
	j, _ := json.Marshal(map[string]string{"wort": q.Wort, "umfeld": q.Umfeld})
	s, a, err := b.weiter(r.Context(), "POST", "wort/claude", j, kennung(r), 55*time.Second)
	if err != nil {
		ohneNetz(w)
		return
	}
	roh(w, s, a)
}
