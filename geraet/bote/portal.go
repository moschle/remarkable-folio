package main

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"io"
	"net"
	"net/http"
	"net/http/cookiejar"
	"net/url"
	"os/exec"
	"regexp"
	"strconv"
	"strings"
	"sync"
	"time"

	"golang.org/x/net/html"
	"golang.org/x/net/html/atom"
	"golang.org/x/net/html/charset"
)

// Anmeldeseiten öffentlicher Netze (Bahn, Bibliotheken) ohne Browser: die Seite wird gelesen, als Text, Felder und Knöpfe
// gezeigt und wieder abgeschickt. Seiten, die nur aus JavaScript bestehen, gehen nicht.
type portal struct {
	mu     sync.Mutex
	pruef  string // Adresse, die ohne Anmeldung überall "success" liefert
	netz   *http.Client
	stand  string // "offen", "anmelden", "aus"
	wann   time.Time
	seite  *portalSeite
	bahn   *url.URL // Anmeldung der Bahn, die nur aus JavaScript besteht
	ssidFn func() string
}

type portalSeite struct {
	formulare []formular
	taten     []portalTat
	Titel     string `json:"titel"`
	Teile     []teil `json:"teile"`
}

type teil struct {
	Art      string   `json:"art"` // "text", "feld", "haken", "wahl", "knopf", "link"
	Text     string   `json:"text"`
	Id       int      `json:"id"`
	Geheim   bool     `json:"geheim,omitempty"`
	Wert     string   `json:"wert,omitempty"`
	An       bool     `json:"an,omitempty"`
	Auswahl  []string `json:"auswahl,omitempty"`
	formular int
	name     string
	werte    []string
	gruppe   bool // Radioknopf
}

type formular struct {
	ziel   *url.URL
	post   bool
	fest   url.Values
	felder []int // Stellen in Teile
}

type portalTat struct {
	link     *url.URL
	formular int
	name     string
	wert     string
}

var errPortal = errors.New("Diese Anmeldeseite lässt sich hier nicht öffnen.")

func neuesPortal(pruef string) *portal {
	p := &portal{pruef: pruef, ssidFn: ssid}
	p.frisch()
	return p
}

func (p *portal) frisch() {
	dose, _ := cookiejar.New(nil)
	p.netz = &http.Client{
		Jar:     dose,
		Timeout: 12 * time.Second,
		Transport: &http.Transport{
			DialContext:         (&net.Dialer{Timeout: 5 * time.Second}).DialContext,
			TLSHandshakeTimeout: 5 * time.Second,
			DisableKeepAlives:   true, // nach der Anmeldung führt dieselbe Adresse woanders hin
		},
	}
	p.seite, p.bahn = nil, nil
}

func ssid() string {
	ctx, ab := context.WithTimeout(context.Background(), 2*time.Second)
	defer ab()
	roh, _ := exec.CommandContext(ctx, "nmcli", "-t", "-f", "TYPE,NAME", "connection", "show", "--active").Output()
	for _, z := range strings.Split(string(roh), "\n") {
		if n, ok := strings.CutPrefix(z, "802-11-wireless:"); ok {
			return strings.ReplaceAll(n, `\:`, ":")
		}
	}
	return ""
}

func (p *portal) frage(ctx context.Context, art, ziel string, rumpf io.Reader, kopf map[string]string) (*http.Response, []byte, error) {
	r, err := http.NewRequestWithContext(ctx, art, ziel, rumpf)
	if err != nil {
		return nil, nil, err
	}
	r.Header.Set("User-Agent", "Mozilla/5.0 (Linux; Android 14; Mobile) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Mobile Safari/537.36")
	r.Header.Set("Accept-Language", "de,en;q=0.7")
	for k, v := range kopf {
		r.Header.Set(k, v)
	}
	a, err := p.netz.Do(r)
	if err != nil {
		return nil, nil, err
	}
	defer a.Body.Close()
	b, err := io.ReadAll(io.LimitReader(a.Body, 2<<20))
	return a, b, err
}

// pruefe stellt fest, ob das Netz offen ist oder eine Anmeldeseite davorsteht.
func (p *portal) pruefe(ctx context.Context) (*http.Response, []byte) {
	ctx, ab := context.WithTimeout(ctx, 8*time.Second)
	defer ab()
	a, b, err := p.frage(ctx, "GET", p.pruef, nil, nil)
	p.wann = time.Now()
	switch {
	case err != nil:
		p.stand = "aus"
		var u *url.Error // umgeleitet und erst dort gescheitert: eine Anmeldeseite gibt es trotzdem
		if errors.As(err, &u) && u.URL != p.pruef {
			p.stand = "anmelden"
		}
		return nil, nil
	case a.StatusCode == 200 && strings.TrimSpace(string(b)) == "success":
		p.stand = "offen"
		return nil, nil
	}
	p.stand = "anmelden"
	return a, b
}

var umleitung = regexp.MustCompile(`(?i)(?:window|document|self|top)?\.?location(?:\.href)?\s*(?:=|\.replace\(|\.assign\()\s*["']([^"']+)["']`)

// folge liest eine Seite und geht den Umleitungen nach, die sonst der Browser ausführt.
func (p *portal) folge(ctx context.Context, a *http.Response, b []byte) error {
	for range 6 {
		ort := a.Request.URL
		if istBahn(ort) && len(lies(ort, b, a.Header.Get("Content-Type")).taten) == 0 {
			p.bahn = ort
			p.seite = &portalSeite{Titel: "WLAN der Bahn", Teile: []teil{
				{Art: "text", Text: "Mit „Verbinden“ gelten die Nutzungsbedingungen der Bahn."},
				{Art: "knopf", Text: "Verbinden"},
			}, taten: []portalTat{{formular: -1}}}
			return nil
		}
		s := lies(ort, b, a.Header.Get("Content-Type"))
		weiter := s.umleitung
		if weiter == "" && len(s.taten) == 0 {
			if m := umleitung.FindSubmatch(b); m != nil {
				weiter = string(m[1])
			}
		}
		if weiter == "" {
			if len(s.taten) == 0 && len(s.Teile) == 0 {
				return errPortal
			}
			p.seite, p.bahn = &s.portalSeite, nil
			return nil
		}
		z, err := ort.Parse(weiter)
		if err != nil || (z.Scheme != "http" && z.Scheme != "https") {
			return errPortal
		}
		if a, b, err = p.frage(ctx, "GET", z.String(), nil, nil); err != nil {
			return err
		}
	}
	return errPortal
}

func istBahn(u *url.URL) bool {
	switch u.Hostname() {
	case "login.wifionice.de", "wifi.bahn.de", "portal.wifi.bahn.de", "wifi-bahn.de":
		return true
	}
	return false
}

// tu schickt ein Formular ab oder folgt einem Verweis.
func (p *portal) tu(ctx context.Context, id int, werte map[int]string) error {
	if p.seite == nil || id < 0 || id >= len(p.seite.taten) {
		return errPortal
	}
	if p.bahn != nil {
		z := p.bahn.ResolveReference(&url.URL{Path: "/cna/logon"})
		a, b, err := p.frage(ctx, "POST", z.String(), strings.NewReader("{}"), map[string]string{
			"Content-Type": "application/json", "Accept": "application/json", "X-Requested-With": "XMLHttpRequest", "X-Csrf-Token": "csrf"})
		if err != nil {
			return err
		}
		var o struct{ Result any }
		if json.Unmarshal(b, &o); a.StatusCode != 200 || o.Result != "success" {
			return errors.New("Die Bahn hat die Anmeldung abgelehnt.")
		}
		return nil
	}
	t := p.seite.taten[id]
	var a *http.Response
	var b []byte
	var err error
	if t.link != nil {
		a, b, err = p.frage(ctx, "GET", t.link.String(), nil, nil)
	} else {
		f := p.seite.formulare[t.formular]
		v := url.Values{}
		for k, w := range f.fest {
			v[k] = append([]string{}, w...)
		}
		for _, i := range f.felder {
			e := p.seite.Teile[i]
			w, da := werte[e.Id]
			if !da {
				w = e.Wert
				if e.Art == "haken" {
					w = map[bool]string{true: "1"}[e.An]
				}
			}
			switch e.Art {
			case "haken":
				if w != "" {
					v.Add(e.name, e.werte[0])
				}
			case "wahl":
				if n, err := strconv.Atoi(w); err == nil && n >= 0 && n < len(e.werte) {
					v.Add(e.name, e.werte[n])
				}
			default:
				v.Add(e.name, w)
			}
		}
		if t.name != "" {
			v.Add(t.name, t.wert)
		}
		if f.post {
			a, b, err = p.frage(ctx, "POST", f.ziel.String(), strings.NewReader(v.Encode()), map[string]string{"Content-Type": "application/x-www-form-urlencoded"})
		} else {
			z := *f.ziel
			z.RawQuery = v.Encode()
			a, b, err = p.frage(ctx, "GET", z.String(), nil, nil)
		}
	}
	if err != nil {
		return err
	}
	return p.folge(ctx, a, b)
}

type gelesen struct {
	portalSeite
	umleitung string
}

func attr(n *html.Node, k string) string {
	for _, a := range n.Attr {
		if a.Key == k {
			return strings.TrimSpace(a.Val)
		}
	}
	return ""
}

func hat(n *html.Node, k string) bool {
	for _, a := range n.Attr {
		if a.Key == k {
			return true
		}
	}
	return false
}

func inhalt(n *html.Node) string {
	var s strings.Builder
	var geh func(*html.Node)
	geh = func(n *html.Node) {
		if n.Type == html.TextNode {
			s.WriteString(n.Data)
		}
		if n.DataAtom == atom.Script || n.DataAtom == atom.Style {
			return
		}
		if n.DataAtom == atom.Img {
			s.WriteString(" " + attr(n, "alt") + " ")
		}
		for k := n.FirstChild; k != nil; k = k.NextSibling {
			geh(k)
		}
	}
	geh(n)
	return strings.Join(strings.Fields(s.String()), " ")
}

func versteckt(n *html.Node) bool {
	stil := strings.ReplaceAll(strings.ToLower(attr(n, "style")), " ", "")
	return hat(n, "hidden") || strings.Contains(stil, "display:none") || strings.Contains(stil, "visibility:hidden")
}

var blockig = map[atom.Atom]bool{atom.P: true, atom.Div: true, atom.H1: true, atom.H2: true, atom.H3: true, atom.H4: true, atom.Li: true, atom.Br: true,
	atom.Tr: true, atom.Section: true, atom.Article: true, atom.Form: true, atom.Label: true, atom.Ul: true, atom.Table: true, atom.Header: true, atom.Footer: true, atom.Main: true}

// lies zerlegt eine Seite in Texte, Felder, Knöpfe und Verweise, in der Reihenfolge der Seite.
func lies(ort *url.URL, b []byte, art string) gelesen {
	var s gelesen
	s.Teile = []teil{}
	r, err := charset.NewReader(bytes.NewReader(b), art)
	if err != nil {
		return s
	}
	wurzel, err := html.Parse(r)
	if err != nil {
		return s
	}
	basis := ort
	namen := map[string]string{} // label for= -> Text
	var vorab func(*html.Node)
	vorab = func(n *html.Node) {
		switch n.DataAtom {
		case atom.Base:
			if z, err := ort.Parse(attr(n, "href")); err == nil {
				basis = z
			}
		case atom.Label:
			if f := attr(n, "for"); f != "" {
				namen[f] = inhalt(n)
			}
		case atom.Title:
			if s.Titel == "" {
				s.Titel = inhalt(n)
			}
		case atom.Meta:
			if strings.EqualFold(attr(n, "http-equiv"), "refresh") {
				if i := strings.Index(strings.ToLower(attr(n, "content")), "url="); i >= 0 {
					s.umleitung = strings.Trim(attr(n, "content")[i+4:], `"' `)
				}
			}
		}
		for k := n.FirstChild; k != nil; k = k.NextSibling {
			vorab(k)
		}
	}
	vorab(wurzel)

	var zeile strings.Builder
	benannt := map[string]bool{} // Beschriftungen stehen schon am Feld
	for _, t := range namen {
		benannt[t] = true
	}
	spuele := func() {
		t := strings.Join(strings.Fields(zeile.String()), " ")
		zeile.Reset()
		if t == "" || benannt[t] || (len(s.Teile) > 0 && s.Teile[len(s.Teile)-1].Text == t) {
			return
		}
		s.Teile = append(s.Teile, teil{Art: "text", Text: t})
	}
	tat := func(art, text string, t portalTat) {
		spuele()
		s.taten = append(s.taten, t)
		s.Teile = append(s.Teile, teil{Art: art, Text: text, Id: len(s.taten) - 1})
	}
	feld := func(f int, t teil) {
		spuele()
		if f < 0 || t.name == "" {
			return
		}
		t.Id = len(s.Teile)
		t.formular = f
		s.formulare[f].felder = append(s.formulare[f].felder, t.Id)
		s.Teile = append(s.Teile, t)
	}
	var geh func(n *html.Node, f int, label string)
	geh = func(n *html.Node, f int, label string) {
		if n.Type == html.TextNode {
			zeile.WriteString(n.Data)
			return
		}
		name := func() string {
			for _, t := range []string{namen[attr(n, "id")], label, attr(n, "placeholder"), attr(n, "aria-label"), attr(n, "title"), attr(n, "name")} {
				if t != "" {
					return t
				}
			}
			return ""
		}
		unsichtbar := n.Type == html.ElementNode && versteckt(n)
		switch n.DataAtom {
		case atom.Script, atom.Style, atom.Noscript, atom.Head, atom.Svg, atom.Template, atom.Iframe:
			return
		case atom.Form:
			spuele()
			z, err := basis.Parse(attr(n, "action"))
			if err != nil {
				return
			}
			if attr(n, "action") == "" {
				z = ort
			}
			f = len(s.formulare)
			s.formulare = append(s.formulare, formular{ziel: z, post: strings.EqualFold(attr(n, "method"), "post"), fest: url.Values{}})
			vorher := len(s.taten)
			for k := n.FirstChild; k != nil; k = k.NextSibling {
				geh(k, f, "")
			}
			spuele()
			for _, t := range s.taten[vorher:] {
				if t.link == nil {
					return
				}
			}
			tat("knopf", "Weiter", portalTat{formular: f}) // Formular ohne sichtbaren Knopf
			return
		case atom.Label:
			label = inhalt(n)
			benannt[label] = true
		case atom.Input:
			typ := strings.ToLower(attr(n, "type"))
			if f < 0 {
				return
			}
			switch typ {
			case "hidden":
				if attr(n, "name") != "" {
					s.formulare[f].fest.Add(attr(n, "name"), attr(n, "value"))
				}
			case "submit", "button", "image":
				if !unsichtbar && !hat(n, "disabled") {
					t := attr(n, "value")
					if t == "" {
						t = "Weiter"
					}
					tat("knopf", t, portalTat{formular: f, name: attr(n, "name"), wert: attr(n, "value")})
				}
			case "checkbox":
				w := attr(n, "value")
				if w == "" {
					w = "on"
				}
				feld(f, teil{Art: "haken", Text: name(), An: hat(n, "checked"), name: attr(n, "name"), werte: []string{w}})
			case "radio":
				spuele()
				for _, i := range s.formulare[f].felder {
					if e := &s.Teile[i]; e.gruppe && e.name == attr(n, "name") {
						if hat(n, "checked") {
							e.Wert = strconv.Itoa(len(e.werte))
						}
						e.werte, e.Auswahl = append(e.werte, attr(n, "value")), append(e.Auswahl, name())
						return
					}
				}
				t := teil{Art: "wahl", name: attr(n, "name"), werte: []string{attr(n, "value")}, Auswahl: []string{name()}, gruppe: true}
				if hat(n, "checked") {
					t.Wert = "0"
				}
				feld(f, t)
			case "reset", "file":
			default:
				if unsichtbar {
					if attr(n, "name") != "" {
						s.formulare[f].fest.Add(attr(n, "name"), attr(n, "value"))
					}
					return
				}
				feld(f, teil{Art: "feld", Text: name(), Geheim: typ == "password", Wert: attr(n, "value"), name: attr(n, "name")})
			}
			return
		case atom.Select:
			t := teil{Art: "wahl", Text: name(), name: attr(n, "name"), Wert: "0"}
			var opt func(*html.Node)
			opt = func(n *html.Node) {
				if n.DataAtom == atom.Option {
					w := attr(n, "value")
					if !hat(n, "value") {
						w = inhalt(n)
					}
					if hat(n, "selected") {
						t.Wert = strconv.Itoa(len(t.werte))
					}
					t.werte, t.Auswahl = append(t.werte, w), append(t.Auswahl, inhalt(n))
				}
				for k := n.FirstChild; k != nil; k = k.NextSibling {
					opt(k)
				}
			}
			opt(n)
			feld(f, t)
			return
		case atom.Button:
			if f >= 0 && !unsichtbar && !strings.EqualFold(attr(n, "type"), "reset") {
				t := inhalt(n)
				if t == "" {
					t = "Weiter"
				}
				tat("knopf", t, portalTat{formular: f, name: attr(n, "name"), wert: attr(n, "value")})
			}
			return
		case atom.A:
			t, h := inhalt(n), attr(n, "href")
			if unsichtbar || t == "" {
				return
			}
			if h == "" || strings.HasPrefix(h, "#") || strings.HasPrefix(strings.ToLower(h), "javascript:") {
				if f >= 0 && (hat(n, "onclick") || strings.Contains(h, "submit")) { // Verweis, der das Formular abschickt
					tat("knopf", t, portalTat{formular: f})
				}
				return
			}
			if z, err := basis.Parse(h); err == nil && (z.Scheme == "http" || z.Scheme == "https") {
				tat("link", t, portalTat{link: z})
			}
			return
		}
		if unsichtbar && f < 0 {
			return
		}
		if blockig[n.DataAtom] {
			spuele()
		}
		for k := n.FirstChild; k != nil; k = k.NextSibling {
			geh(k, f, label)
		}
		if blockig[n.DataAtom] {
			spuele()
		}
	}
	geh(wurzel, -1, "")
	spuele()
	return s
}

func (p *portal) antwort() map[string]any {
	o := map[string]any{"stand": p.stand, "name": p.ssidFn()}
	if p.stand == "anmelden" && p.seite != nil {
		o["titel"], o["teile"] = p.seite.Titel, p.seite.Teile
	}
	return o
}

// GET /wlan: nur der Stand, für den Eintrag in der Leiste; höchstens alle 20 Sekunden eine Anfrage ins Netz.
func (p *portal) lage(w http.ResponseWriter, r *http.Request) {
	p.mu.Lock()
	defer p.mu.Unlock()
	if time.Since(p.wann) > 20*time.Second {
		p.pruefe(r.Context())
	}
	antwort(w, 200, map[string]string{"stand": p.stand})
}

// GET /wlan/seite: von vorn, mit der ersten Seite der Anmeldung.
func (p *portal) zeige(w http.ResponseWriter, r *http.Request) {
	p.mu.Lock()
	defer p.mu.Unlock()
	ctx, ab := context.WithTimeout(r.Context(), 30*time.Second)
	defer ab()
	p.frisch()
	if a, b := p.pruefe(ctx); p.stand == "anmelden" {
		if a == nil || p.folge(ctx, a, b) != nil {
			p.seite = nil
			fehler(w, 502, errPortal.Error())
			return
		}
	}
	antwort(w, 200, p.antwort())
}

// POST /wlan/tat {id, werte}
func (p *portal) handle(w http.ResponseWriter, r *http.Request) {
	var o struct {
		Id    int
		Werte map[int]string
	}
	if json.NewDecoder(r.Body).Decode(&o) != nil {
		fehler(w, 400, "Die Eingabe ist unlesbar.")
		return
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	ctx, ab := context.WithTimeout(r.Context(), 40*time.Second)
	defer ab()
	err := p.tu(ctx, o.Id, o.Werte)
	for i := range 3 { // manche Netze öffnen erst nach ein, zwei Sekunden
		if p.pruefe(ctx); p.stand == "offen" || i == 2 {
			break
		}
		select {
		case <-ctx.Done():
		case <-time.After(time.Second):
		}
	}
	if p.stand != "offen" && err != nil {
		satz := err.Error()
		var u *url.Error
		if errors.As(err, &u) {
			satz = "Die Anmeldeseite antwortet nicht."
		}
		fehler(w, 502, satz)
		return
	}
	antwort(w, 200, p.antwort())
}
