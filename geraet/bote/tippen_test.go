package main

import (
	"io"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
	"testing"
)

func TestTippenStand(t *testing.T) {
	b := &bote{tippen: filepath.Join(t.TempDir(), "tippen.json"), portal: neuesPortal("http://127.0.0.1:1/")}
	s := httptest.NewServer(b.wege())
	defer s.Close()
	lies := func() string {
		a, err := http.Get(s.URL + "/tippen")
		if err != nil {
			t.Fatal(err)
		}
		defer a.Body.Close()
		d, _ := io.ReadAll(a.Body)
		return strings.TrimSpace(string(d))
	}
	lege := func(d string) int {
		a, err := http.Post(s.URL+"/tippen", "application/json", strings.NewReader(d))
		if err != nil {
			t.Fatal(err)
		}
		a.Body.Close()
		return a.StatusCode
	}
	if g := lies(); g != "{}" {
		t.Fatal("ohne Stand:", g)
	}
	gut := `{"sprache":"fa","fa":{"lektion":3}}`
	if c := lege(gut); c != 200 {
		t.Fatal(c)
	}
	for _, d := range []string{`{"halb`, `[]`, ``, `{"z":"` + strings.Repeat("x", 300<<10) + `"}`} {
		if c := lege(d); c != 400 {
			t.Error("angenommen:", c, d[:min(len(d), 20)])
		}
	}
	if g := lies(); g != gut {
		t.Error("Stand verändert:", g)
	}
}
