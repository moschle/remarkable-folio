// Bote: Vermittler auf dem reMarkable zwischen den Seiten und der Zentrale auf dem Heimserver.
package main

import (
	"bytes"
	"context"
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"io"
	"log"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
	_ "time/tzdata"
)

type einstellung struct {
	Zentrale   string `json:"zentrale"`
	Schluessel string `json:"schluessel"`
	Zertifikat string `json:"zertifikat"` // Pfad; nur diesem Zertifikat wird vertraut
}

type bote struct {
	e        einstellung
	netz     *http.Client
	vorrat   *vorrat
	schlange *schlange
	dok      *dokumente
	eingang  string
	portal   *portal
}

func main() {
	log.SetFlags(0)
	if o, err := time.LoadLocation("Europe/Berlin"); err == nil {
		time.Local = o // das Gerät läuft in UTC
	}
	basis := env("FOLIO", "/home/root/folio")
	b := &bote{
		vorrat:  &vorrat{dir: filepath.Join(basis, "daten", "vorrat")},
		dok:     &dokumente{dir: env("FOLIO_XOCHITL", "/home/root/.local/share/remarkable/xochitl"), sicherung: filepath.Join(basis, "sicherung")},
		eingang: filepath.Join(basis, "daten", "eingang"),
		portal:  neuesPortal(env("FOLIO_PRUEFSEITE", "http://detectportal.firefox.com/success.txt")),
	}
	roh, err := os.ReadFile(filepath.Join(basis, "bote.json"))
	if err != nil {
		log.Fatal(err)
	}
	if err := json.Unmarshal(roh, &b.e); err != nil {
		log.Fatal("bote.json ist unlesbar")
	}
	t := &http.Transport{MaxIdleConnsPerHost: 4, IdleConnTimeout: 30 * time.Second, TLSHandshakeTimeout: 5 * time.Second}
	if b.e.Zertifikat != "" {
		pem, err := os.ReadFile(b.e.Zertifikat)
		if err != nil {
			log.Fatal(err)
		}
		pool := x509.NewCertPool()
		pool.AppendCertsFromPEM(pem)
		t.TLSClientConfig = &tls.Config{RootCAs: pool, ServerName: "zentrale.folio"}
	}
	t.DialContext = kurzeWahl
	b.netz = &http.Client{Transport: t}
	b.schlange = neueSchlange(filepath.Join(basis, "daten", "schlange.json"), b.weiter)
	os.RemoveAll(b.eingang)
	os.MkdirAll(b.eingang, 0o700)
	go b.schlange.lauf()
	go b.vorholen()
	srv := &http.Server{Addr: env("FOLIO_ADRESSE", "127.0.0.1:8877"), Handler: b.wege(), ReadHeaderTimeout: 5 * time.Second}
	log.Fatal(srv.ListenAndServe())
}

func env(n, sonst string) string {
	if v := os.Getenv(n); v != "" {
		return v
	}
	return sonst
}

func (b *bote) wege() http.Handler {
	m := http.NewServeMux()
	m.HandleFunc("GET /z/{pfad...}", b.live)
	m.HandleFunc("POST /z/{pfad...}", b.auftrag)
	m.HandleFunc("GET /vorrat/{pfad...}", b.ausVorrat)
	m.HandleFunc("GET /stand", func(w http.ResponseWriter, r *http.Request) {
		s, _, err := b.weiter(r.Context(), "GET", "gesund", nil, "", 3*time.Second)
		antwort(w, 200, map[string]any{"netz": err == nil && s == 200, "wartet": b.schlange.laenge()})
	})
	m.HandleFunc("GET /dokumente", func(w http.ResponseWriter, r *http.Request) {
		l, err := b.dok.liste(30)
		if err != nil {
			fehler(w, 500, "Die Texte sind gerade nicht lesbar.")
			return
		}
		antwort(w, 200, l)
	})
	m.HandleFunc("GET /wlan", b.portal.lage)
	m.HandleFunc("GET /wlan/seite", b.portal.zeige)
	m.HandleFunc("POST /wlan/tat", b.portal.handle)
	m.HandleFunc("POST /claude/frage", b.frage)
	m.HandleFunc("POST /claude/uebernehmen", b.uebernehmen)
	m.HandleFunc("POST /ablegen", b.ablegen)
	m.HandleFunc("POST /fachtexte/laden", b.fachtextLaden)
	m.HandleFunc("GET /fachtexte/geladen", func(w http.ResponseWriter, r *http.Request) {
		m, err := b.dok.alle()
		if err != nil {
			fehler(w, 500, "Die Bibliothek ist gerade nicht lesbar.")
			return
		}
		namen := []string{}
		for _, e := range m {
			if e.Typ == "DocumentType" && !e.Deleted && e.Eltern != "trash" {
				namen = append(namen, e.Name)
			}
		}
		antwort(w, 200, namen)
	})
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		os.WriteFile("/tmp/folio-benutzt", nil, 0o600) // der Abgleich am Mac startet xochitl nur nach längerer Ruhe neu
		if r.Header.Get("Origin") != "" || !strings.HasPrefix(r.Host, "127.0.0.1:") {
			fehler(w, 403, "Nur für die Seiten auf dem Gerät.")
			return
		}
		r.Body = http.MaxBytesReader(w, r.Body, 4<<20)
		m.ServeHTTP(w, r)
	})
}

func antwort(w http.ResponseWriter, status int, o any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	json.NewEncoder(w).Encode(o)
}

func fehler(w http.ResponseWriter, status int, satz string) {
	antwort(w, status, map[string]string{"fehler": satz})
}

func ohneNetz(w http.ResponseWriter) { fehler(w, 503, "Gerade nicht erreichbar.") }

func roh(w http.ResponseWriter, status int, daten []byte) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	w.Write(daten)
}

func mitFrage(r *http.Request) string {
	p := r.PathValue("pfad")
	if r.URL.RawQuery != "" {
		p += "?" + r.URL.RawQuery
	}
	return p
}

// weiter schickt eine Anfrage an die Zentrale. err != nil heißt: nicht erreichbar.
func (b *bote) weiter(ctx context.Context, art, pfad string, daten []byte, kennung string, frist time.Duration) (int, []byte, error) {
	ctx, ab := context.WithTimeout(ctx, frist)
	defer ab()
	q, err := http.NewRequestWithContext(ctx, art, b.e.Zentrale+"/"+pfad, bytes.NewReader(daten))
	if err != nil {
		return 0, nil, err
	}
	q.Header.Set("Authorization", "Bearer "+b.e.Schluessel)
	if art == "POST" {
		q.Header.Set("Content-Type", "application/json")
		q.Header.Set("X-Kennung", kennung)
	}
	a, err := b.netz.Do(q)
	if err != nil {
		return 0, nil, err
	}
	defer a.Body.Close()
	d, err := io.ReadAll(io.LimitReader(a.Body, 64<<20))
	return a.StatusCode, d, err
}

func (b *bote) live(w http.ResponseWriter, r *http.Request) {
	p := mitFrage(r)
	s, d, err := b.weiter(r.Context(), "GET", p, nil, "", 25*time.Second)
	if err != nil {
		ohneNetz(w)
		return
	}
	if s == 200 {
		b.vorrat.lege(p, d)
		b.schlange.wecke()
	}
	roh(w, s, d)
}

func (b *bote) ausVorrat(w http.ResponseWriter, r *http.Request) {
	d, zeit, ok := b.vorrat.hole(mitFrage(r))
	if !ok {
		w.WriteHeader(204)
		return
	}
	w.Header().Set("X-Stand", zeit.Format("2006-01-02T15:04"))
	roh(w, 200, d)
}

var aufschiebbar = map[string]bool{"kalender": true, "post/antwort": true, "post/gelesen": true, "post/verschieben": true, "anki/antwort": true}

func (b *bote) auftrag(w http.ResponseWriter, r *http.Request) {
	p := r.PathValue("pfad")
	d, err := io.ReadAll(r.Body)
	if err != nil || !json.Valid(d) {
		fehler(w, 400, "Der Auftrag ist unlesbar.")
		return
	}
	k := kennung(r)
	if p == "anki/antwort" {
		b.vorrat.ohneKarte(d)
	}
	// Reihenfolge wahren: wartet schon etwas, stellt sich Neues hinten an.
	if aufschiebbar[p] && b.schlange.laenge() > 0 {
		b.schlange.dazu(p, k, d)
		b.schlange.wecke()
		antwort(w, 202, map[string]bool{"wartet": true})
		return
	}
	s, a, err := b.weiter(context.WithoutCancel(r.Context()), "POST", p, d, k, 60*time.Second)
	if err != nil || (aufschiebbar[p] && voruebergehend(s, a)) {
		if aufschiebbar[p] {
			b.schlange.dazu(p, k, d)
			b.schlange.wecke() // sonst schläft die Schlange bis zu einer Stunde weiter
			antwort(w, 202, map[string]bool{"wartet": true})
			return
		}
		ohneNetz(w)
		return
	}
	roh(w, s, a)
}

// Eine unklare Mail (vielleicht gesendet) darf nie von selbst wiederholt werden.
func voruebergehend(s int, a []byte) bool {
	var o struct {
		Unklar bool `json:"unklar"`
	}
	json.Unmarshal(a, &o)
	return !o.Unklar && (s == 502 || s == 503 || s == 504)
}

func (b *bote) frage(w http.ResponseWriter, r *http.Request) {
	var q struct {
		Text     string  `json:"text"`
		Dokument *string `json:"dokument"`
	}
	if json.NewDecoder(r.Body).Decode(&q) != nil {
		fehler(w, 400, "Die Frage ist unlesbar.")
		return
	}
	o := map[string]any{"text": q.Text, "dokument": nil}
	if q.Dokument != nil && *q.Dokument != "" {
		d, err := b.dok.seiten(*q.Dokument)
		if err != nil {
			fehler(w, 409, "Dieser Text ist nicht lesbar.")
			return
		}
		o["dokument"] = d
	}
	j, _ := json.Marshal(o)
	s, a, err := b.weiter(r.Context(), "POST", "claude/frage", j, kennung(r), 60*time.Second)
	if err != nil {
		ohneNetz(w)
		return
	}
	roh(w, s, a)
}

func (b *bote) uebernehmen(w http.ResponseWriter, r *http.Request) {
	var q struct {
		Aenderung string `json:"aenderung"`
	}
	if json.NewDecoder(r.Body).Decode(&q) != nil {
		fehler(w, 400, "Der Auftrag ist unlesbar.")
		return
	}
	ctx := context.WithoutCancel(r.Context())
	s, a, err := b.weiter(ctx, "GET", "claude", nil, "", 25*time.Second)
	if err != nil {
		ohneNetz(w)
		return
	}
	var v struct {
		Verlauf []struct {
			Aenderung *struct{ ID, Dokument, Seite string }
		}
	}
	if s != 200 || json.Unmarshal(a, &v) != nil {
		roh(w, s, a)
		return
	}
	for _, e := range v.Verlauf {
		if e.Aenderung == nil || e.Aenderung.ID != q.Aenderung {
			continue
		}
		dok, seite := e.Aenderung.Dokument, e.Aenderung.Seite
		alt, err := b.dok.seite(dok, seite)
		if err != nil {
			fehler(w, 409, "Dieser Text ist nicht lesbar.")
			return
		}
		j, _ := json.Marshal(map[string]any{"aenderung": q.Aenderung, "seite": map[string]any{"id": seite, "rm": alt}})
		s, a, err := b.weiter(ctx, "POST", "claude/uebernehmen", j, kennung(r), 60*time.Second)
		if err != nil {
			ohneNetz(w)
			return
		}
		var n struct {
			RM []byte `json:"rm"`
		}
		if s != 200 || json.Unmarshal(a, &n) != nil || len(n.RM) == 0 {
			roh(w, s, a)
			return
		}
		if err := b.dok.schreibe(dok, seite, alt, n.RM); err != nil {
			log.Print("Schreiben gescheitert: ", err)
			fehler(w, 409, "Der Text hat sich inzwischen geändert.")
			return
		}
		antwort(w, 200, map[string]bool{"ok": true})
		return
	}
	fehler(w, 404, "Diese Änderung gibt es nicht mehr.")
}

func (b *bote) ablegen(w http.ResponseWriter, r *http.Request) {
	var q struct {
		Mail   string `json:"mail"`
		Anhang int    `json:"anhang"`
		Ziel   string `json:"ziel"`
		Name   string `json:"name"`
	}
	if json.NewDecoder(r.Body).Decode(&q) != nil {
		fehler(w, 400, "Der Auftrag ist unlesbar.")
		return
	}
	ctx := context.WithoutCancel(r.Context())
	if q.Ziel != "remarkable" {
		j, _ := json.Marshal(map[string]any{"id": q.Mail, "nr": q.Anhang, "ziel": q.Ziel})
		s, a, err := b.weiter(ctx, "POST", "post/ablegen", j, kennung(r), 110*time.Second)
		if err != nil {
			ohneNetz(w)
			return
		}
		roh(w, s, a)
		return
	}
	s, a, err := b.weiter(ctx, "GET", "post/anhang?pdf=1&id="+url.QueryEscape(q.Mail)+"&nr="+strconv.Itoa(q.Anhang), nil, "", 110*time.Second)
	if err != nil {
		ohneNetz(w)
		return
	}
	if s != 200 {
		roh(w, s, a)
		return
	}
	b.eingelegt(w, q.Name, "", a)
}

// fachtextLaden holt ein Original vom Heimserver; die Seite reicht es an den Import von xochitl weiter.
func (b *bote) fachtextLaden(w http.ResponseWriter, r *http.Request) {
	var q struct {
		ID    string `json:"id"`
		Titel string `json:"titel"`
	}
	if json.NewDecoder(r.Body).Decode(&q) != nil {
		fehler(w, 400, "Der Auftrag ist unlesbar.")
		return
	}
	s, a, err := b.weiter(context.WithoutCancel(r.Context()), "GET", "fachtexte/datei?id="+url.QueryEscape(q.ID), nil, "", 170*time.Second)
	if err != nil {
		ohneNetz(w)
		return
	}
	if s != 200 {
		roh(w, s, a)
		return
	}
	ordner := ""
	if m, err := b.dok.alle(); err == nil {
		for id, e := range m {
			if e.Typ == "CollectionType" && e.Eltern == "" && !e.Deleted && e.Name == "Fachtexte" {
				ordner = id
			}
		}
	}
	b.eingelegt(w, q.Titel+".x", ordner, a)
}

// eingelegt legt eine Datei für den Import bereit.
func (b *bote) eingelegt(w http.ResponseWriter, name, ordner string, a []byte) {
	endung := ""
	switch {
	case bytes.HasPrefix(a, []byte("%PDF")):
		endung = ".pdf"
	case bytes.HasPrefix(a, []byte("PK")) && bytes.Contains(a[:min(len(a), 200)], []byte("application/epub+zip")):
		endung = ".epub"
	default:
		fehler(w, 422, "Das reMarkable kann diese Datei nicht öffnen.")
		return
	}
	dir := filepath.Join(b.eingang, strconv.FormatInt(time.Now().UnixNano(), 36))
	pfad := filepath.Join(dir, dateiname(name)+endung)
	if os.MkdirAll(dir, 0o700) != nil || os.WriteFile(pfad, a, 0o600) != nil {
		fehler(w, 500, "Auf dem Gerät ist kein Platz.")
		return
	}
	antwort(w, 200, map[string]any{"ok": true, "datei": pfad, "ordner": ordner, "name": dateiname(name)})
}

func dateiname(n string) string {
	n = strings.TrimSuffix(n, filepath.Ext(n))
	n = strings.Map(func(r rune) rune {
		if r < 32 || strings.ContainsRune(`/\:%?#`, r) {
			return ' '
		}
		return r
	}, n)
	n = strings.Trim(strings.Join(strings.Fields(n), " "), ". ")
	if z := []rune(n); len(z) > 80 {
		n = string(z[:80])
	}
	if n == "" {
		n = "Anhang"
	}
	return n
}
