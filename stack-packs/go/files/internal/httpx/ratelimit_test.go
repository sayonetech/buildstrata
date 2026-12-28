package httpx

import (
	"bytes"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

func TestTakeRefillsOverAMinute(t *testing.T) {
	c := newClientLimiter(2)
	now := time.Now()
	for i := range 2 {
		if c.take("a", now) != 0 {
			t.Fatalf("request %d of 2 at once is allowed", i+1)
		}
	}
	wait := c.take("a", now)
	if wait <= 0 || wait > 30*time.Second {
		t.Fatalf("third request: wait %v, want up to 30s", wait)
	}
	if c.take("b", now) != 0 {
		t.Fatal("another client has its own bucket")
	}
	// A refused request spends nothing: after the wait, one more goes through.
	if c.take("a", now.Add(wait)) != 0 {
		t.Fatal("after the wait, one more request is allowed")
	}
}

func TestIdleClientsAreDropped(t *testing.T) {
	c := newClientLimiter(1)
	now := time.Now()
	c.take("a", now)
	c.take("b", now.Add(30*time.Second))
	c.take("b", now.Add(61*time.Second))
	if _, ok := c.clients["a"]; ok || len(c.clients) != 1 {
		t.Fatalf("clients = %v", c.clients)
	}
}

func TestClientOf(t *testing.T) {
	req := httptest.NewRequest(http.MethodGet, "/", nil)
	req.RemoteAddr = "10.0.0.1:5000"
	req.Header.Add("X-Forwarded-For", "6.6.6.6, 203.0.113.9")
	if got := clientOf(req, false, new(atomic.Bool)); got != "10.0.0.1" {
		t.Fatalf("without a proxy: %q", got)
	}
	if got := clientOf(req, true, new(atomic.Bool)); got != "203.0.113.9" {
		t.Fatalf("behind a proxy, the address it appended: %q", got)
	}
	req.Header.Del("X-Forwarded-For")
	if got := clientOf(req, true, new(atomic.Bool)); got != "10.0.0.1" {
		t.Fatalf("no header: %q", got)
	}
	req.RemoteAddr = "pipe"
	if got := clientOf(req, false, new(atomic.Bool)); got != "pipe" {
		t.Fatalf("not an address: %q", got)
	}
	req.RemoteAddr = "10.0.0.1:5000"
	req.Header.Set("X-Forwarded-For", "not-an-address")
	if got := clientOf(req, true, new(atomic.Bool)); got != "10.0.0.1" {
		t.Fatalf("an unreadable hop counts by the connection: %q", got)
	}
}

// #107: one client is one key, however its address is written, and an IPv6 client cannot step through its /64.
func TestClientKey(t *testing.T) {
	for in, want := range map[string]string{
		"203.0.113.9":            "203.0.113.9",
		"203.0.113.9:4711":       "203.0.113.9",
		"::ffff:203.0.113.9":     "203.0.113.9",
		"[::ffff:203.0.113.9]:1": "203.0.113.9",
		"2001:db8::1":            "2001:db8::/64",
		"2001:db8::2":            "2001:db8::/64",
		"[2001:db8::1]":          "2001:db8::/64",
		"[2001:db8::1]:443":      "2001:db8::/64",
		"fe80::1%eth0":           "fe80::/64",
		"2001:db8:0:1::1":        "2001:db8:0:1::/64",
	} {
		if got, ok := clientKey(in); !ok || got != want {
			t.Errorf("clientKey(%q) = %q, %v; want %q", in, got, ok, want)
		}
	}
	for _, in := range []string{"", "unknown", "203.0.113.9:x", "[2001:db8::1"} {
		if got, ok := clientKey(in); ok {
			t.Errorf("clientKey(%q) = %q; want no key", in, got)
		}
	}
	req := httptest.NewRequest(http.MethodGet, "/", nil)
	req.RemoteAddr = "10.0.0.1:5000"
	req.Header.Set("X-Forwarded-For", "203.0.113.9:4711")
	if got := clientOf(req, true, new(atomic.Bool)); got != "203.0.113.9" {
		t.Fatalf("a hop with a port: %q", got)
	}
}

func TestRateLimitSkipsTheExemptPaths(t *testing.T) {
	ok := http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) { w.WriteHeader(http.StatusOK) })
	fail := func(w http.ResponseWriter, _ *http.Request) { w.WriteHeader(http.StatusTooManyRequests) }
	h := RateLimit(1, false, []string{"/healthz"}, fail, ok)
	codes := []int{}
	for _, path := range []string{"/healthz", "/healthz", "/a", "/b"} {
		rec := httptest.NewRecorder()
		h.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, path, nil))
		codes = append(codes, rec.Code)
	}
	if codes[0] != 200 || codes[1] != 200 || codes[2] != 200 || codes[3] != 429 {
		t.Fatalf("codes = %v", codes)
	}
}

// PR #109 review: an unreadable hop is logged once per limiter, cut short, and still counted by the connection.
func TestUnreadableHopWarnsOnce(t *testing.T) {
	var logs bytes.Buffer
	before := slog.Default()
	slog.SetDefault(slog.New(slog.NewTextHandler(&logs, nil)))
	t.Cleanup(func() { slog.SetDefault(before) })
	var warned atomic.Bool
	req := httptest.NewRequest(http.MethodGet, "/", nil)
	req.RemoteAddr = "10.0.0.1:5000"
	req.Header.Set("X-Forwarded-For", "unknown-"+strings.Repeat("x", 100))
	for range 3 {
		if got := clientOf(req, true, &warned); got != "10.0.0.1" {
			t.Fatalf("counted as %q", got)
		}
	}
	if n := strings.Count(logs.String(), "cannot be read"); n != 1 {
		t.Fatalf("warned %d times: %s", n, logs.String())
	}
	if strings.Contains(logs.String(), strings.Repeat("x", 70)) || !strings.Contains(logs.String(), "...") {
		t.Fatalf("the hop is not cut short: %s", logs.String())
	}
}
