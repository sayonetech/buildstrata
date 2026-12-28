package httpx

import (
	"net/http"
	"net/http/httptest"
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
	if got := clientOf(req, false); got != "10.0.0.1" {
		t.Fatalf("without a proxy: %q", got)
	}
	if got := clientOf(req, true); got != "203.0.113.9" {
		t.Fatalf("behind a proxy, the address it appended: %q", got)
	}
	req.Header.Del("X-Forwarded-For")
	if got := clientOf(req, true); got != "10.0.0.1" {
		t.Fatalf("no header: %q", got)
	}
	req.RemoteAddr = "pipe"
	if got := clientOf(req, false); got != "pipe" {
		t.Fatalf("no port: %q", got)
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
