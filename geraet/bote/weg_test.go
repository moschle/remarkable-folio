package main

import (
	"context"
	"crypto/tls"
	"crypto/x509"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func TestHeimweg(t *testing.T) {
	echt := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { w.Write([]byte("echt")) }))
	defer echt.Close()
	pool := x509.NewCertPool()
	pool.AddCert(echt.Certificate())
	fremd, _ := net.Listen("tcp", "127.0.0.1:0") // fremdes Gerät mit derselben Adresse
	go func() {
		for {
			c, err := fremd.Accept()
			if err != nil {
				return
			}
			c.Write([]byte("HTTP/1.1 200 OK\r\n\r\n"))
			c.Close()
		}
	}()
	defer fremd.Close()
	da := filepath.Join(t.TempDir(), "ziel")
	os.WriteFile(da, nil, 0o600)
	tot := "127.0.0.1:1"
	E := echt.Listener.Addr().String()
	F := fremd.Addr().String()
	for _, f := range []struct {
		name, direkt, tunnel, datei string
		netz, gut                   bool
	}{
		{"zu Hause", E, tot, da, true, true},
		{"unterwegs", tot, E, da, true, true},
		{"fremdes Gerät unter der Adresse", F, E, da, true, true},
		{"nicht eingerichtet", tot, E, da + "x", true, false},
		{"ohne WLAN", tot, E, da, false, false},
		{"beides tot", tot, tot, da, true, false},
	} {
		w := &heimweg{tls: &tls.Config{RootCAs: pool, ServerName: "example.com"}, direkt: kurzeWahl, tunnel: f.tunnel, eingerichtet: f.datei, vorsprung: 50 * time.Millisecond, imNetz: func() bool { return f.netz }}
		c, err := w.waehle(context.Background(), "tcp", f.direkt)
		if (err == nil) != f.gut {
			t.Error(f.name, err)
		}
		if w.ebenZu() == f.gut { // nur ein gescheiterter Versuch lässt die nächste Seite nicht warten
			t.Error(f.name, "ebenZu", w.ebenZu())
		}
		if c != nil {
			c.Close()
		}
	}
}
