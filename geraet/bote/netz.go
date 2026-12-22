package main

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"log"
	"net"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"
)

var waehler = net.Dialer{Timeout: 3 * time.Second, KeepAlive: 15 * time.Second}

func kurzeWahl(ctx context.Context, netz, adr string) (net.Conn, error) {
	return waehler.DialContext(ctx, netz, adr)
}

func kennung(r *http.Request) string {
	if k := r.Header.Get("X-Kennung"); k != "" {
		return k
	}
	b := make([]byte, 16)
	rand.Read(b)
	return hex.EncodeToString(b)
}

// schreibeSicher ersetzt eine Datei in einem Schritt.
func schreibeSicher(pfad string, d []byte, rechte os.FileMode) error {
	f, err := os.CreateTemp(filepath.Dir(pfad), ".neu-*")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	_, err = f.Write(d)
	if err == nil {
		err = f.Chmod(rechte)
	}
	if err == nil {
		err = f.Sync()
	}
	if e := f.Close(); err == nil {
		err = e
	}
	if err != nil {
		return err
	}
	return os.Rename(f.Name(), pfad)
}

// ---- Vorrat: letzter Stand jeder Abfrage

type vorrat struct {
	mu  sync.Mutex
	dir string
}

func (v *vorrat) datei(p string) string {
	s := sha256.Sum256([]byte(p))
	art, _, _ := strings.Cut(p, "?")
	return filepath.Join(v.dir, strings.ReplaceAll(art, "/", "-")+"-"+hex.EncodeToString(s[:8]))
}

func (v *vorrat) lege(p string, d []byte) {
	if len(d) > 4<<20 {
		return
	}
	v.mu.Lock()
	defer v.mu.Unlock()
	os.MkdirAll(v.dir, 0o700)
	if err := schreibeSicher(v.datei(p), d, 0o600); err != nil {
		log.Print("Vorrat: ", err)
	}
}

func (v *vorrat) hole(p string) ([]byte, time.Time, bool) {
	v.mu.Lock()
	defer v.mu.Unlock()
	f := v.datei(p)
	d, err := os.ReadFile(f)
	i, err2 := os.Stat(f)
	if err != nil || err2 != nil {
		return nil, time.Time{}, false
	}
	return d, i.ModTime(), true
}

// ohneKarte nimmt eine beantwortete Karte aus dem Vorrat, damit sie ohne Netz nicht doppelt kommt.
func (v *vorrat) ohneKarte(auftrag []byte) {
	var a struct {
		Karte json.RawMessage `json:"karte"`
	}
	if json.Unmarshal(auftrag, &a) != nil {
		return
	}
	v.mu.Lock()
	defer v.mu.Unlock()
	l, _ := filepath.Glob(filepath.Join(v.dir, "anki-karten-*"))
	for _, f := range l {
		d, err := os.ReadFile(f)
		var o map[string]json.RawMessage
		var karten []json.RawMessage
		if err != nil || json.Unmarshal(d, &o) != nil || json.Unmarshal(o["karten"], &karten) != nil {
			continue
		}
		rest := make([]json.RawMessage, 0, len(karten))
		for _, k := range karten {
			var i struct {
				ID json.RawMessage `json:"id"`
			}
			json.Unmarshal(k, &i)
			if string(i.ID) != string(a.Karte) {
				rest = append(rest, k)
			}
		}
		if len(rest) < len(karten) {
			o["karten"], _ = json.Marshal(rest)
			j, _ := json.Marshal(o)
			schreibeSicher(f, j, 0o600)
		}
	}
}

// raeume wirft weg, was drei Wochen niemand gebraucht hat.
func (v *vorrat) raeume() {
	l, _ := filepath.Glob(filepath.Join(v.dir, "*"))
	for _, f := range l {
		if i, err := os.Stat(f); err == nil && time.Since(i.ModTime()) > 21*24*time.Hour {
			os.Remove(f)
		}
	}
}

func (b *bote) vorholen() {
	hole := func(p string) ([]byte, bool) {
		s, d, err := b.weiter(context.Background(), "GET", p, nil, "", 40*time.Second)
		if err == nil && s == 200 {
			b.vorrat.lege(p, d)
			return d, true
		}
		return nil, err == nil
	}
	for {
		time.Sleep(10 * time.Second)
		t := time.Now()
		mo := t.AddDate(0, 0, -(int(t.Weekday())+6)%7)
		tag := func(n int) string { return mo.AddDate(0, 0, n).Format("2006-01-02") }
		_, da := hole("kalender?von=" + tag(0) + "&bis=" + tag(6))
		if da {
			hole("kalender?von=" + tag(7) + "&bis=" + tag(13))
			hole("post?seite=1")
			if d, _ := hole("anki"); d != nil {
				var a struct {
					Stapel []struct {
						ID json.RawMessage `json:"id"`
					} `json:"stapel"`
				}
				json.Unmarshal(d, &a)
				for _, s := range a.Stapel {
					hole("anki/karten?stapel=" + url.QueryEscape(strings.Trim(string(s.ID), `"`)))
				}
			}
			b.vorrat.raeume()
			b.schlange.wecke()
		}
		time.Sleep(20 * time.Minute)
	}
}

// ---- Warteschlange: Aufträge ohne Netz

type wartend struct {
	Pfad    string          `json:"pfad"`
	Kennung string          `json:"kennung"`
	Daten   json.RawMessage `json:"daten"`
}

type schlange struct {
	mu     sync.Mutex
	datei  string
	liste  []wartend
	glocke chan struct{}
	senden func(context.Context, string, string, []byte, string, time.Duration) (int, []byte, error)
}

func neueSchlange(datei string, senden func(context.Context, string, string, []byte, string, time.Duration) (int, []byte, error)) *schlange {
	s := &schlange{datei: datei, senden: senden, glocke: make(chan struct{}, 1)}
	os.MkdirAll(filepath.Dir(datei), 0o700)
	if d, err := os.ReadFile(datei); err == nil {
		json.Unmarshal(d, &s.liste)
	}
	return s
}

func (s *schlange) merke() {
	d, _ := json.Marshal(s.liste)
	if err := schreibeSicher(s.datei, d, 0o600); err != nil {
		log.Print("Warteschlange: ", err)
	}
}

func (s *schlange) dazu(p, k string, d []byte) {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.liste = append(s.liste, wartend{p, k, d})
	s.merke()
}

func (s *schlange) laenge() int {
	s.mu.Lock()
	defer s.mu.Unlock()
	return len(s.liste)
}

func (s *schlange) wecke() {
	select {
	case s.glocke <- struct{}{}:
	default:
	}
}

func (s *schlange) lauf() {
	for {
		pause := time.Hour
		if s.laenge() > 0 {
			pause = time.Minute
		}
		select {
		case <-s.glocke:
		case <-time.After(pause):
		}
		s.leere()
	}
}

func (s *schlange) leere() {
	for {
		s.mu.Lock()
		if len(s.liste) == 0 {
			s.mu.Unlock()
			return
		}
		w := s.liste[0]
		s.mu.Unlock()
		st, a, err := s.senden(context.Background(), "POST", w.Pfad, w.Daten, w.Kennung, 60*time.Second)
		if err != nil || voruebergehend(st, a) || st == 401 {
			return
		}
		if st >= 400 {
			log.Printf("Auftrag %s abgelehnt: %d", w.Pfad, st)
			s.verworfen(w, st)
		}
		s.mu.Lock()
		s.liste = s.liste[1:]
		s.merke()
		s.mu.Unlock()
	}
}

// Abgelehnte Aufträge (etwa eine Mailantwort) gehen nicht verloren.
func (s *schlange) verworfen(w wartend, st int) {
	f, err := os.OpenFile(filepath.Join(filepath.Dir(s.datei), "abgelehnt.jsonl"), os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0o600)
	if err != nil {
		return
	}
	defer f.Close()
	json.NewEncoder(f).Encode(map[string]any{"zeit": time.Now().Format(time.RFC3339), "status": st, "auftrag": w})
}
