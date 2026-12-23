package main

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"time"
)

const groesstesPDF = 60 << 20

// pdfStand kennzeichnet die Fassung eines PDFs: Kennung, Größe, Änderungszeit.
func (d *dokumente) pdfStand(id string) (string, int64, error) {
	i, err := os.Stat(d.pdf(id))
	if err != nil {
		return "", 0, err
	}
	return fmt.Sprintf("%s_%x-%x", id, i.Size(), i.ModTime().UnixMilli()), i.Size(), nil
}

// pdfHinauf bringt das PDF zur Zentrale, wenn sie diese Fassung noch nicht hat. Der Aufrufer hat den Ordner geprüft.
func (b *bote) pdfHinauf(ctx context.Context, id string) (int, []byte, error) {
	b.pdfSperre.Lock() // die Vorarbeit beim Auswählen und die Frage selbst nicht doppelt
	defer b.pdfSperre.Unlock()
	stand, groesse, err := b.dok.pdfStand(id)
	if err != nil {
		return 409, []byte(`{"fehler":"Dieses PDF ist nicht lesbar."}`), nil
	}
	s, a, err := b.weiter(ctx, "GET", "claude/pdf?stand="+stand, nil, "", 25*time.Second)
	if err != nil || s != 200 {
		return s, a, err
	}
	var o struct {
		Da bool `json:"da"`
	}
	if json.Unmarshal(a, &o); o.Da {
		return s, a, nil
	}
	f, err := os.Open(b.dok.pdf(id))
	if err != nil {
		return 409, []byte(`{"fehler":"Dieses PDF ist nicht lesbar."}`), nil
	}
	defer f.Close()
	return b.rufe(ctx, "PUT", "claude/pdf?stand="+stand, f, func() (io.ReadCloser, error) { return os.Open(b.dok.pdf(id)) }, "", fristFuer(int(groesse)))
}

type pdfDokument struct {
	ID       string  `json:"id"`
	Name     string  `json:"name"`
	PDF      string  `json:"pdf"`
	Hier     int     `json:"hier"`
	Blaetter []blatt `json:"blaetter"`
}

// pdfFrage beschreibt das PDF für eine Frage: Fassung, aufgeschlagene Seite und was darauf geschrieben ist.
func (b *bote) pdfFrage(id string, m meta) (*pdfDokument, error) {
	stand, _, err := b.dok.pdfStand(id)
	if err != nil {
		return nil, err
	}
	l, err := b.dok.blaetter(id)
	if err != nil {
		return nil, err
	}
	zahl := 0
	for i := range l {
		if !l[i].Weg {
			zahl++
		}
		if l[i].datei != "" && hatBlock(l[i].datei, markiert, strich, getippt) {
			if l[i].RM, err = os.ReadFile(l[i].datei); err != nil {
				return nil, err
			}
		}
	}
	return &pdfDokument{id, m.Name, stand, b.dok.aufgeschlagen(id, m, zahl), l}, nil
}

// claudeBereit schickt das ausgewählte PDF schon hinauf, während die Frage noch getippt wird.
func (b *bote) claudeBereit(w http.ResponseWriter, r *http.Request) {
	var q struct {
		Dokument string `json:"dokument"`
	}
	if json.NewDecoder(r.Body).Decode(&q) != nil {
		fehler(w, 400, "Die Auswahl ist unlesbar.")
		return
	}
	if _, err := b.dok.erlaubt(q.Dokument, false); err != nil {
		fehler(w, 403, "Diesen Ordner liest Claude nicht.")
		return
	}
	if _, g, err := b.dok.pdfStand(q.Dokument); err == nil && g <= groesstesPDF {
		go b.pdfHinauf(context.WithoutCancel(r.Context()), q.Dokument)
	}
	antwort(w, 202, map[string]bool{"ok": true})
}
