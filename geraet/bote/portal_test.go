package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"testing"
)

// Netz mit Anmeldeseite: Umleitung, meta refresh, Formular mit Haken und verstecktem Feld, danach offen.
func scheinnetz(t *testing.T) (*portal, *url.Values) {
	offen, gesendet := false, &url.Values{}
	m := http.NewServeMux()
	m.HandleFunc("/success.txt", func(w http.ResponseWriter, r *http.Request) {
		if offen {
			w.Write([]byte("success\n"))
			return
		}
		http.Redirect(w, r, "/start", 302)
	})
	m.HandleFunc("/start", func(w http.ResponseWriter, r *http.Request) {
		http.SetCookie(w, &http.Cookie{Name: "sitzung", Value: "7"})
		w.Write([]byte(`<html><head><meta http-equiv="Refresh" content="0; URL='/anmelden?x=1'"></head></html>`))
	})
	m.HandleFunc("/anmelden", func(w http.ResponseWriter, r *http.Request) {
		w.Write([]byte(`<title>Lesesaal</title><style>p{}</style><h1>Willkommen</h1><p>Bitte <b>anmelden</b>.</p><a href="/regeln">Regeln</a>
<form method=post action="ok"><input type=hidden name=csrf value=abc><label for=n>Ausweis</label><input id=n name=nummer>
<input type=password name=pw placeholder="Passwort"><label><input type=checkbox name=agb value=ja> Ich stimme zu</label>
<select name=dauer><option value=1>1 Stunde<option value=8 selected>8 Stunden</select>
<input type=radio name=art value=a id=ra><label for=ra>Gast</label><input type=radio name=art value=b id=rb checked><label for=rb>Leser</label>
<button name=los value=1>Anmelden</button></form>`))
	})
	m.HandleFunc("/ok", func(w http.ResponseWriter, r *http.Request) {
		r.ParseForm()
		*gesendet = r.PostForm
		if c, err := r.Cookie("sitzung"); err != nil || c.Value != "7" {
			t.Error("Cookie fehlt")
		}
		if r.PostForm.Get("pw") != "geheim" {
			w.Write([]byte(`<p>Falsches Passwort</p><form action=/ok method=post><input name=pw type=password></form>`))
			return
		}
		offen = true
		w.Write([]byte(`<p>Verbunden</p>`))
	})
	s := httptest.NewServer(m)
	t.Cleanup(s.Close)
	p := neuesPortal(s.URL + "/success.txt")
	p.ssidFn = func() string { return "Lesesaal" }
	return p, gesendet
}

func ruf(t *testing.T, h http.HandlerFunc, rumpf string) (int, map[string]any) {
	w := httptest.NewRecorder()
	h(w, httptest.NewRequest("POST", "/", strings.NewReader(rumpf)))
	o := map[string]any{}
	if err := json.Unmarshal(w.Body.Bytes(), &o); err != nil {
		t.Fatal(err, w.Body.String())
	}
	return w.Code, o
}

func TestPortal(t *testing.T) {
	p, gesendet := scheinnetz(t)
	if _, o := ruf(t, p.lage, ""); o["stand"] != "anmelden" {
		t.Fatal(o)
	}
	_, o := ruf(t, p.zeige, "")
	var kurz []string
	id := map[string]string{}
	for _, x := range o["teile"].([]any) {
		e := x.(map[string]any)
		kurz = append(kurz, e["art"].(string)+":"+e["text"].(string))
		n, _ := json.Marshal(e["id"])
		id[e["text"].(string)] = string(n)
	}
	soll := "text:Willkommen|text:Bitte anmelden.|link:Regeln|feld:Ausweis|feld:Passwort|haken:Ich stimme zu|wahl:|wahl:|knopf:Anmelden"
	if ist := strings.Join(kurz, "|"); strings.Replace(ist, "wahl:dauer", "wahl:", 1) != soll {
		t.Fatal(ist)
	}
	if o["titel"] != "Lesesaal" {
		t.Fatal(o["titel"])
	}
	tat := func(pw string) string {
		return `{"id":` + id["Anmelden"] + `,"werte":{"` + id["Ausweis"] + `":"42","` + id["Passwort"] + `":"` + pw + `","` + id["Ich stimme zu"] + `":"1"}}`
	}
	if _, o = ruf(t, p.handle, tat("geheim")); o["stand"] != "offen" {
		t.Fatal(o)
	}
	if ist := gesendet.Encode(); ist != "agb=ja&art=b&csrf=abc&dauer=8&los=1&nummer=42&pw=geheim" {
		t.Fatal(ist)
	}
	if _, o = ruf(t, p.zeige, ""); o["stand"] != "offen" || o["teile"] != nil {
		t.Fatal(o)
	}
}

func TestPortalFalsch(t *testing.T) {
	p, _ := scheinnetz(t)
	ruf(t, p.zeige, "")
	n := len(p.seite.taten) - 1
	_, o := ruf(t, p.handle, `{"id":`+string(rune('0'+n))+`}`)
	if o["stand"] != "anmelden" || !strings.Contains(string(mussJson(o["teile"])), "Falsches Passwort") {
		t.Fatal(o)
	}
	if s, _ := ruf(t, p.handle, `{"id":99}`); s != 502 {
		t.Fatal(s)
	}
}

func mussJson(o any) []byte { b, _ := json.Marshal(o); return b }

func TestBahn(t *testing.T) {
	offen := false
	s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch {
		case r.Host == "pruef.example" && offen:
			w.Write([]byte("success"))
		case r.Host == "pruef.example":
			http.Redirect(w, r, "http://login.wifionice.de/cna/", 302)
		case r.Method == "POST" && r.URL.Path == "/cna/logon" && r.Header.Get("X-Csrf-Token") == "csrf":
			offen = true
			w.Write([]byte(`{"result":"success"}`))
		default:
			w.Write([]byte(`<div id=app></div><script src=app.js></script>`))
		}
	}))
	defer s.Close()
	p := neuesPortal("http://pruef.example/")
	p.ssidFn = func() string { return "WIFIonICE" }
	alles := func() { // jede Adresse führt wie im Zug zum selben Rechner
		u, _ := url.Parse(s.URL)
		p.netz.Transport = &http.Transport{Proxy: http.ProxyURL(u)}
	}
	alles()
	a, b := p.pruefe(t.Context())
	if err := p.folge(t.Context(), a, b); err != nil || p.bahn == nil {
		t.Fatal(err, p.seite)
	}
	if _, o := ruf(t, p.handle, `{"id":0}`); o["stand"] != "offen" {
		t.Fatal(o)
	}
}

func TestNurJavascript(t *testing.T) {
	s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Write([]byte(`<div id=root></div><script>x()</script>`))
	}))
	defer s.Close()
	p := neuesPortal(s.URL)
	if c, o := ruf(t, p.zeige, ""); c != 502 || o["fehler"] != errPortal.Error() {
		t.Fatal(c, o)
	}
}
