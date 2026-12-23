package main

import (
	"io"
	"net"
	"testing"
	"time"
)

func TestDurchreichenUndRuhe(t *testing.T) {
	server, _ := net.Listen("tcp", "127.0.0.1:0")
	go func() {
		c, _ := server.Accept()
		io.Copy(c, c)
		c.Close()
	}()
	l, _ := net.Listen("tcp", "127.0.0.1:0")
	var d net.Dialer
	tu := &tunnel{ziel: server.Addr().String(), waehle: d.DialContext, bereit: make(chan struct{}), zuletzt: time.Now()}
	go tu.nimm(l)
	c, err := net.Dial("tcp", l.Addr().String())
	if err != nil {
		t.Fatal(err)
	}
	c.Write([]byte("hallo")) // vor der Verbindung mit Tailscale geschrieben, darf nicht verloren gehen
	time.Sleep(50 * time.Millisecond)
	close(tu.bereit)
	b := make([]byte, 5)
	c.SetReadDeadline(time.Now().Add(2 * time.Second))
	if _, err := io.ReadFull(c, b); err != nil || string(b) != "hallo" {
		t.Fatal(string(b), err)
	}
	if tu.ruhig(0) {
		t.Fatal("offene Verbindung gilt als Ruhe")
	}
	c.Close()
	time.Sleep(100 * time.Millisecond)
	if !tu.ruhig(0) || tu.ruhig(time.Minute) {
		t.Fatal("Ruhe falsch erkannt")
	}
}
