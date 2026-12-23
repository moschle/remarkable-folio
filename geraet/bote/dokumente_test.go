package main

import "testing"

// Claude sieht nichts aus Verwaltung/Unterlagen, auch nicht tiefer darunter, im Papierkorb oder mit abgerissener Ordnerkette.
func TestFrei(t *testing.T) {
	m := map[string]meta{
		"o":  {Name: " verwaltung ", Typ: "CollectionType"},
		"u":  {Name: "2026", Typ: "CollectionType", Eltern: "o"},
		"a":  {Name: "Bescheid", Typ: "DocumentType", Eltern: "u"},
		"s":  {Name: "Schreiben", Typ: "CollectionType"},
		"b":  {Name: "Roman", Typ: "DocumentType", Eltern: "s"},
		"c":  {Name: "weg", Typ: "DocumentType", Eltern: "trash"},
		"d":  {Name: "gelöscht", Typ: "DocumentType", Deleted: true},
		"e":  {Name: "verwaist", Typ: "DocumentType", Eltern: "fehlt"},
		"f":  {Name: "Unterlagen", Typ: "CollectionType", Eltern: "s"},
		"g":  {Name: "Vertrag", Typ: "DocumentType", Eltern: "f"},
		"k1": {Name: "Kreis", Typ: "CollectionType", Eltern: "k2"},
		"k2": {Name: "Kreis", Typ: "CollectionType", Eltern: "k1"},
		"v":  {Name: "Verwaltung 2026", Typ: "CollectionType"},
		"h":  {Name: "Steuer", Typ: "DocumentType", Eltern: "v"},
		"w":  {Name: "Alte Unterlagen", Typ: "CollectionType", Eltern: "s"},
		"i":  {Name: "Miete", Typ: "DocumentType", Eltern: "w"},
		"j":  {Name: "Unterlagen zur Vorlesung", Typ: "DocumentType", Eltern: "s"},
	}
	for id, soll := range map[string]bool{"a": false, "b": true, "c": false, "d": false, "e": false, "g": false, "k1": false, "h": false, "i": false, "j": true} {
		if frei(m, id, false) != soll {
			t.Errorf("%s: frei=%v", id, !soll)
		}
	}
}
