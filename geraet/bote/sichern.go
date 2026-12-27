package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"log"
	"os"
	"sort"
	"strings"
)

// Texte aus dem Ordner "Schreiben" gehen als Seiten an die Zentrale, die daraus Markdown mit Verlauf macht. So gibt es
// die Texte auch dann außerhalb des Geräts, wenn kein Rechner läuft. Nur diese Richtung; am Gerät ändert sich nichts.

const schreibordner = "schreiben"

// imSchreibordner: liegt irgendwo unter einem Ordner dieses Namens.
func imSchreibordner(m map[string]meta, id string) bool {
	for i := 0; i < 50; i++ {
		e, ok := m[id]
		if !ok || e.Eltern == "" {
			return false
		}
		id = e.Eltern
		if o := m[id]; o.Typ == "CollectionType" && strings.EqualFold(strings.TrimSpace(o.Name), schreibordner) {
			return true
		}
	}
	return false
}

// texteSichern schickt jedes Notizbuch, das sich seit dem letzten Mal geändert hat. sende meldet, ob es angekommen ist.
func (d *dokumente) texteSichern(merkdatei string, sende func([]byte) bool) {
	m, err := d.alle()
	if err != nil {
		return
	}
	stand := map[string]string{}
	if roh, err := os.ReadFile(merkdatei); err == nil {
		json.Unmarshal(roh, &stand)
	}
	ids := []string{}
	for id, e := range m {
		if e.Typ == "DocumentType" && frei(m, id, false) && imSchreibordner(m, id) {
			ids = append(ids, id)
		}
	}
	sort.Strings(ids)
	neu := false
	for _, id := range ids {
		o, err := d.seiten(id, false)
		if err != nil || len(o.Seiten) == 0 {
			continue
		}
		h := sha256.New()
		h.Write([]byte(o.Name + "\x00"))
		for _, s := range o.Seiten {
			h.Write([]byte(s.ID))
			h.Write(s.RM)
		}
		summe := hex.EncodeToString(h.Sum(nil))
		if stand[id] == summe {
			continue
		}
		roh, err := json.Marshal(o)
		if err != nil || len(roh) > 48<<20 {
			continue
		}
		if !sende(roh) {
			break // kein Netz: beim nächsten Mal
		}
		stand[id], neu = summe, true
	}
	if neu {
		roh, _ := json.Marshal(stand)
		if err := schreibeSicher(merkdatei, roh, 0o600); err != nil {
			log.Print("Texte sichern: ", err)
		}
	}
}
