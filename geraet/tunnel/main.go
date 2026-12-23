// Tunnel: bringt den Boten unterwegs über Tailscale zum Heimserver. systemd startet ihn erst, wenn der Bote ihn
// braucht (folio-tunnel.socket), und nach fünf Minuten Ruhe beendet er sich. Zu Hause läuft er nicht.
//
//	tunnel anmelden <gerätename>   einmalig: zeigt den Anmeldelink und merkt sich die Adresse des Heimservers
package main

import (
	"context"
	"errors"
	"fmt"
	"io"
	"log"
	"net"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"

	"tailscale.com/envknob"
	"tailscale.com/ipn"
	"tailscale.com/tsnet"
)

const ruhe = 5 * time.Minute

func main() {
	log.SetFlags(0)
	envknob.SetNoLogsNoSupport() // nichts an Tailscales Protokollserver
	basis := os.Getenv("FOLIO")
	if basis == "" {
		basis = "/home/root/folio"
	}
	dir := filepath.Join(basis, "daten", "tunnel")
	if err := os.MkdirAll(dir, 0o700); err != nil {
		log.Fatal(err)
	}
	s := &tsnet.Server{Dir: dir, Hostname: "remarkable", UserLogf: func(string, ...any) {}, Logf: func(string, ...any) {}}
	ziel := filepath.Join(dir, "ziel")
	if len(os.Args) == 3 && os.Args[1] == "anmelden" {
		if err := anmelden(s, os.Args[2], ziel); err != nil {
			log.Fatal(err)
		}
		s.Close()
		return
	}
	adr, err := os.ReadFile(ziel)
	if err != nil {
		log.Fatal("noch nicht angemeldet")
	}
	l, err := net.FileListener(os.NewFile(3, "socket"))
	if err != nil {
		log.Fatal(err)
	}
	t := &tunnel{ziel: strings.TrimSpace(string(adr)), waehle: s.Dial, bereit: make(chan struct{}), zuletzt: time.Now()}
	go func() {
		ctx, ab := context.WithTimeout(context.Background(), 45*time.Second)
		defer ab()
		if _, err := s.Up(ctx); err != nil {
			log.Print("Tailscale: ", err) // auch: Anmeldung abgelaufen
			os.Exit(1)
		}
		close(t.bereit)
	}()
	go t.nimm(l)
	for !t.ruhig(ruhe) {
		time.Sleep(15 * time.Second)
	}
	s.Close()
}

type tunnel struct {
	ziel    string
	waehle  func(context.Context, string, string) (net.Conn, error)
	bereit  chan struct{}
	mu      sync.Mutex
	offen   int
	zuletzt time.Time
}

func (t *tunnel) zaehle(n int) {
	t.mu.Lock()
	defer t.mu.Unlock()
	t.offen += n
	t.zuletzt = time.Now()
}

func (t *tunnel) ruhig(d time.Duration) bool {
	t.mu.Lock()
	defer t.mu.Unlock()
	return t.offen == 0 && time.Since(t.zuletzt) > d
}

func (t *tunnel) nimm(l net.Listener) {
	for {
		c, err := l.Accept()
		if err != nil {
			if errors.Is(err, net.ErrClosed) {
				return
			}
			time.Sleep(time.Second)
			continue
		}
		go t.verbinde(c)
	}
}

func (t *tunnel) verbinde(c net.Conn) {
	t.zaehle(1)
	defer t.zaehle(-1)
	defer c.Close()
	select {
	case <-t.bereit:
	case <-time.After(40 * time.Second):
		return
	}
	ctx, ab := context.WithTimeout(context.Background(), 15*time.Second)
	z, err := t.waehle(ctx, "tcp", t.ziel)
	ab()
	if err != nil {
		log.Print("Heimserver: ", err)
		return
	}
	defer z.Close()
	fertig := make(chan struct{}, 2)
	kopiere := func(nach, von net.Conn) {
		io.Copy(nach, von)
		fertig <- struct{}{}
	}
	go kopiere(z, c)
	go kopiere(c, z)
	<-fertig
}

func anmelden(s *tsnet.Server, name, ziel string) error {
	lc, err := s.LocalClient()
	if err != nil {
		return err
	}
	ctx, ab := context.WithTimeout(context.Background(), 12*time.Hour)
	defer ab()
	link := ""
	for {
		st, err := lc.Status(ctx)
		if err != nil {
			return err
		}
		if st.AuthURL != "" && st.AuthURL != link {
			link = st.AuthURL
			fmt.Println("LINK", link)
		}
		if st.BackendState == ipn.Running.String() {
			namen := []string{}
			for _, p := range st.Peer {
				namen = append(namen, p.HostName)
				if strings.EqualFold(p.HostName, name) && len(p.TailscaleIPs) > 0 {
					adr := net.JoinHostPort(p.TailscaleIPs[0].String(), "8788")
					if err := os.WriteFile(ziel, []byte(adr+"\n"), 0o600); err != nil {
						return err
					}
					fmt.Println("FERTIG", adr)
					return nil
				}
			}
			return fmt.Errorf("angemeldet, aber kein Gerät %q; vorhanden: %s", name, strings.Join(namen, ", "))
		}
		time.Sleep(2 * time.Second)
	}
}
