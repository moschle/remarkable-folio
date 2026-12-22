package main

import (
	"bytes"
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

// Diese Ordner bleiben für Claude unsichtbar, samt allem darunter.
var gesperrt = map[string]bool{"verwaltung": true, "unterlagen": true, "verwaltungsunterlagen": true}

// dokumente liest die Notizbücher von xochitl.
type dokumente struct{ dir, sicherung string }

type meta struct {
	Name    string `json:"visibleName"`
	Typ     string `json:"type"`
	Eltern  string `json:"parent"`
	Zeit    string `json:"lastModified"`
	Deleted bool   `json:"deleted"`
}

type eintrag struct {
	ID        string `json:"id"`
	Name      string `json:"name"`
	Ordner    string `json:"ordner"`
	Geaendert string `json:"geaendert"`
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
func frei(m map[string]meta, id string) bool {
	for i := 0; i < 50; i++ {
		e, ok := m[id]
		if !ok || e.Deleted || gesperrt[strings.ToLower(strings.TrimSpace(e.Name))] {
			return false
		}
		if e.Eltern == "" {
			return true
		}
		id = e.Eltern
	}
	return false
}

func (d *dokumente) seitenliste(id string) []string {
	roh, err := os.ReadFile(filepath.Join(d.dir, id+".content"))
	var c struct {
		Art    string `json:"fileType"`
		CPages struct {
			Pages []struct {
				ID      string          `json:"id"`
				Deleted json.RawMessage `json:"deleted"`
			} `json:"pages"`
		} `json:"cPages"`
		Pages []string `json:"pages"`
	}
	if err != nil || json.Unmarshal(roh, &c) != nil || (c.Art != "notebook" && c.Art != "") {
		return nil
	}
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

// hatText geht nur die Blockköpfe durch; Block 7 ist der getippte Text.
func hatText(pfad string) bool {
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
		if b[7] == 7 {
			return true
		}
		if _, err := f.Seek(int64(binary.LittleEndian.Uint32(b)), io.SeekCurrent); err != nil {
			return false
		}
	}
}

func (d *dokumente) liste(n int) ([]eintrag, error) {
	m, err := d.alle()
	if err != nil {
		return nil, err
	}
	l := []eintrag{}
	for id, e := range m {
		if e.Typ != "DocumentType" || !uuidForm.MatchString(id) || !frei(m, id) {
			continue
		}
		ms, _ := strconv.ParseInt(e.Zeit, 10, 64)
		l = append(l, eintrag{id, e.Name, m[e.Eltern].Name, time.UnixMilli(ms).Format("2006-01-02T15:04"), ms})
	}
	sort.Slice(l, func(i, j int) bool { return l[i].ms > l[j].ms })
	aus := []eintrag{}
	for _, e := range l {
		if len(aus) == n {
			break
		}
		for _, s := range d.seitenliste(e.ID) {
			if hatText(filepath.Join(d.dir, e.ID, s+".rm")) {
				aus = append(aus, e)
				break
			}
		}
	}
	return aus, nil
}

func (d *dokumente) erlaubt(id string) (meta, error) {
	m, err := d.alle()
	if err != nil || !uuidForm.MatchString(id) || !frei(m, id) || m[id].Typ != "DocumentType" {
		return meta{}, errGesperrt
	}
	return m[id], nil
}

func (d *dokumente) seiten(id string) (*dokument, error) {
	e, err := d.erlaubt(id)
	if err != nil {
		return nil, err
	}
	o := &dokument{ID: id, Name: e.Name, Seiten: []seite{}}
	for _, s := range d.seitenliste(id) {
		p := filepath.Join(d.dir, id, s+".rm")
		if !hatText(p) {
			continue
		}
		roh, err := os.ReadFile(p)
		if err != nil {
			return nil, err
		}
		o.Seiten = append(o.Seiten, seite{s, roh})
	}
	return o, nil
}

func (d *dokumente) seite(id, s string) ([]byte, error) {
	if _, err := d.erlaubt(id); err != nil || !uuidForm.MatchString(s) {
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
