package main

import (
	"bytes"
	"compress/flate"
	"encoding/binary"
	"errors"
	"io"
	"os"
	"regexp"
	"slices"
	"sort"
	"strconv"
	"strings"
	"sync"
	"unicode"
	"unicode/utf8"

	"golang.org/x/text/unicode/norm"
)

// Das Wörterbuch auf dem Gerät für das Nachschlagen ohne Netz. Die Datei baut zentrale/werkzeug/taschenwoerterbuch.py;
// die Regeln für Wort, Satz und Sprache sind dieselben wie in zentrale/nachschlag.py.

type woerterbuch struct {
	datei  string
	mu     sync.Mutex
	bloeck map[string][]block // je Sprache, nach dem ersten Schlüssel geordnet
}

type block struct {
	erster    string
	ab, laeng int64
}

type worteintrag struct {
	kopf, laut, art string
	sinne           []string
}

func (w *woerterbuch) lade() error {
	w.mu.Lock()
	defer w.mu.Unlock()
	if w.bloeck != nil {
		return nil
	}
	f, err := os.Open(w.datei)
	if err != nil {
		return err
	}
	defer f.Close()
	i, err := f.Stat()
	if err != nil {
		return err
	}
	kopf, ende := make([]byte, 8), make([]byte, 8)
	if i.Size() < 24 {
		return errors.New("Wörterbuch unvollständig")
	}
	f.ReadAt(kopf, 0)
	f.ReadAt(ende, i.Size()-8)
	ab := int64(binary.BigEndian.Uint64(ende))
	if string(kopf) != "FOLIOWB1" || ab < 8 || ab > i.Size()-8 {
		return errors.New("Wörterbuch unvollständig")
	}
	d, err := io.ReadAll(flate.NewReader(io.NewSectionReader(f, ab, i.Size()-8-ab)))
	if err != nil {
		return err
	}
	b := map[string][]block{}
	for z := range strings.SplitSeq(string(d), "\n") {
		t := strings.Split(z, "\t")
		if len(t) != 4 {
			return errors.New("Wörterbuch unlesbar")
		}
		a, _ := strconv.ParseInt(t[2], 10, 64)
		l, _ := strconv.ParseInt(t[3], 10, 64)
		b[t[0]] = append(b[t[0]], block{t[1], a, l})
	}
	w.bloeck = b
	return nil
}

// such liefert die Einträge mit diesem Schlüssel und die Grundformen, auf die das Wort zurückgeht. Ist es genau so
// als Form verzeichnet (Bären), zählen gleich lautende Schlüssel (baren) nicht.
func (w *woerterbuch) such(sprache, wort, schl string) (e []worteintrag, grund []string) {
	if schl == "" || w.lade() != nil {
		return
	}
	l := w.bloeck[sprache]
	n := sort.Search(len(l), func(i int) bool { return l[i].erster > schl }) - 1
	if n < 0 {
		return
	}
	f, err := os.Open(w.datei)
	if err != nil {
		return
	}
	defer f.Close()
	d, err := io.ReadAll(flate.NewReader(io.NewSectionReader(f, l[n].ab, l[n].laeng)))
	if err != nil {
		return
	}
	var genau []string
	for z := range bytes.SplitSeq(d, []byte("\n")) {
		if len(z) <= len(schl) || z[len(schl)] != '\t' || string(z[:len(schl)]) != schl {
			continue
		}
		t := strings.Split(string(z), "\t")
		if t[1] == "F" && len(t) == 4 {
			g := strings.Split(t[2], "\x1f")
			if t[3] == wort || t[3] == strings.ToLower(wort) {
				genau = append(genau, g...)
			}
			grund = append(grund, g...)
		} else if len(t) == 6 {
			e = append(e, worteintrag{t[2], t[3], t[4], strings.Split(t[5], "\x1f")})
		}
	}
	if genau != nil {
		grund = genau
	}
	return
}

func (w *woerterbuch) kennt(sprache, wort string) bool {
	e, g := w.such(sprache, wort, schluessel(wort))
	return len(e)+len(g) > 0
}

// ---- Text aus einem PDF

const (
	bst   = `[\p{L}\p{M}\p{N}_]`
	klein = `[a-zäöüßà-ÿ]`
)

var (
	unsichtbar  = regexp.MustCompile("[\u00ad\u200b\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
	leer        = regexp.MustCompile(`[\s\p{Z}]+`)
	getrennt    = regexp.MustCompile(`(` + bst + `)[-‐¬]\s*\n\s*(` + klein + `)`)
	fuge        = regexp.MustCompile(`([\p{L}\p{M}]+)[^\S\n]*\n\s*(` + klein + `+)`)
	umbruch     = regexp.MustCompile(`\s*\n\s*`)
	satzgrenze  = regexp.MustCompile(bst + bst + `[.!?؟…][”“"»’)]*[0-9]*\s+["„“«(]?[A-ZÄÖÜÀ-Þ\x{0600}-\x{06ff}]`)
	satzende    = regexp.MustCompile(`[.!?؟][^\p{L}\p{M}\p{N}_]*$`)
	arabisch    = regexp.MustCompile(`[\x{0600}-\x{06ff}]`)
	kyrillisch  = regexp.MustCompile(`[\x{0400}-\x{04ff}]`)
	buchstaben  = regexp.MustCompile(`[\p{L}\p{M}]+`)
	genitiv     = regexp.MustCompile(`['’]s?$`)
	elision     = regexp.MustCompile(`(?i)^(?:[cdjlmnst]|qu|jusqu|lorsqu|puisqu)['’]`)
	enklitikon  = regexp.MustCompile(`(que|ne|ve)$`)
	faStreichen = regexp.MustCompile("[\u064b-\u065f\u0670\u0640\u200c-\u200f\\s]")
	faEndung    = regexp.MustCompile("\u200c?(?:های|ها|هایی|ترین|تر|ام|ات|اش|ای|ی|م|ش|ت)$")
	faGleich    = strings.NewReplacer("ي", "ی", "ى", "ی", "ك", "ک", "أ", "ا", "إ", "ا", "ۀ", "ه")
)

// Häufige kleine Wörter verraten die Sprache des Satzes
var kleineWoerter = map[string]map[string]bool{
	"de": menge("der die das und ist nicht ein eine einer eines einem einen mit von zu auf für im den dem des sich auch als wie es wird werden wurde sind durch bei nach oder aber über aus dass sie er wir"),
	"en": menge("the of and to in is that it for as with was on are by this be from or an which not at their has have were its they but his her"),
	"fr": menge("le la les des du et est une un que qui dans pour pas sur par au aux avec ce cette ses son sa ne il elle sont ou d l qu"),
	"la": menge("et in est non ad cum ut qui quae quod sed ex ab atque enim esse sunt per si autem ac quam nec vel eius"),
}

func menge(s string) map[string]bool {
	m := map[string]bool{}
	for _, w := range strings.Fields(s) {
		m[w] = true
	}
	return m
}

func glatt(t string) string { return unsichtbar.ReplaceAllString(norm.NFKC.String(t), "") }

func wortAus(t string) string {
	return strings.Trim(leer.ReplaceAllString(glatt(t), " "), " .,;:!?…()[]{}<>«»‹›„“”\"'‚‘’*/|،؛؟")
}

func schluessel(t string) string {
	t = strings.NewReplacer("’", "'", "œ", "oe", "æ", "ae", "ß", "ss").Replace(strings.ToLower(t))
	return strings.TrimSpace(strings.Map(func(r rune) rune {
		if unicode.Is(unicode.Mn, r) {
			return -1
		}
		return r
	}, norm.NFD.String(t)))
}

func eben(t string) string { return faGleich.Replace(faStreichen.ReplaceAllString(t, "")) }

func wortzeichen(r rune) bool {
	return r == '_' || unicode.IsLetter(r) || unicode.IsNumber(r) || unicode.IsMark(r)
}

func verbinde(t string) string {
	return strings.TrimSpace(leer.ReplaceAllString(getrennt.ReplaceAllString(t, "$1$2"), " "))
}

func sprache(wort, umfeld string) string {
	if arabisch.MatchString(wort) {
		return "fa"
	}
	if kyrillisch.MatchString(wort) {
		return "kyr"
	}
	worte, beste, zahl := buchstaben.FindAllString(strings.ToLower(umfeld), -1), "", 1
	for _, s := range []string{"de", "en", "fr", "la"} {
		n := 0
		for _, w := range worte {
			if kleineWoerter[s][w] {
				n++
			}
		}
		if n > zahl {
			beste, zahl = s, n
		}
	}
	return beste
}

// trennstriche ergänzt am Zeilenende, was das Original weglässt ("Lö", neue Zeile, "sungen").
func (b *woerterbuch) trennstriche(wort, umfeld string) string {
	if w := strings.TrimRight(wort, "-"); w != wort && w != "" {
		umfeld = regexp.MustCompile(`(^|[^\p{L}\p{M}\p{N}_])`+regexp.QuoteMeta(w)+`\s*\n(`+klein+`)`).ReplaceAllString(umfeld, "${1}"+strings.ReplaceAll(w, "$", "$$")+"-\n$2")
	}
	s := sprache(wort, umfeld)
	if kleineWoerter[s] == nil {
		return umfeld
	}
	return fuge.ReplaceAllStringFunc(umfeld, func(t string) string {
		m := fuge.FindStringSubmatch(t)
		if b.kennt(s, m[1]+m[2]) && !(b.kennt(s, m[1]) && b.kennt(s, m[2])) {
			return m[1] + "-\n" + m[2]
		}
		return t
	})
}

// ganzes: Das angetippte Stück kann die Hälfte eines getrennten Wortes sein oder nur ein Teil davon.
func ganzes(wort, umfeld string) string {
	if wort == "" || strings.Contains(wort, " ") {
		return wort
	}
	w := strings.TrimRight(wort, "-‐¬")
	if w == "" {
		return wort
	}
	umfeld = umbruch.ReplaceAllString(umfeld, "\n")
	strich := func(r rune) bool { return strings.ContainsRune("-‐¬", r) }
	var teile [][2]int
	for ab := 0; ; {
		i := strings.Index(umfeld[ab:], w)
		if i < 0 {
			break
		}
		a, e := ab+i, ab+i+len(w)
		teile = append(teile, [2]int{a, e})
		davor, n := utf8.DecodeLastRuneInString(umfeld[:a])
		danach, _ := utf8.DecodeRuneInString(umfeld[e:])
		geteilt := false
		if davor == '\n' {
			r, _ := utf8.DecodeLastRuneInString(umfeld[:a-n])
			geteilt = strich(r)
		}
		if !wortzeichen(davor) && davor != '-' && !geteilt && !wortzeichen(danach) && !strich(danach) {
			return wort
		}
		ab = e
	}
	q := regexp.QuoteMeta(w)
	if m := regexp.MustCompile(`(?:^|[^\p{L}\p{M}\p{N}_])(` + q + `)[-‐¬]\s*\n\s*(` + klein + `+)`).FindStringSubmatch(umfeld); m != nil {
		return m[1] + m[2]
	}
	if m := regexp.MustCompile(`(` + bst + `+)[-‐¬]\s*\n\s*(` + q + `)(?:$|[^\p{L}\p{M}\p{N}_])`).FindStringSubmatch(umfeld); m != nil {
		return m[1] + m[2]
	}
	if utf8.RuneCountInString(w) >= 3 { // in schiefen Scans greift die Auswahl des Originals manchmal zu kurz
		bestes, abstand := "", len(umfeld)+1
		for _, t := range teile {
			a, e := t[0], t[1]
			for a > 0 {
				r, n := utf8.DecodeLastRuneInString(umfeld[:a])
				if !wortzeichen(r) {
					break
				}
				a -= n
			}
			for e < len(umfeld) {
				r, n := utf8.DecodeRuneInString(umfeld[e:])
				if !wortzeichen(r) {
					break
				}
				e += n
			}
			d := max(a-len(umfeld)/2, len(umfeld)/2-a)
			if d < abstand && utf8.RuneCountInString(umfeld[a:e]) <= 40 {
				bestes, abstand = umfeld[a:e], d
			}
		}
		if bestes != "" {
			return bestes
		}
	}
	return w
}

// satzUm: der Satz, in dem das Wort steht; das Umfeld hat es ungefähr in der Mitte.
func satzUm(wort, umfeld string) string {
	t := verbinde(umfeld)
	mitte := -1
	for ab := 0; wort != ""; {
		i := strings.Index(t[ab:], wort)
		if i < 0 {
			break
		}
		s := ab + i
		if mitte < 0 || max(s-len(t)/2, len(t)/2-s) < max(mitte-len(t)/2, len(t)/2-mitte) {
			mitte = s
		}
		ab = s + len(wort)
	}
	if mitte < 0 {
		return ""
	}
	a, e := -1, -1
	for ab := 0; ab < len(t); {
		m := satzgrenze.FindStringIndex(t[ab:])
		if m == nil {
			break
		}
		// der neue Satz beginnt nach dem letzten Leerzeichen des Fundes
		g := ab + m[0] + strings.LastIndexFunc(t[ab+m[0]:ab+m[1]], unicode.IsSpace) + 1
		if g <= mitte {
			a = g
		} else {
			e = g
			break
		}
		ab = g
	}
	von, bis := max(a, 0), e
	if e < 0 {
		bis = len(t)
	}
	s := strings.TrimSpace(t[von:bis])
	// An den Rändern des Umfelds beginnt oder endet meist ein halbes Wort
	if i := strings.IndexByte(s, ' '); a < 0 && i >= 0 && i < max(1, mitte) {
		s = "… " + s[i+1:]
	}
	if e < 0 && strings.Contains(s, " ") && !satzende.MatchString(s) {
		if !strings.HasSuffix(s, wort) {
			s = s[:strings.LastIndexByte(s, ' ')]
		}
		s += " …"
	}
	if n := utf8.RuneCountInString(s); n < 25 || n > 400 {
		return ""
	}
	return s
}

// ---- Nachschlagen

const meisteZeilen = 12

var quellen = map[string]string{"de": "Wiktionary", "en": "FreeDict, Englisch", "fr": "FreeDict, Französisch", "la": "FreeDict, Latein", "fa": "Wiktionary, Persisch"}

type wortfund struct {
	Wort     string           `json:"wort"`
	Zusatz   string           `json:"zusatz"`
	Zeilen   []map[string]any `json:"zeilen"`
	Quelle   string           `json:"quelle"`
	Sprache  string           `json:"sprache"`
	Gesucht  string           `json:"gesucht"`
	Satz     string           `json:"satz"`
	Gestoert bool             `json:"gestoert"`
	Claude   bool             `json:"claude"`
}

func fund(e worteintrag, s string, sinne []string) *wortfund {
	laut := e.laut
	if laut != "" && s != "fa" {
		laut = "/" + laut + "/"
	}
	z := []string{}
	for _, x := range []string{laut, e.art} {
		if x != "" {
			z = append(z, x)
		}
	}
	f := &wortfund{Wort: e.kopf, Zusatz: strings.Join(z, "  ·  "), Quelle: quellen[s], Sprache: s}
	gesehen := map[string]bool{}
	for _, t := range sinne {
		if !gesehen[t] && len(f.Zeilen) < meisteZeilen {
			gesehen[t] = true
			f.Zeilen = append(f.Zeilen, map[string]any{"text": t, "rtl": rechtsher(t)})
		}
	}
	return f
}

func rechtsher(t string) bool {
	for _, r := range t {
		if unicode.In(r, unicode.Arabic, unicode.Hebrew) {
			return true
		} else if unicode.IsLetter(r) {
			return false
		}
	}
	return false
}

func (b *woerterbuch) fremd(wort, s string) *wortfund {
	formen := []string{wort, genitiv.ReplaceAllString(wort, "")}
	if s == "fr" {
		formen = append(formen, elision.ReplaceAllString(wort, ""))
	}
	if s == "la" {
		formen = append(formen, enklitikon.ReplaceAllString(wort, ""))
	}
	var alle []worteintrag
	var grund []string
	nimm := func(form string) (neu []string) {
		e, g := b.such(s, form, schluessel(form))
		for _, x := range e {
			if !slices.ContainsFunc(alle, func(y worteintrag) bool { return x.kopf == y.kopf }) {
				alle = append(alle, x)
			}
		}
		return g
	}
	for i, f := range formen {
		if i > 0 && (f == wort || i > 1 && len(alle)+len(grund) > 0) {
			continue
		}
		for _, g := range nimm(f) {
			if !slices.Contains(grund, g) {
				grund = append(grund, g)
			}
		}
	}
	for _, g := range grund {
		e, _ := b.such(s, g, schluessel(g))
		for _, x := range e {
			if x.kopf == g && !slices.ContainsFunc(alle, func(y worteintrag) bool { return x.kopf == y.kopf }) {
				alle = append(alle, x)
			}
		}
	}
	if len(alle) == 0 {
		return nil
	}
	// Genau so geschrieben, dann die Grundform, dann was sich nur in Akzenten oder Großschreibung unterscheidet
	rang := func(e worteintrag) int {
		switch {
		case s == "de" && e.kopf == wort:
			return 0
		case slices.Contains(grund, e.kopf):
			return 1
		case e.kopf == wort:
			return 2
		case e.kopf == strings.ToLower(wort):
			return 3
		}
		return 4
	}
	slices.SortStableFunc(alle, func(x, y worteintrag) int { return rang(x) - rang(y) })
	if rang(alle[0]) < 4 { // Bären sind keine Baren
		alle = slices.DeleteFunc(alle, func(e worteintrag) bool { return rang(e) == 4 })
	}
	var sinne []string
	for i, e := range alle {
		x := e.sinne
		if i == 0 && len(alle) > 1 && len(x) > 6 {
			x = x[:6]
		}
		if s == "de" && i > 0 { // anderes Wort: dazusagen, zu welchem die Bedeutung gehört
			x = slices.Clone(x)
			for j := range x {
				x[j] = e.kopf + ": " + x[j]
			}
		}
		sinne = append(sinne, x...)
	}
	return fund(alle[0], s, sinne)
}

func (b *woerterbuch) persisch(wort string) *wortfund {
	treffer := func(w string) (e []worteintrag) {
		for _, f := range []string{w, faEndung.ReplaceAllString(w, "")} {
			k := eben(f)
			if utf8.RuneCountInString(k) < 2 {
				continue
			}
			x, g := b.such("fa", f, k)
			for _, form := range g {
				y, _ := b.such("fa", form, eben(form))
				for _, z := range y {
					if z.kopf == form {
						x = append(x, z)
					}
				}
			}
			if len(x) > 0 {
				return x
			}
		}
		return nil
	}
	alle := treffer(wort)
	if alle == nil && !strings.Contains(wort, " ") { // manche PDFs geben die Buchstaben verkehrt herum her
		r := []rune(wort)
		slices.Reverse(r)
		alle = treffer(string(r))
	}
	if alle == nil {
		return nil
	}
	var sinne []string
	for i, e := range alle[:min(3, len(alle))] {
		for _, t := range e.sinne {
			if i > 0 {
				t = e.kopf + ": " + t
			}
			sinne = append(sinne, t)
		}
	}
	return fund(alle[0], "fa", sinne)
}

// schlage sucht wie die Zentrale, nur ohne DWDS, Wikipedia und Claude. nil: steht hier nicht.
func (b *woerterbuch) schlage(roh, umfeld string) *wortfund {
	umfeld = glatt(umfeld)
	if r := []rune(umfeld); len(r) > 1500 {
		umfeld = string(r[:1500])
	}
	wort := wortAus(roh)
	if wort == "" || utf8.RuneCountInString(wort) > 80 || b.lade() != nil {
		return nil
	}
	umfeld = b.trennstriche(wort, umfeld)
	wort = ganzes(wort, umfeld)
	s := sprache(wort, umfeld)
	reihe := map[string][]string{"en": {"en", "fr", "la", "de"}, "fr": {"fr", "en", "la", "de"}, "la": {"la", "en", "fr", "de"}, "kyr": {}}[s]
	if reihe == nil {
		reihe = []string{"de", "en", "fr", "la"}
	}
	var f *wortfund
	if s == "fa" {
		f = b.persisch(wort)
	} else {
		for _, x := range reihe {
			if f = b.fremd(wort, x); f != nil {
				break
			}
		}
	}
	if f == nil {
		return nil
	}
	f.Gesucht, f.Satz = wort, satzUm(wort, umfeld)
	return f
}
