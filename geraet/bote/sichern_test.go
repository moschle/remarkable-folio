package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// Nur Texte unter "Schreiben" gehen hinaus, nichts aus gesperrten Ordnern darunter, und jede Fassung nur einmal.
func TestTexteSichern(t *testing.T) {
	const ord, roman, brief, sperr, amt, blatt1 = "00000000-0000-4000-8000-000000000001", "00000000-0000-4000-8000-000000000002",
		"00000000-0000-4000-8000-000000000003", "00000000-0000-4000-8000-000000000004", "00000000-0000-4000-8000-000000000005", "00000000-0000-4000-8000-00000000000a"
	dir := t.TempDir()
	schreib := func(name, inhalt string) {
		p := filepath.Join(dir, name)
		os.MkdirAll(filepath.Dir(p), 0o700)
		if err := os.WriteFile(p, []byte(inhalt), 0o600); err != nil {
			t.Fatal(err)
		}
	}
	getippt := func(zusatz string) string {
		return kopf + strings.Repeat(" ", 43-len(kopf)) + string([]byte{byte(len(zusatz)), 0, 0, 0, 0, 0, 0, 7}) + zusatz
	}
	buch := func(id, name, eltern string) {
		schreib(id+".metadata", `{"visibleName":"`+name+`","type":"DocumentType","parent":"`+eltern+`"}`)
		schreib(id+".content", `{"fileType":"notebook","cPages":{"pages":[{"id":"`+blatt1+`"}]}}`)
		schreib(id+"/"+blatt1+".rm", getippt(name))
	}
	schreib(ord+".metadata", `{"visibleName":"Schreiben","type":"CollectionType","parent":""}`)
	schreib(sperr+".metadata", `{"visibleName":"Unterlagen","type":"CollectionType","parent":"`+ord+`"}`)
	buch(roman, "Roman", ord)
	buch(brief, "Brief", "")
	buch(amt, "Bescheid", sperr)

	d := &dokumente{dir: dir}
	merk := filepath.Join(t.TempDir(), "texte.json")
	var kamen []string
	netz := true
	sende := func(roh []byte) bool {
		var o dokument
		json.Unmarshal(roh, &o)
		if netz {
			kamen = append(kamen, o.Name+":"+string(o.Seiten[0].RM[51:]))
		}
		return netz
	}
	d.texteSichern(merk, sende)
	d.texteSichern(merk, sende)
	if len(kamen) != 1 || kamen[0] != "Roman:Roman" {
		t.Fatalf("gesichert %q", kamen)
	}
	netz = false
	schreib(roman+"/"+blatt1+".rm", getippt("neu"))
	d.texteSichern(merk, sende)
	netz = true
	d.texteSichern(merk, sende)
	d.texteSichern(merk, sende)
	if len(kamen) != 2 || kamen[1] != "Roman:neu" {
		t.Fatalf("nach der Änderung %q", kamen)
	}
}
