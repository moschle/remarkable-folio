package main

import (
	"context"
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

// wort schlägt nach: bei der Zentrale, ohne Netz oder wenn sie auf sich warten lässt im Wörterbuch auf dem Gerät.
func (b *bote) wort(w http.ResponseWriter, r *http.Request, d []byte) {
	var q struct {
		Wort   string `json:"wort"`
		Umfeld string `json:"umfeld"`
	}
	json.Unmarshal(d, &q)
	hier := make(chan *wortfund, 1)
	go func() { hier <- b.woerter.schlage(q.Wort, q.Umfeld) }()
	if b.weg != nil && (b.weg.ebenZu() || !b.weg.imNetz()) {
		if f := <-hier; f != nil {
			antwort(w, 200, f)
		} else {
			ohneNetz(w)
		}
		return
	}
	type erg struct {
		s   int
		a   []byte
		err error
	}
	dort := make(chan erg, 1)
	ctx, k := context.WithoutCancel(r.Context()), kennung(r)
	go func() {
		s, a, err := b.weiter(ctx, "POST", "wort", d, k, 20*time.Second)
		dort <- erg{s, a, err}
	}()
	geduld := time.After(wortGeduld)
	for {
		select {
		case e := <-dort:
			if e.err == nil && !voruebergehend(e.s, e.a) {
				roh(w, e.s, e.a)
			} else if f := <-hier; f != nil {
				antwort(w, 200, f)
			} else {
				ohneNetz(w)
			}
			return
		case <-geduld:
			if f := <-hier; f != nil {
				antwort(w, 200, f)
				return
			}
			hier <- nil
			geduld = nil
		}
	}
}

var wortGeduld = 5 * time.Second
