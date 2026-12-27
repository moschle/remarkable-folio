// Bote: Vermittler auf dem reMarkable zwischen den Seiten und der Zentrale auf dem Heimserver.
package main

import (
	"bufio"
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
	"sync"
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
	post     string // fertige Mails, solange sie unterwegs sind oder warten
	portal   *portal

	tippen       string // Stand der Tippübungen, bleibt auf dem Gerät
	tippenSperre sync.Mutex
	entwuerfe    string // angefangene Mails, Fragen, Nachrichten: überstehen einen Neustart von xochitl
	pdfSperre    sync.Mutex
	weg          *heimweg
	anki         *ankiVorrat
	woerter      *woerterbuch
	texte        string // welche Fassung jedes Textes die Zentrale schon hat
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
	b.weg = &heimweg{tls: t.TLSClientConfig, direkt: kurzeWahl, tunnel: "127.0.0.1:8878", eingerichtet: filepath.Join(basis, "daten", "tunnel", "ziel"),
		vorsprung: 1500 * time.Millisecond, imNetz: imNetz}
	b.weg.an(t)
	b.netz = &http.Client{Transport: t}
	b.schlange = neueSchlange(filepath.Join(basis, "daten", "schlange.json"), b.reiche)
	b.post = filepath.Join(basis, "daten", "post")
	b.tippen = filepath.Join(basis, "daten", "tippen.json")
	b.entwuerfe = filepath.Join(basis, "daten", "entwuerfe.json")
	b.texte = filepath.Join(basis, "daten", "texte.json")
	b.anki = neuerAnkiVorrat(filepath.Join(basis, "daten", "anki"))
	b.schlange.geleert = func(bereich string) {
		if bereich == "anki" {
			b.anki.wecke()
		}
	}
	b.woerter = &woerterbuch{datei: env("FOLIO_WOERTER", filepath.Join(basis, "woerter.dat"))}
	b.raeumePost()
	os.RemoveAll(b.eingang)
	os.MkdirAll(b.eingang, 0o700)
	go b.schlange.lauf()
	go b.vorholen()
	go b.ankiLauf()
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
	m.HandleFunc("GET /abgelehnt", func(w http.ResponseWriter, r *http.Request) { antwort(w, 200, b.schlange.absagen()) })
	m.HandleFunc("POST /abgelehnt/weg", func(w http.ResponseWriter, r *http.Request) {
		var q struct {
			Kennung string `json:"kennung"`
		}
		if json.NewDecoder(r.Body).Decode(&q) != nil {
			fehler(w, 400, "Der Auftrag ist unlesbar.")
			return
		}
		b.schlange.erledigt(q.Kennung)
		antwort(w, 200, map[string]bool{"ok": true})
	})
	m.HandleFunc("GET /dokumente", func(w http.ResponseWriter, r *http.Request) {
		l, err := b.dok.liste(500, r.URL.Query().Get("pdf") == "1")
		if err != nil {
			fehler(w, 500, "Die Texte sind gerade nicht lesbar.")
			return
		}
		antwort(w, 200, l)
	})
	m.HandleFunc("GET /notizseiten", func(w http.ResponseWriter, r *http.Request) {
		antwort(w, 200, b.dok.notizseiten(r.URL.Query().Get("id")))
	})
	m.HandleFunc("GET /tippen", func(w http.ResponseWriter, r *http.Request) {
		d, err := os.ReadFile(b.tippen)
		if err != nil || !json.Valid(d) {
			d = []byte("{}")
		}
		roh(w, 200, d)
	})
	m.HandleFunc("POST /tippen", func(w http.ResponseWriter, r *http.Request) {
		d, err := io.ReadAll(r.Body)
		if err != nil || len(d) > 256<<10 || !json.Valid(d) || !bytes.HasPrefix(d, []byte("{")) {
			fehler(w, 400, "Der Übungsstand ist unlesbar.")
			return
		}
		b.tippenSperre.Lock()
		defer b.tippenSperre.Unlock()
		if os.WriteFile(b.tippen+".neu", d, 0o600) != nil || os.Rename(b.tippen+".neu", b.tippen) != nil {
			fehler(w, 500, "Auf dem Gerät ist kein Platz.")
			return
		}
		antwort(w, 200, map[string]bool{"ok": true})
	})
	m.HandleFunc("GET /entwuerfe", func(w http.ResponseWriter, r *http.Request) {
		d, err := os.ReadFile(b.entwuerfe)
		if err != nil || !json.Valid(d) {
			d = []byte("{}")
		}
		roh(w, 200, d)
	})
	m.HandleFunc("POST /entwuerfe", func(w http.ResponseWriter, r *http.Request) {
		var q struct {
			Bereich string          `json:"bereich"`
			Inhalt  json.RawMessage `json:"inhalt"`
		}
		d, err := io.ReadAll(io.LimitReader(r.Body, 2<<20))
		if err != nil || len(d) >= 2<<20 || json.Unmarshal(d, &q) != nil || q.Bereich == "" {
			fehler(w, 400, "Der Entwurf ist unlesbar.")
			return
		}
		b.tippenSperre.Lock()
		defer b.tippenSperre.Unlock()
		alle := map[string]json.RawMessage{}
		if a, err := os.ReadFile(b.entwuerfe); err == nil {
			json.Unmarshal(a, &alle)
		}
		if len(q.Inhalt) == 0 || string(q.Inhalt) == "null" {
			delete(alle, q.Bereich)
		} else {
			alle[q.Bereich] = q.Inhalt
		}
		neu, _ := json.Marshal(alle)
		if schreibeSicher(b.entwuerfe, neu, 0o600) != nil {
			fehler(w, 500, "Auf dem Gerät ist kein Platz.")
			return
		}
		antwort(w, 200, map[string]bool{"ok": true})
	})
	m.HandleFunc("GET /wlan", b.portal.lage)
	m.HandleFunc("GET /wlan/seite", b.portal.zeige)
	m.HandleFunc("POST /wlan/tat", b.portal.handle)
	m.HandleFunc("POST /claude/frage", b.frage)
	m.HandleFunc("POST /claude/bereit", b.claudeBereit)
	m.HandleFunc("POST /wort/claude", b.wortClaude)
	m.HandleFunc("POST /claude/uebernehmen", b.uebernehmen)
	m.HandleFunc("POST /ablegen", b.ablegen)
	m.HandleFunc("POST /post/senden", b.mailSenden)
	m.HandleFunc("POST /satz", b.satz)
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
	return b.rufe(ctx, art, pfad, bytes.NewReader(daten), nil, kennung, frist)
}

// reiche schickt einen Auftrag, große Mails direkt von der Platte.
func (b *bote) reiche(ctx context.Context, w wartend) (int, []byte, error) {
	if w.Datei == "" {
		return b.weiter(ctx, "POST", w.Pfad, w.Daten, w.Kennung, fristFuer(w.groesse()))
	}
	f, err := os.Open(w.Datei)
	if err != nil {
		return 500, []byte(`{"fehler":"Der Anhang ist nicht mehr da."}`), nil
	}
	defer f.Close()
	return b.rufe(ctx, "POST", w.Pfad, f, func() (io.ReadCloser, error) { return os.Open(w.Datei) }, w.Kennung, fristFuer(w.groesse()))
}

func (b *bote) rufe(ctx context.Context, art, pfad string, koerper io.Reader, neu func() (io.ReadCloser, error), kennung string, frist time.Duration) (int, []byte, error) {
	ctx, ab := context.WithTimeout(ctx, frist)
	defer ab()
	q, err := http.NewRequestWithContext(ctx, art, b.e.Zentrale+"/"+pfad, koerper)
	if err != nil {
		return 0, nil, err
	}
	if f, ok := koerper.(*os.File); ok {
		i, err := f.Stat()
		if err != nil {
			return 0, nil, err
		}
		q.ContentLength, q.GetBody = i.Size(), neu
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
	if b.weg != nil && b.weg.ebenZu() { // der Vorrat läuft im Hintergrund weiter und merkt, wenn das Netz zurück ist
		ohneNetz(w)
		return
	}
	// Warten noch Antworten, zeigte die Zentrale diese Karten noch einmal: erst sie hinaus, sonst gilt der Vorrat
	istAnki := b.anki != nil && (r.PathValue("pfad") == "anki" || r.PathValue("pfad") == "anki/karten")
	if istAnki && !b.schlange.wartetBisLeer("anki", 4*time.Second, func() bool { return b.weg != nil && b.weg.ebenZu() }) {
		ohneNetz(w)
		return
	}
	s, d, err := b.weiter(r.Context(), "GET", p, nil, "", 25*time.Second)
	if err != nil {
		ohneNetz(w)
		return
	}
	if s == 200 && istAnki {
		if b.anki.aelter(10 * time.Minute) {
			b.anki.wecke()
		}
		b.schlange.wecke()
	} else if s == 200 {
		if merkbar(r) {
			b.vorrat.lege(p, d)
		}
		b.schlange.wecke()
	}
	roh(w, s, d)
}

// merkbar: Abfragen, die jedes Mal anders heißen oder nie aus dem Vorrat gelesen werden, blieben sonst liegen.
func merkbar(r *http.Request) bool {
	if r.URL.Query().Get("suche") != "" {
		return false
	}
	switch r.PathValue("pfad") {
	case "nachrichten/warten", "nachrichten/bild":
		return false
	case "nachrichten/chat":
		return r.URL.Query().Get("vor") == ""
	}
	return true
}

func (b *bote) ausVorrat(w http.ResponseWriter, r *http.Request) {
	if p := r.PathValue("pfad"); b.anki != nil && (p == "anki" || p == "anki/karten") {
		var o any
		if p == "anki" {
			o = b.anki.liste()
		} else {
			o = b.anki.karten(r.URL.Query().Get("stapel"))
		}
		if o == nil {
			w.WriteHeader(204)
			return
		}
		antwort(w, 200, o)
		return
	}
	d, zeit, ok := b.vorrat.hole(mitFrage(r))
	if !ok {
		w.WriteHeader(204)
		return
	}
	w.Header().Set("X-Stand", zeit.Format("2006-01-02T15:04"))
	roh(w, 200, d)
}

var aufschiebbar = map[string]bool{"kalender": true, "post/antwort": true, "post/neu": true, "post/gelesen": true, "post/verschieben": true, "anki/antwort": true, "anki/weglegen": true, "wort/karte": true}

func (b *bote) auftrag(w http.ResponseWriter, r *http.Request) {
	p := r.PathValue("pfad")
	d, err := io.ReadAll(r.Body)
	if err != nil || !json.Valid(d) {
		fehler(w, 400, "Der Auftrag ist unlesbar.")
		return
	}
	k := kennung(r)
	if b.anki != nil && bereich(p) == "anki" {
		b.anki.unterwegs(1)
		defer b.anki.unterwegs(-1)
		if p == "anki/antwort" || p == "anki/weglegen" {
			b.anki.tat(p, k, d)
		}
	}
	if p == "wort" {
		b.wort(w, r, d)
		return
	}
	// Diese Wege haben eigene Routen, die gesperrte Ordner prüfen
	if p == "wort/claude" || p == "claude/frage" || p == "claude/uebernehmen" || p == "claude/bereit" {
		fehler(w, 404, "Nicht gefunden.")
		return
	}
	// Die letzte Antwort wartet noch: dann wird sie hier gestrichen. Die Zentrale nähme sonst die Karte davor zurück.
	if p == "anki/zurueck" {
		if weg, hat := b.schlange.nimmLetzte("anki/antwort", "anki/weglegen"); weg != "" {
			b.anki.zurueck(weg)
			antwort(w, 200, map[string]bool{"ok": true})
			return
		} else if hat {
			fehler(w, 423, "Die Antwort ist gerade unterwegs.") // gleich noch einmal
			return
		}
	}
	if s := b.gibAb(w, r, wartend{Pfad: p, Kennung: k, Daten: d}); p == "anki/zurueck" && s == 200 {
		b.anki.zurueck("")
		b.anki.wecke()
	}
}

// gibAb reicht einen Auftrag weiter; ohne Netz wartet er, wenn er warten darf. Zurück kommt der Status für die Seite.
func (b *bote) gibAb(w http.ResponseWriter, r *http.Request, o wartend) int {
	// Reihenfolge wahren: wartet schon etwas, stellt sich Neues hinten an. Beim Lernen ohne Netz wartet auch die erste
	// Antwort sofort, statt erst einen Weg zu suchen.
	ohne := b.weg != nil && b.weg.zu.Load() != 0 && (bereich(o.Pfad) == "anki" || o.Pfad == "wort/karte")
	if aufschiebbar[o.Pfad] && (ohne || b.schlange.laenge() > 0) {
		b.schlange.dazu(o)
		b.schlange.wecke()
		antwort(w, 202, map[string]bool{"wartet": true})
		return 202
	}
	s, a, err := b.reiche(context.WithoutCancel(r.Context()), o)
	if err != nil || (aufschiebbar[o.Pfad] && voruebergehend(s, a)) {
		if aufschiebbar[o.Pfad] {
			b.schlange.dazu(o)
			b.schlange.wecke() // sonst schläft die Schlange bis zu einer Stunde weiter
			antwort(w, 202, map[string]bool{"wartet": true})
			return 202
		}
		ohneNetz(w)
		return 503
	}
	if o.Datei != "" {
		os.Remove(o.Datei)
	}
	roh(w, s, a)
	return s
}

// Große Anhänge brauchen unterwegs länger: eine Minute und je 100 kB eine Sekunde.
func fristFuer(n int) time.Duration {
	return time.Minute + time.Duration(n/100_000)*time.Second
}

// raeumePost wirft Reste weg, auf die kein wartender Auftrag mehr zeigt (etwa nach einem Stromausfall).
func (b *bote) raeumePost() {
	da := map[string]bool{}
	for _, w := range b.schlange.liste {
		da[w.Datei] = true
	}
	l, _ := filepath.Glob(filepath.Join(b.post, "mail-*.json"))
	for _, f := range l {
		if !da[f] {
			os.Remove(f)
		}
	}
}

const maxAnhang = 18 << 20 // wie in der Zentrale

// mailSenden hängt Texte und PDFs vom Gerät an eine neue Mail (an, betreff) oder an eine Antwort (id).
func (b *bote) mailSenden(w http.ResponseWriter, r *http.Request) {
	var q struct {
		ID       string `json:"id"`
		An       string `json:"an"`
		Betreff  string `json:"betreff"`
		Text     string `json:"text"`
		Anhaenge []struct {
			ID  string `json:"id"`
			Art string `json:"art"`
		} `json:"anhaenge"`
		Alle    bool            `json:"alle"`   // allen antworten
		Weiter  string          `json:"weiter"` // diese Mail weiterleiten, mit ihren Anhängen Nr. Mit
		Mit     []int           `json:"mit"`
		Entwurf json.RawMessage `json:"entwurf"`
	}
	if json.NewDecoder(r.Body).Decode(&q) != nil {
		fehler(w, 400, "Der Auftrag ist unlesbar.")
		return
	}
	// Der Auftrag entsteht auf der Platte: der Bote darf nur wenig Speicher belegen
	os.MkdirAll(b.post, 0o700)
	f, err := os.CreateTemp(b.post, "mail-*.json")
	if err != nil {
		fehler(w, 500, "Auf dem Gerät ist kein Platz.")
		return
	}
	behalten := false
	defer func() {
		f.Close()
		if !behalten {
			os.Remove(f.Name())
		}
	}()
	aus := bufio.NewWriter(f)
	p, o := "post/neu", map[string]any{"an": q.An, "betreff": q.Betreff, "text": q.Text}
	if q.Weiter != "" {
		o["weiter"], o["mit"] = q.Weiter, q.Mit
	}
	if q.ID != "" {
		p, o = "post/antwort", map[string]any{"id": q.ID, "text": q.Text, "alle": q.Alle}
	}
	d, _ := json.Marshal(o)
	aus.Write(d[:len(d)-1])
	aus.WriteString(`,"anhaenge":[`)
	summe := 0
	for i, a := range q.Anhaenge {
		m, err := b.dok.erlaubt(a.ID, true)
		if err != nil {
			fehler(w, 409, "Ein Anhang ist nicht mehr da.")
			return
		}
		if i > 0 {
			aus.WriteByte(',')
		}
		d, _ := json.Marshal(map[string]string{"name": m.Name, "art": a.Art})
		aus.Write(d[:len(d)-1])
		if s, err := os.Stat(b.dok.pdf(a.ID)); err == nil {
			if summe += int(s.Size()); summe > maxAnhang {
				fehler(w, 422, "Die Anhänge sind zusammen größer als 18 MB.")
				return
			}
			bl, err := b.dok.blaetter(a.ID)
			if err == nil {
				err = b.dok.schreibePDF(aus, a.ID, bl)
			}
			if err != nil {
				fehler(w, 409, "„"+m.Name+"“ ist nicht lesbar.")
				return
			}
		} else {
			d, err := b.dok.seiten(a.ID, true)
			if err != nil || len(d.Seiten) == 0 {
				fehler(w, 409, "„"+m.Name+"“ ist leer.")
				return
			}
			j, _ := json.Marshal(d.Seiten)
			aus.WriteString(`,"seiten":`)
			aus.Write(j)
		}
		aus.WriteByte('}')
	}
	aus.WriteString("]}")
	if err := aus.Flush(); err != nil {
		fehler(w, 500, "Auf dem Gerät ist kein Platz.")
		return
	}
	behalten = true
	b.gibAb(w, r, wartend{Pfad: p, Kennung: kennung(r), Datei: f.Name(), Entwurf: q.Entwurf})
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
	if q.Dokument != nil && strings.HasPrefix(*q.Dokument, "lexikon:") {
		o["dokument"] = map[string]string{"id": *q.Dokument} // den Artikel hat die Zentrale selbst
	} else if q.Dokument != nil && *q.Dokument != "" {
		var d any
		m, err := b.dok.erlaubt(*q.Dokument, false)
		if i, weg := os.Stat(b.dok.pdf(*q.Dokument)); err == nil && weg == nil {
			if i.Size() > groesstesPDF {
				fehler(w, 422, "Dieses PDF ist größer als 60 MB.")
				return
			}
			var s int
			var a []byte
			if s, a, err = b.pdfHinauf(r.Context(), *q.Dokument); err != nil {
				ohneNetz(w)
				return
			}
			if s != 200 {
				roh(w, s, a)
				return
			}
			d, err = b.pdfFrage(*q.Dokument, m)
		} else if err == nil {
			d, err = b.dok.seiten(*q.Dokument, false)
		}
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
		j, _ := json.Marshal(map[string]any{"aenderung": q.Aenderung, "probe": true, "seite": map[string]any{"id": seite, "rm": alt}})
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
		// Erst jetzt gilt der Vorschlag als übernommen. Kommt die Meldung nicht an, wartet sie in der Schlange.
		o := wartend{Pfad: "claude/uebernommen", Kennung: kennung(r) + "-u", Daten: json.RawMessage(`{"aenderung":` + strconv.Quote(q.Aenderung) + `}`)}
		if s, a, err := b.reiche(ctx, o); err != nil || voruebergehend(s, a) {
			b.schlange.dazu(o)
			b.schlange.wecke()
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
	if len(a) >= 64<<20 { // weiter() liest höchstens so viel: die Datei wäre abgeschnitten
		fehler(w, 422, "Dieser Text ist größer als 64 MB.")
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

// satz lässt einen Text vom Gerät als PDF setzen und legt es für den Import in denselben Ordner bereit.
func (b *bote) satz(w http.ResponseWriter, r *http.Request) {
	var q struct {
		ID   string `json:"id"`
		Stil string `json:"stil"`
	}
	if json.NewDecoder(r.Body).Decode(&q) != nil {
		fehler(w, 400, "Der Auftrag ist unlesbar.")
		return
	}
	m, err := b.dok.erlaubt(q.ID, true) // ohne KI, deshalb auch aus den gesperrten Ordnern, wie bei Mailanhängen
	if err != nil {
		fehler(w, 409, "Dieser Text ist nicht mehr da.")
		return
	}
	d, err := b.dok.seiten(q.ID, true)
	if err != nil || len(d.Seiten) == 0 {
		fehler(w, 409, "„"+m.Name+"“ ist leer.")
		return
	}
	j, _ := json.Marshal(map[string]any{"name": m.Name, "stil": q.Stil, "seiten": d.Seiten})
	s, a, err := b.weiter(context.WithoutCancel(r.Context()), "POST", "satz", j, kennung(r), 170*time.Second)
	if err != nil {
		ohneNetz(w)
		return
	}
	if s != 200 {
		roh(w, s, a)
		return
	}
	var f struct {
		PDF     []byte `json:"pdf"`
		Stil    string `json:"stil"`
		Hinweis string `json:"hinweis"`
	}
	if json.Unmarshal(a, &f) != nil {
		fehler(w, 502, "Das PDF ist nicht angekommen.")
		return
	}
	name := []rune(m.Name) // jede Fassung trägt ihre Zeit, dateiname() kürzt bei 80 Zeichen
	if len(name) > 50 {
		name = name[:50]
	}
	b.eingelegt(w, string(name)+", "+f.Stil+" "+time.Now().Format("02.01. 15.04.05")+".x", m.Eltern, f.PDF, f.Hinweis)
}

// eingelegt legt eine Datei für den Import bereit.
func (b *bote) eingelegt(w http.ResponseWriter, name, ordner string, a []byte, hinweis ...string) {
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
	antwort(w, 200, map[string]any{"ok": true, "datei": pfad, "ordner": ordner, "name": dateiname(name), "hinweis": strings.Join(hinweis, " ")})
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
