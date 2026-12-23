package main

import (
	"bufio"
	"bytes"
	"encoding/base64"
	"encoding/binary"
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"time"
)

// Diese Ordner bleiben für Claude unsichtbar, samt allem darunter. Bei Ordnern genügt, dass das Wort im Namen
// vorkommt ("Verwaltung 2026", "Alte Unterlagen"): lieber einer zu viel gesperrt. Dokumente nur bei genau diesem Namen.
var gesperrt = map[string]bool{"verwaltung": true, "unterlagen": true, "verwaltungsunterlagen": true}

func istGesperrt(e meta) bool {
	n := strings.ToLower(strings.TrimSpace(e.Name))
	if gesperrt[n] {
		return true
	}
	return e.Typ == "CollectionType" && (strings.Contains(n, "verwaltung") || strings.Contains(n, "unterlagen"))
}

// dokumente liest die Notizbücher von xochitl.
type dokumente struct{ dir, sicherung string }

type meta struct {
	Name   string `json:"visibleName"`
	Typ    string `json:"type"`
	Eltern string `json:"parent"`
	Zeit   string `json:"lastModified"`
	// Nebensachen roh, damit eine ungewohnte Form nicht das ganze Dokument unsichtbar macht
	Auf     json.RawMessage `json:"lastOpened"`
	Seite   json.RawMessage `json:"lastOpenedPage"`
	Deleted bool            `json:"deleted"`
}

type eintrag struct {
	ID        string `json:"id"`
	Name      string `json:"name"`
	Ordner    string `json:"ordner"`
	Geaendert string `json:"geaendert"`
	Art       string `json:"art"` // "text" oder "pdf"
	Groesse   int64  `json:"groesse,omitempty"`
	ms        int64
}

type seite struct {
	ID string `json:"id"`
	RM []byte `json:"rm"`
}

type dokument struct {
	ID     string  `json:"id"`
	Name   string  `json:"name"`
	Seiten []seite `json:"seiten"`
}

var uuidForm = regexp.MustCompile(`^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$`)
var errGesperrt = errors.New("nicht freigegeben")

func (d *dokumente) alle() (map[string]meta, error) {
	l, err := filepath.Glob(filepath.Join(d.dir, "*.metadata"))
	if err != nil {
		return nil, err
	}
	m := make(map[string]meta, len(l))
	for _, f := range l {
		roh, err := os.ReadFile(f)
		var e meta
		if err == nil && json.Unmarshal(roh, &e) == nil {
			m[strings.TrimSuffix(filepath.Base(f), ".metadata")] = e
		}
	}
	return m, nil
}

// frei: nicht gelöscht, nicht im Papierkorb, nirgends in einem gesperrten Ordner, Ordnerkette vollständig.
// Mit "alles" gelten die gesperrten Ordner nicht: Mailanhänge wählt man selbst.
func frei(m map[string]meta, id string, alles bool) bool {
	for i := 0; i < 50; i++ {
		e, ok := m[id]
		if !ok || e.Deleted || (!alles && istGesperrt(e)) {
			return false
		}
		if e.Eltern == "" {
			return true
		}
		id = e.Eltern
	}
	return false
}

type seitenkopf struct {
	ID      string          `json:"id"`
	Deleted json.RawMessage `json:"deleted"`
	Idx     struct {
		Value string `json:"value"`
	} `json:"idx"` // danach ordnet das Gerät die Seiten
}

type blatt struct {
	PDF   int    `json:"pdf"` // Seite im PDF, -1: auf dem Gerät eingefügt
	RM    []byte `json:"rm,omitempty"`
	Weg   bool   `json:"weg,omitempty"` // am Gerät gelöscht
	datei string
}

// schreibePDF hängt PDF und Handschrift als Teil eines JSON-Objekts an, ohne sie ganz in den Speicher zu holen.
func (d *dokumente) schreibePDF(w *bufio.Writer, id string, l []blatt) error {
	f, err := os.Open(d.pdf(id))
	if err != nil {
		return err
	}
	defer f.Close()
	w.WriteString(`,"pdf":"`)
	k := base64.NewEncoder(base64.StdEncoding, w)
	if _, err := io.Copy(k, f); err != nil {
		return err
	}
	k.Close()
	w.WriteString(`","blaetter":[`)
	for i, b := range l {
		if i > 0 {
			w.WriteByte(',')
		}
		if b.datei != "" {
			if b.RM, err = os.ReadFile(b.datei); err != nil && !os.IsNotExist(err) {
				return err
			}
		}
		j, _ := json.Marshal(b)
		w.Write(j)
	}
	w.WriteByte(']')
	return nil
}

// aufgeschlagen nennt die zuletzt offene Seite, gezählt ab 1 wie in blaetter ohne die gelöschten; 0 wenn unbekannt.
func (d *dokumente) aufgeschlagen(id string, e meta, zahl int) int {
	roh, err := os.ReadFile(filepath.Join(d.dir, id+".content"))
	var c struct {
		CPages struct {
			Letzte struct {
				Value string `json:"value"`
			} `json:"lastOpened"`
			Pages []seitenkopf `json:"pages"`
		} `json:"cPages"`
	}
	if err == nil && json.Unmarshal(roh, &c) == nil && c.CPages.Letzte.Value != "" {
		l := c.CPages.Pages
		sort.SliceStable(l, func(i, j int) bool { return l[i].Idx.Value < l[j].Idx.Value })
		n := 0
		for _, s := range l {
			if s.Deleted != nil {
				continue
			}
			if n++; s.ID == c.CPages.Letzte.Value {
				return n
			}
		}
	}
	if n, err := strconv.Atoi(string(e.Seite)); err == nil && n >= 0 && n < zahl {
		return n + 1
	}
	return 0
}

// blaetter liefert die Seiten eines PDFs in der Reihenfolge des Geräts samt Handschrift.
func (d *dokumente) blaetter(id string) ([]blatt, error) {
	roh, err := os.ReadFile(filepath.Join(d.dir, id+".content"))
	if err != nil {
		return nil, err
	}
	var c struct {
		CPages struct {
			Pages []struct {
				seitenkopf
				Redir *struct {
					Value int `json:"value"`
				} `json:"redir"`
			} `json:"pages"`
		} `json:"cPages"`
		Pages []string `json:"pages"`
		Karte []int    `json:"redirectionPageMap"`
	}
	if err := json.Unmarshal(roh, &c); err != nil {
		return nil, err
	}
	sort.SliceStable(c.CPages.Pages, func(i, j int) bool { return c.CPages.Pages[i].Idx.Value < c.CPages.Pages[j].Idx.Value })
	l := []blatt{}
	dazu := func(s string, n int) {
		b := blatt{PDF: n}
		if uuidForm.MatchString(s) {
			b.datei = filepath.Join(d.dir, id, s+".rm")
		}
		l = append(l, b)
	}
	for _, s := range c.CPages.Pages {
		n := -1
		if s.Redir != nil {
			n = s.Redir.Value
		}
		if s.Deleted != nil {
			if n >= 0 { // die Zentrale soll wissen, dass diese Seite mit Absicht fehlt
				l = append(l, blatt{PDF: n, Weg: true})
			}
			continue
		}
		dazu(s.ID, n)
	}
	if len(c.CPages.Pages) == 0 {
		for i, s := range c.Pages {
			if i < len(c.Karte) {
				i = c.Karte[i]
			}
			dazu(s, i)
		}
	}
	return l, nil
}

func (d *dokumente) seitenliste(id string) []string {
	roh, err := os.ReadFile(filepath.Join(d.dir, id+".content"))
	var c struct {
		Art    string `json:"fileType"`
		CPages struct {
			Pages []seitenkopf `json:"pages"`
		} `json:"cPages"`
		Pages []string `json:"pages"`
	}
	if err != nil || json.Unmarshal(roh, &c) != nil || (c.Art != "notebook" && c.Art != "") {
		return nil
	}
	sort.SliceStable(c.CPages.Pages, func(i, j int) bool { return c.CPages.Pages[i].Idx.Value < c.CPages.Pages[j].Idx.Value })
	l := []string{}
	for _, s := range c.CPages.Pages {
		if s.Deleted == nil && uuidForm.MatchString(s.ID) {
			l = append(l, s.ID)
		}
	}
	if len(l) == 0 {
		for _, s := range c.Pages {
			if uuidForm.MatchString(s) {
				l = append(l, s)
			}
		}
	}
	return l
}

const kopf = "reMarkable .lines file, version=6"

// Blockarten in .rm-Seiten
const (
	markiert = 3
	strich   = 5
	getippt  = 7
)

// hatBlock geht nur die Blockköpfe durch und sucht eine der Blockarten.
func hatBlock(pfad string, arten ...byte) bool {
	f, err := os.Open(pfad)
	if err != nil {
		return false
	}
	defer f.Close()
	k := make([]byte, 43)
	if _, err := io.ReadFull(f, k); err != nil || !bytes.HasPrefix(k, []byte(kopf)) {
		return false
	}
	b := make([]byte, 8)
	for {
		if _, err := io.ReadFull(f, b); err != nil {
			return false
		}
		if bytes.IndexByte(arten, b[7]) >= 0 {
			return true
		}
		if _, err := f.Seek(int64(binary.LittleEndian.Uint32(b)), io.SeekCurrent); err != nil {
			return false
		}
	}
}

// liste nennt PDFs und beschriebene Notizbücher, zuletzt benutzte zuerst; für Mailanhänge auch aus den gesperrten Ordnern.
func (d *dokumente) liste(n int, mail bool) ([]eintrag, error) {
	m, err := d.alle()
	if err != nil {
		return nil, err
	}
	l := []eintrag{}
	for id, e := range m {
		if e.Typ != "DocumentType" || !uuidForm.MatchString(id) || !frei(m, id, mail) {
			continue
		}
		ms, _ := strconv.ParseInt(e.Zeit, 10, 64)
		if auf, _ := strconv.ParseInt(strings.Trim(string(e.Auf), `"`), 10, 64); !mail && auf > ms {
			ms = auf // für Claude zählt, was zuletzt offen war
		}
		l = append(l, eintrag{id, e.Name, m[e.Eltern].Name, time.UnixMilli(ms).Format("2006-01-02T15:04"), "text", 0, ms})
	}
	sort.Slice(l, func(i, j int) bool { return l[i].ms > l[j].ms })
	aus := []eintrag{}
	for _, e := range l {
		if len(aus) == n {
			break
		}
		if i, err := os.Stat(d.pdf(e.ID)); err == nil {
			e.Art, e.Groesse = "pdf", i.Size()
			aus = append(aus, e)
			continue
		}
		for _, s := range d.seitenliste(e.ID) {
			if mail {
				if _, err := os.Stat(filepath.Join(d.dir, e.ID, s+".rm")); err == nil {
					aus = append(aus, e)
					break
				}
			} else if hatBlock(filepath.Join(d.dir, e.ID, s+".rm"), strich, getippt) {
				aus = append(aus, e)
				break
			}
		}
	}
	return aus, nil
}

// notizseiten nennt die Kennungen der beschriebenen Seiten eines Dokuments, für die Seitenübersicht des Originals.
func (d *dokumente) notizseiten(id string) []string {
	aus := []string{}
	if !uuidForm.MatchString(id) {
		return aus
	}
	l, _ := filepath.Glob(filepath.Join(d.dir, id, "*.rm"))
	for _, f := range l {
		if hatBlock(f, markiert, strich, getippt) {
			aus = append(aus, strings.TrimSuffix(filepath.Base(f), ".rm"))
		}
	}
	return aus
}

func (d *dokumente) pdf(id string) string { return filepath.Join(d.dir, id+".pdf") }

func (d *dokumente) erlaubt(id string, alles bool) (meta, error) {
	m, err := d.alle()
	if err != nil || !uuidForm.MatchString(id) || !frei(m, id, alles) || m[id].Typ != "DocumentType" {
		return meta{}, errGesperrt
	}
	return m[id], nil
}

// seiten liefert die beschriebenen Seiten; für Mailanhänge (alles) auch die im alten Format.
func (d *dokumente) seiten(id string, alles bool) (*dokument, error) {
	e, err := d.erlaubt(id, alles)
	if err != nil {
		return nil, err
	}
	o := &dokument{ID: id, Name: e.Name, Seiten: []seite{}}
	for _, s := range d.seitenliste(id) {
		p := filepath.Join(d.dir, id, s+".rm")
		if !alles && !hatBlock(p, strich, getippt) {
			continue
		}
		roh, err := os.ReadFile(p)
		if alles && os.IsNotExist(err) {
			continue // nie beschrieben
		}
		if err != nil {
			return nil, err
		}
		o.Seiten = append(o.Seiten, seite{s, roh})
	}
	return o, nil
}

func (d *dokumente) seite(id, s string) ([]byte, error) {
	if _, err := d.erlaubt(id, false); err != nil || !uuidForm.MatchString(s) {
		return nil, errGesperrt
	}
	return os.ReadFile(filepath.Join(d.dir, id, s+".rm"))
}

func (d *dokumente) schreibe(id, s string, alt, neu []byte) error {
	if !bytes.HasPrefix(neu, []byte(kopf)) {
		return errors.New("keine Seite")
	}
	p := filepath.Join(d.dir, id, s+".rm")
	i, err := os.Stat(p)
	if err != nil {
		return err
	}
	dir := filepath.Join(d.sicherung, id)
	if err := os.MkdirAll(dir, 0o700); err != nil {
		return err
	}
	if err := schreibeSicher(filepath.Join(dir, time.Now().Format("2006-01-02_150405")+"_"+s+".rm"), alt, 0o600); err != nil {
		return err
	}
	jetzt, err := os.ReadFile(p)
	if err != nil || !bytes.Equal(jetzt, alt) {
		return errors.New("Seite wurde zwischendurch geändert")
	}
	return schreibeSicher(p, neu, i.Mode().Perm())
}
