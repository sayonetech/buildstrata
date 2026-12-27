package database

import (
	"context"
	"strings"
	"testing"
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

func TestOpenHidesTheURL(t *testing.T) {
	_, err := Open(context.Background(), "postgres://u:secret@db:5432/app?sslmode=bogus")
	if err == nil || strings.Contains(err.Error(), "secret") {
		t.Fatalf("err = %v", err)
	}
}
