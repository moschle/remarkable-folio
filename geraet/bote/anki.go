package main

import (
	"context"
	"encoding/json"
	"log"
	"net/url"
	"os"
	"path/filepath"
	"slices"
	"strconv"
	"strings"
	"sync"
	"time"
)

// Anki ohne Netz. Die Zentrale schickt einen Plan für die nächsten Tage (Stapel mit Grenzen, Karten mit Fälligkeit); die
// Kartenseiten liegen einzeln daneben. Jede Antwort wirkt hier sofort und geht unabhängig davon an die Zentrale. Was nach
// einer Antwort erst in Tagen wiederkommt, rechnet nur die Zentrale aus: bis zum nächsten Plan ist die Karte hier weg.

// ankiZeile: ein Stapel in der Liste; dieselbe Reihenfolge der Felder wie von der Zentrale, sonst zeichnet die Seite neu
type ankiZeile struct {
	ID          int64  `json:"id"`
	Name        string `json:"name"`
	Kurz        string `json:"kurz"`
	Ebene       int    `json:"ebene"`
	Kinder      bool   `json:"kinder"`
	Zu          bool   `json:"zu"`
	Neu         int    `json:"neu"`
	Lernen      int    `json:"lernen"`
	Wiederholen int    `json:"wiederholen"`
}

type ankiStapel struct {
	ankiZeile
	NeuHeute  int     `json:"neu_heute"`
	WdhHeute  int     `json:"wdh_heute"`
	NeuTag    int     `json:"neu_tag"`
	WdhTag    int     `json:"wdh_tag"`
	Frei      bool    `json:"frei"` // neue Karten zählen nicht auf die Grenze der Wiederholungen
	Lern      []int64 `json:"lern"` // Lernschritte in Sekunden
	Wieder    []int64 `json:"wieder"`
	Vergraben [3]bool `json:"vergraben"` // Geschwister für heute weglassen: neue, Wiederholungen, Lernkarten
}

const (
	neu = iota
	lernend
	wiederholung
)

type ankiKarte struct {
	ID      int64    `json:"id"`
	Stapel  int64    `json:"stapel"`
	Notiz   int64    `json:"notiz"`
	Art     int      `json:"art"`
	Ab      int64    `json:"ab"` // Unixzeit, ab der sie dran ist
	Nochmal bool     `json:"nochmal"`
	Rest    int      `json:"rest"` // verbleibende Lernschritte
	F       string   `json:"f"`
	Stufen  []string `json:"stufen,omitempty"`
}

type ankiPlan struct {
	Bis    int64        `json:"bis"` // Tageswechsel nach dem Plan
	Stand  any          `json:"stand"`
	Stapel []ankiStapel `json:"stapel"`
	Karten []ankiKarte  `json:"karten"`
}

// ankiTat: eine Antwort oder ein Weglegen seit dem Plan.
type ankiTat struct {
	Karte     int64  `json:"karte"`
	Kennung   string `json:"kennung"`
	Zeit      int64  `json:"zeit"`
	Note      int    `json:"note"` // 0: weggelegt
	Aussetzen bool   `json:"aussetzen,omitempty"`
}

type ankiVorrat struct {
	mu     sync.Mutex
	dir    string
	plan   *ankiPlan
	taten  []ankiTat
	seiten map[int64]string // Karte -> Fassung der gespeicherten Seite, "-" davor: nicht darstellbar
	zahl   int              // zählt Antworten, damit ein Plan von vorher nicht mehr gilt
	uhr    func() time.Time
	zuerst chan struct{}
	vorn   int64     // eben zurückgenommen: diese Karte kommt als nächste
	offen  int       // Aufträge, die gerade zur Zentrale unterwegs sind
	geholt time.Time // wann der Plan zuletzt kam
}

func neuerAnkiVorrat(dir string) *ankiVorrat {
	a := &ankiVorrat{dir: dir, seiten: map[int64]string{}, uhr: time.Now, zuerst: make(chan struct{}, 1)}
	os.MkdirAll(filepath.Join(dir, "karten"), 0o700)
	if d, err := os.ReadFile(filepath.Join(dir, "plan.json")); err == nil {
		var p ankiPlan
		if json.Unmarshal(d, &p) == nil && p.Bis > 0 {
			a.plan = &p
		}
	}
	if d, err := os.ReadFile(filepath.Join(dir, "taten.json")); err == nil {
		json.Unmarshal(d, &a.taten)
	}
	l, _ := os.ReadDir(filepath.Join(dir, "karten"))
	for _, e := range l { // <karte>.<fassung>
		if id, f, ok := strings.Cut(e.Name(), "."); ok {
			if n, err := strconv.ParseInt(id, 10, 64); err == nil {
				a.seiten[n] = f
			}
		}
	}
	return a
}

func (a *ankiVorrat) datei(id int64, f string) string {
	return filepath.Join(a.dir, "karten", strconv.FormatInt(id, 10)+"."+f)
}

func (a *ankiVorrat) merke() {
	d, _ := json.Marshal(a.taten)
	if err := schreibeSicher(filepath.Join(a.dir, "taten.json"), d, 0o600); err != nil {
		log.Print("Anki: ", err)
	}
}

func (a *ankiVorrat) wecke() {
	select {
	case a.zuerst <- struct{}{}:
	default:
	}
}

// tat merkt sich eine Antwort oder ein Weglegen, wie die Seite es an die Zentrale schickt.
func (a *ankiVorrat) tat(pfad, kennung string, d []byte) {
	var q struct {
		Karte json.Number `json:"karte"`
		Note  int         `json:"note"`
		Art   string      `json:"art"`
	}
	json.Unmarshal(d, &q)
	id, err := q.Karte.Int64()
	if err != nil {
		return
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	for _, t := range a.taten {
		if t.Kennung == kennung { // derselbe Auftrag noch einmal
			return
		}
	}
	t := ankiTat{Karte: id, Kennung: kennung, Zeit: a.uhr().Unix(), Note: q.Note}
	if pfad == "anki/weglegen" {
		t.Note, t.Aussetzen = 0, q.Art == "aussetzen"
	}
	a.taten, a.vorn = append(a.taten, t), 0
	a.zahl++
	a.merke()
}

// unterwegs zählt laufende Aufträge: ein Plan aus dieser Zeit wüsste vielleicht noch nichts davon.
func (a *ankiVorrat) unterwegs(n int) {
	a.mu.Lock()
	defer a.mu.Unlock()
	a.offen += n
	a.zahl++
}

// aelter: der Plan ist schon länger da als d.
func (a *ankiVorrat) aelter(d time.Duration) bool {
	a.mu.Lock()
	defer a.mu.Unlock()
	return a.uhr().Sub(a.geholt) > d
}

// zurueck nimmt die jüngste Tat zurück; kennung "" heißt: die Zentrale hat ihre letzte zurückgenommen.
func (a *ankiVorrat) zurueck(kennung string) {
	a.mu.Lock()
	defer a.mu.Unlock()
	a.zahl++
	for i := len(a.taten) - 1; i >= 0; i-- {
		if kennung == "" || a.taten[i].Kennung == kennung {
			a.vorn = a.taten[i].Karte
			a.taten = slices.Delete(a.taten, i, i+1)
			a.merke()
			return
		}
	}
}

// ---- Lage aus Plan und Taten

type ankiLage struct {
	stapel map[int64]*ankiStapel // mit den Grenzen von heute in NeuHeute, WdhHeute
	eltern map[int64][]int64     // Stapel samt allen darüber
	karten []ankiKarte           // was bis zum Tageswechsel noch dran ist
	jetzt  int64
	spaet  bool // der Plan ist nicht von heute
}

func (a *ankiVorrat) lage() *ankiLage {
	jetzt := a.uhr().Unix()
	l := &ankiLage{stapel: map[int64]*ankiStapel{}, eltern: map[int64][]int64{}, jetzt: jetzt}
	const tag = 86400
	wechsel, tage := a.plan.Bis, int64(0) // Tageswechsel, der als nächster kommt, und Tage seit dem Plan
	if jetzt >= wechsel {
		tage = (jetzt-wechsel)/tag + 1
		wechsel += tage * tag
	}
	l.spaet = tage > 0
	namen := map[string]int64{}
	for _, s := range a.plan.Stapel {
		if tage > 0 {
			s.NeuHeute, s.WdhHeute = s.NeuTag, s.WdhTag
		}
		l.stapel[s.ID] = &s
		namen[s.Name] = s.ID
		l.eltern[s.ID] = []int64{s.ID}
		for n := s.Name; strings.Contains(n, "::"); {
			n = n[:strings.LastIndex(n, "::")]
			if id, da := namen[n]; da {
				l.eltern[s.ID] = append(l.eltern[s.ID], id)
			}
		}
	}
	stand := map[int64]*ankiKarte{}
	for i := range a.plan.Karten {
		k := a.plan.Karten[i]
		stand[k.ID] = &k
	}
	vergraben := map[int64]int64{} // Karte -> bis wann
	for _, t := range a.taten {
		k := stand[t.Karte]
		if k == nil || l.stapel[k.Stapel] == nil {
			continue
		}
		// Tageswechsel nach dieser Tat
		danach := a.plan.Bis
		if t.Zeit >= danach {
			danach += ((t.Zeit-danach)/tag + 1) * tag
		}
		heute := danach == wechsel
		if t.Note == 0 {
			if t.Aussetzen {
				delete(stand, k.ID)
			} else {
				vergraben[k.ID] = danach
			}
			continue
		}
		s := l.stapel[k.Stapel]
		if heute {
			for _, e := range l.eltern[k.Stapel] {
				if k.Art == neu {
					l.stapel[e].NeuHeute--
				} else if k.Art == wiederholung {
					l.stapel[e].WdhHeute--
				}
			}
		}
		for id, g := range stand {
			if g.Notiz == k.Notiz && id != k.ID && (g.Art == neu && s.Vergraben[0] || g.Art == wiederholung && s.Vergraben[1]) {
				vergraben[id] = danach
			}
		}
		if in, rest := schritt(k, s, t.Note); in > 0 && t.Zeit+in < danach {
			k.Nochmal = k.Nochmal || k.Art == wiederholung
			k.Art, k.Ab, k.Rest, k.Stufen = lernend, t.Zeit+in, rest, nil
		} else {
			delete(stand, k.ID)
		}
	}
	for i := range a.plan.Karten { // Reihenfolge des Plans
		k := stand[a.plan.Karten[i].ID]
		if k == nil || l.stapel[k.Stapel] == nil || k.Ab >= wechsel || vergraben[k.ID] > jetzt {
			continue
		}
		if f := a.seiten[k.ID]; f == "" || strings.HasPrefix(f, "-") { // eine ältere Fassung ist besser als keine
			continue
		}
		if k.Art != lernend && k.Ab > jetzt {
			continue
		}
		if tage > 0 && k.Ab <= jetzt && k.Art != lernend {
			k.Stufen = nil // die Abstände galten am Tag des Plans
		}
		l.karten = append(l.karten, *k)
	}
	return l
}

// schritt: Sekunden bis zum nächsten Lernschritt und wie viele dann noch bleiben; 0, wenn die Karte heute fertig ist.
func schritt(k *ankiKarte, s *ankiStapel, note int) (int64, int) {
	l := s.Lern
	if k.Nochmal || k.Art == wiederholung {
		l = s.Wieder
	}
	if len(l) == 0 || note == 4 || k.Art == wiederholung && note > 1 {
		return 0, 0
	}
	if note == 1 {
		return l[0], len(l)
	}
	rest := k.Rest
	if k.Art == neu || rest < 1 || rest > len(l) {
		rest = len(l)
	}
	i := len(l) - rest
	if note == 2 {
		if i > 0 {
			return l[i], rest
		}
		if len(l) > 1 {
			return (l[0] + l[1]) / 2, rest
		}
		return min(l[0]*3/2, l[0]+86400), rest
	}
	if rest == 1 {
		return 0, 0
	}
	return l[i+1], rest - 1
}

// stufenVon nennt die Lernschritte; Abstände in Tagen kennt nur die Zentrale, dort bleibt es leer.
func stufenVon(k *ankiKarte, s *ankiStapel) []string {
	aus := make([]string, 4)
	for n := range 3 {
		switch in, _ := schritt(k, s, n+1); {
		case in >= 86400 || in == 0:
		case in >= 5400:
			aus[n] = strconv.FormatInt((in+1800)/3600, 10) + " Std."
		default:
			aus[n] = "<" + strconv.FormatInt(max(1, (in+30)/60), 10) + " Min."
		}
	}
	return aus
}

// reihe: die Karten eines Stapels samt allem darunter in der Reihenfolge des Lernens, mit den Zahlen für die Liste.
func (l *ankiLage) reihe(stapel int64) (dran []ankiKarte, zahl [3]int) {
	const voraus = 1200 // wie in Anki: Lernkarten dürfen 20 Minuten vorgezogen werden, wenn sonst nichts mehr da ist
	neuFrei, wdhFrei := map[int64]int{}, map[int64]int{}
	for id, s := range l.stapel {
		neuFrei[id], wdhFrei[id] = s.NeuHeute, s.WdhHeute
	}
	// Stapel von der Karte aufwärts bis zum gewählten; nil, wenn sie nicht darunter liegt
	weg := func(k ankiKarte) []int64 {
		e := l.eltern[k.Stapel]
		if i := slices.Index(e, stapel); i >= 0 {
			return e[:i+1]
		}
		return nil
	}
	gesehen := map[int64]bool{} // Notizen, deren Geschwister heute schon in der Reihe sind
	nimm := func(k ankiKarte, frei map[int64]int) bool {
		w := weg(k)
		if w == nil {
			return false
		}
		v := l.stapel[k.Stapel].Vergraben
		if gesehen[k.Notiz] && (k.Art == neu && v[0] || k.Art == wiederholung && v[1]) {
			return false
		}
		for _, s := range w {
			if frei != nil && frei[s] <= 0 {
				return false
			}
		}
		for _, s := range w {
			if frei != nil {
				frei[s]--
			}
		}
		gesehen[k.Notiz] = true
		return true
	}
	var lern, spaeter, wdh, neue []ankiKarte
	for _, k := range l.karten {
		if k.Art == lernend && nimm(k, nil) {
			zahl[lernend]++
			if k.Ab <= l.jetzt {
				lern = append(lern, k)
			} else if k.Ab <= l.jetzt+voraus {
				spaeter = append(spaeter, k)
			}
		}
	}
	for _, k := range l.karten {
		if k.Art == wiederholung && nimm(k, wdhFrei) {
			wdh = append(wdh, k)
		}
	}
	for id, s := range l.stapel {
		if l.spaet && !s.Frei { // die Zahlen von heute hat Anki schon so gerechnet
			neuFrei[id] = min(neuFrei[id], wdhFrei[id])
		}
	}
	for _, k := range l.karten {
		if k.Art == neu && nimm(k, neuFrei) {
			neue = append(neue, k)
		}
	}
	zahl[neu], zahl[wiederholung] = len(neue), len(wdh)
	nachZeit := func(x, y ankiKarte) int { return int(x.Ab - y.Ab) }
	slices.SortStableFunc(lern, nachZeit)
	slices.SortStableFunc(spaeter, nachZeit)
	dran = lern
	// neue gleichmäßig unter die Wiederholungen
	for i, n := 0, 0; i < len(wdh) || n < len(neue); {
		if n < len(neue) && (i >= len(wdh) || (n+1)*(len(wdh)+1) <= (i+1)*(len(neue)+1)) {
			dran = append(dran, neue[n])
			n++
		} else {
			dran = append(dran, wdh[i])
			i++
		}
	}
	return append(dran, spaeter...), zahl
}

// liste ist die Antwort auf /anki aus dem Vorrat; nil ohne Plan.
func (a *ankiVorrat) liste() any {
	a.mu.Lock()
	defer a.mu.Unlock()
	if a.plan == nil {
		return nil
	}
	l := a.lage()
	aus := []ankiZeile{}
	for _, s := range a.plan.Stapel {
		_, z := l.reihe(s.ID)
		s.Neu, s.Lernen, s.Wiederholen = z[neu], z[lernend], z[wiederholung]
		aus = append(aus, s.ankiZeile)
	}
	return map[string]any{"stapel": aus, "stand": a.plan.Stand}
}

// karten ist die Antwort auf /anki/karten aus dem Vorrat, bis zu 50 Karten; nil ohne Plan oder ohne diesen Stapel.
func (a *ankiVorrat) karten(stapel string) any {
	a.mu.Lock()
	defer a.mu.Unlock()
	id, err := strconv.ParseInt(stapel, 10, 64)
	if a.plan == nil || err != nil || !slices.ContainsFunc(a.plan.Stapel, func(s ankiStapel) bool { return s.ID == id }) {
		return nil
	}
	l := a.lage()
	dran, _ := l.reihe(id)
	if i := slices.IndexFunc(dran, func(k ankiKarte) bool { return k.ID == a.vorn }); i > 0 {
		k := dran[i]
		dran = slices.Insert(slices.Delete(dran, i, i+1), 0, k)
	}
	aus, menge := []map[string]json.RawMessage{}, 0
	for _, k := range dran {
		if len(aus) >= 50 || menge > 3<<20 {
			break
		}
		d, err := os.ReadFile(a.datei(k.ID, a.seiten[k.ID]))
		var o map[string]json.RawMessage
		if err != nil || json.Unmarshal(d, &o) != nil {
			continue
		}
		stufen := k.Stufen
		if stufen == nil {
			stufen = stufenVon(&k, l.stapel[k.Stapel])
		}
		o["stufen"], _ = json.Marshal(stufen)
		menge += len(d)
		aus = append(aus, o)
	}
	return map[string]any{"stapel": id, "karten": aus, "rest": len(dran), "geraet": true}
}

// ---- Abholen

// hole erneuert den Plan und die Kartenseiten. Solange Antworten warten, kennt die Zentrale den Stand nicht: dann nicht.
func (b *bote) holeAnki(ctx context.Context) bool {
	a := b.anki
	a.mu.Lock()
	zahl, offen := a.zahl, a.offen
	a.mu.Unlock()
	if offen > 0 || b.schlange.wartetAuf("anki") {
		return false
	}
	s, d, err := b.weiter(ctx, "GET", "anki/plan", nil, "", 60*time.Second)
	var p ankiPlan
	if err != nil || s != 200 || json.Unmarshal(d, &p) != nil || p.Bis == 0 {
		return false
	}
	a.mu.Lock()
	if a.zahl != zahl { // inzwischen beantwortet
		a.mu.Unlock()
		a.wecke()
		return false
	}
	if schreibeSicher(filepath.Join(a.dir, "plan.json"), d, 0o600) != nil {
		a.mu.Unlock()
		return false
	}
	a.plan, a.taten, a.geholt = &p, nil, a.uhr()
	a.merke()
	fehlt := []string{}
	da := map[int64]string{}
	karten := slices.Clone(p.Karten)
	slices.SortStableFunc(karten, func(x, y ankiKarte) int { return int(x.Ab - y.Ab) })
	for _, k := range karten {
		da[k.ID] = k.F
		if strings.TrimPrefix(a.seiten[k.ID], "-") != k.F {
			fehlt = append(fehlt, strconv.FormatInt(k.ID, 10))
		}
	}
	for id, f := range a.seiten { // nicht mehr im Plan
		if da[id] == "" {
			os.Remove(a.datei(id, f))
			delete(a.seiten, id)
		}
	}
	a.mu.Unlock()
	for len(fehlt) > 0 {
		n := min(40, len(fehlt))
		s, d, err := b.weiter(ctx, "GET", "anki/inhalt?ids="+url.QueryEscape(strings.Join(fehlt[:n], ",")), nil, "", 60*time.Second)
		var o struct {
			Karten map[string]json.RawMessage `json:"karten"`
		}
		if err != nil || s != 200 || json.Unmarshal(d, &o) != nil || len(o.Karten) == 0 {
			return false
		}
		a.mu.Lock()
		rest := fehlt[:0:0]
		for _, k := range fehlt {
			roh, hier := o.Karten[k]
			if !hier {
				rest = append(rest, k)
				continue
			}
			id, _ := strconv.ParseInt(k, 10, 64)
			f, alt := da[id], a.seiten[id]
			if string(roh) == "null" {
				f, roh = "-"+f, nil
			}
			if err := schreibeSicher(a.datei(id, f), roh, 0o600); err != nil {
				a.mu.Unlock()
				log.Print("Anki: ", err)
				return false
			}
			a.seiten[id] = f
			if alt != "" && alt != f {
				os.Remove(a.datei(id, alt))
			}
		}
		a.mu.Unlock()
		fehlt = rest
		if len(fehlt) > 0 { // die Zentrale zeichnet auf demselben Faden, auf dem sie auch der Seite antwortet
			time.Sleep(500 * time.Millisecond)
		}
	}
	return true
}

func (b *bote) ankiLauf() {
	time.Sleep(12 * time.Second)
	for {
		b.holeAnki(context.Background())
		time.Sleep(time.Minute) // Antworten kommen in Serie
		select {
		case <-b.anki.zuerst:
		case <-time.After(20 * time.Minute):
		}
	}
}
