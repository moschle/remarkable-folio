package main

import (
	"context"
	"crypto/tls"
	"net"
	"net/http"
	"os"
	"time"
)

// heimweg sucht den Weg zum Heimserver: zu Hause direkt, sonst durch den Tunnel (../tunnel). Ein Weg zählt erst, wenn
// sich die Zentrale mit ihrem Zertifikat ausgewiesen hat; in fremden Netzen kann dieselbe Adresse jemand anders sein.
type heimweg struct {
	tls          *tls.Config
	direkt       func(context.Context, string, string) (net.Conn, error)
	tunnel       string // Adresse des Tunnels am Gerät
	eingerichtet string // gibt es diese Datei, ist der Tunnel eingerichtet
	vorsprung    time.Duration
	imNetz       func() bool
}

func (f *heimweg) waehle(ctx context.Context, netz, adr string) (net.Conn, error) {
	type erg struct {
		c   net.Conn
		err error
	}
	ctx, ab := context.WithTimeout(ctx, 20*time.Second)
	defer ab()
	aus := make(chan erg, 2)
	los := func(w func(context.Context, string, string) (net.Conn, error), adr string, frist time.Duration) {
		go func() {
			ctx, ab := context.WithTimeout(ctx, frist)
			defer ab()
			c, err := w(ctx, netz, adr)
			if err == nil {
				t := tls.Client(c, f.tls)
				if err = t.HandshakeContext(ctx); err != nil {
					c.Close()
				} else {
					c = t
				}
			}
			if err != nil {
				c = nil
			}
			aus <- erg{c, err}
		}()
	}
	los(f.direkt, adr, 5*time.Second)
	offen, zweiter := 1, time.After(f.vorsprung)
	tunnelAuf := func() {
		zweiter = nil
		if _, err := os.Stat(f.eingerichtet); err == nil && f.imNetz() {
			los(f.direkt, f.tunnel, 20*time.Second)
			offen++
		}
	}
	var letzter error
	for offen > 0 {
		select {
		case <-zweiter:
			tunnelAuf()
		case e := <-aus:
			offen--
			if e.err == nil {
				rest := offen
				go func() { // der langsamere Weg wird nicht mehr gebraucht
					for ; rest > 0; rest-- {
						if e := <-aus; e.c != nil {
							e.c.Close()
						}
					}
				}()
				return e.c, nil
			}
			letzter = e.err
			if zweiter != nil {
				tunnelAuf()
			}
		}
	}
	return nil, letzter
}

// imNetz: WLAN verbunden? Das USB-Netz (10.11.99.1) und Adressen ohne Router zählen nicht.
func imNetz() bool {
	l, _ := net.InterfaceAddrs()
	for _, a := range l {
		if n, ok := a.(*net.IPNet); ok && n.IP.To4() != nil && n.IP.IsGlobalUnicast() && !n.IP.Equal(net.IPv4(10, 11, 99, 1)) {
			return true
		}
	}
	return false
}

func (f *heimweg) an(t *http.Transport) {
	t.DialContext = f.direkt
	if f.tls != nil {
		t.DialTLSContext = f.waehle
	}
}
