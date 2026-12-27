package health

import (
	"context"
	"errors"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestLive(t *testing.T) {
	rec := httptest.NewRecorder()
	Live(rec, httptest.NewRequest(http.MethodGet, "/healthz", nil))
	if rec.Code != http.StatusOK || rec.Body.String() != "{\"status\":\"ok\"}\n" {
		t.Fatalf("%d %q", rec.Code, rec.Body.String())
	}
}

func TestReady(t *testing.T) {
	logger := slog.New(slog.DiscardHandler)
	ok := func(context.Context) error { return nil }
	down := func(context.Context) error { return errors.New("connection refused") }

	cases := []struct {
		checks map[string]Check
		status int
		body   string
	}{
		{nil, 200, `{"status":"ok"}`},
		{map[string]Check{"database": ok}, 200, `{"status":"ok","checks":{"database":"ok"}}`},
		{map[string]Check{"database": down}, 503, `{"status":"unavailable","checks":{"database":"error"}}`},
	}
	for _, c := range cases {
		rec := httptest.NewRecorder()
		Ready(logger, c.checks)(rec, httptest.NewRequest(http.MethodGet, "/readyz", nil))
		if rec.Code != c.status || rec.Body.String() != c.body+"\n" {
			t.Errorf("checks %v: %d %q", c.checks, rec.Code, rec.Body.String())
		}
	}
}
