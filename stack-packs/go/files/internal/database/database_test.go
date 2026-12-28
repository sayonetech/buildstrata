package database

import (
	"context"
	"strings"
	"testing"
	"time"
)

func TestSupported(t *testing.T) {
	for url, want := range map[string]bool{
		"postgres://u:p@localhost:5432/app":   true,
		"postgresql://u:p@localhost:5432/app": true,
		"mysql://u:p@localhost:3306/app":      false,
		"::":                                  false,
	} {
		if Supported(url) != want {
			t.Errorf("Supported(%q) = %v", url, !want)
		}
	}
}

func TestOpenDoesNotConnectAndPingFails(t *testing.T) {
	// Port 1 on this machine: nothing listens, so the ping fails at once.
	pool, err := Open(context.Background(), "postgres://u:p@127.0.0.1:1/app?connect_timeout=1")
	if err != nil {
		t.Fatal(err)
	}
	defer pool.Close()
	if pool.Ping(context.Background()) == nil {
		t.Fatal("want the ping to fail")
	}
}

func TestOpenSetsTimeoutsUnlessTheURLDoes(t *testing.T) {
	pool, err := Open(context.Background(), "postgres://u:p@127.0.0.1:1/app")
	if err != nil {
		t.Fatal(err)
	}
	defer pool.Close()
	conn := pool.Config().ConnConfig
	if conn.RuntimeParams["statement_timeout"] != "30000" || conn.ConnectTimeout != ConnectTimeout {
		t.Fatalf("statement_timeout %q, connect timeout %v", conn.RuntimeParams["statement_timeout"], conn.ConnectTimeout)
	}

	own, err := Open(context.Background(), "postgres://u:p@127.0.0.1:1/app?statement_timeout=60000&connect_timeout=2")
	if err != nil {
		t.Fatal(err)
	}
	defer own.Close()
	conn = own.Config().ConnConfig
	if conn.RuntimeParams["statement_timeout"] != "60000" || conn.ConnectTimeout != 2*time.Second {
		t.Fatalf("the URL's own values: %q, %v", conn.RuntimeParams["statement_timeout"], conn.ConnectTimeout)
	}
}

func TestOpenHidesTheURL(t *testing.T) {
	_, err := Open(context.Background(), "postgres://u:secret@db:5432/app?sslmode=bogus")
	if err == nil || strings.Contains(err.Error(), "secret") {
		t.Fatalf("err = %v", err)
	}
}
