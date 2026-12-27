package httpx

import (
	"bytes"
	"io"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"app/internal/logging"
)

func TestRequestIDKeepsAValidIDAndReplacesABadOne(t *testing.T) {
	var seen string
	h := RequestID(http.HandlerFunc(func(_ http.ResponseWriter, r *http.Request) { seen = logging.RequestID(r.Context()) }))

	for incoming, keep := range map[string]bool{"abc-123@lb": true, "": false, "no spaces": false, strings.Repeat("a", 256): false} {
		req := httptest.NewRequest(http.MethodGet, "/", nil)
		req.Header.Set(RequestIDHeader, incoming)
		rec := httptest.NewRecorder()
		h.ServeHTTP(rec, req)

		got := rec.Header().Get(RequestIDHeader)
		if got != seen || (keep && got != incoming) || (!keep && (got == incoming || len(got) != 36)) {
			t.Errorf("incoming %q: header %q, context %q", incoming, got, seen)
		}
	}
}

func TestAccessLogAndRecover(t *testing.T) {
	var out bytes.Buffer
	logger := logging.New(&out, slog.LevelInfo, false)
	fail := func(w http.ResponseWriter, _ *http.Request) { w.WriteHeader(http.StatusInternalServerError) }
	mux := http.NewServeMux()
	mux.HandleFunc("/boom", func(http.ResponseWriter, *http.Request) { panic("boom") })
	mux.HandleFunc("/ok", func(w http.ResponseWriter, _ *http.Request) { _, _ = io.WriteString(w, "ok") })
	mux.HandleFunc("/healthz", func(w http.ResponseWriter, _ *http.Request) { w.WriteHeader(http.StatusNoContent) })
	h := RequestID(AccessLog(logger, Recover(logger, fail, mux)))

	for path, status := range map[string]int{"/boom": 500, "/ok": 200, "/healthz": 204} {
		rec := httptest.NewRecorder()
		h.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, path+"?email=x", nil))
		if rec.Code != status {
			t.Errorf("%s: status %d, want %d", path, rec.Code, status)
		}
	}
	text := out.String()
	for _, want := range []string{"msg=panic", "error=boom", "path=/boom status=500", "path=/ok status=200", "request_id="} {
		if !strings.Contains(text, want) {
			t.Errorf("log has no %q:\n%s", want, text)
		}
	}
	if strings.Contains(text, "/healthz") || strings.Contains(text, "email=x") {
		t.Errorf("probe or query string logged:\n%s", text)
	}
}

func TestRecoverRepanicsOnAbort(t *testing.T) {
	logger := logging.New(io.Discard, slog.LevelInfo, false)
	h := Recover(logger, nil, http.HandlerFunc(func(http.ResponseWriter, *http.Request) { panic(http.ErrAbortHandler) }))
	defer func() {
		if recover() != http.ErrAbortHandler { //nolint:errorlint // the sentinel itself
			t.Fatal("want http.ErrAbortHandler to go on up")
		}
	}()
	h.ServeHTTP(httptest.NewRecorder(), httptest.NewRequest(http.MethodGet, "/", nil))
}

func TestSecurityHeaders(t *testing.T) {
	ok := http.HandlerFunc(func(http.ResponseWriter, *http.Request) {})
	for _, hsts := range []bool{false, true} {
		rec := httptest.NewRecorder()
		SecurityHeaders(hsts, ok).ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/", nil))
		if rec.Header().Get("X-Content-Type-Options") != "nosniff" || !strings.Contains(rec.Header().Get("Content-Security-Policy"), "default-src 'none'") {
			t.Fatalf("headers = %v", rec.Header())
		}
		if (rec.Header().Get("Strict-Transport-Security") != "") != hsts {
			t.Fatalf("hsts %v: headers = %v", hsts, rec.Header())
		}
	}
}

func TestCORS(t *testing.T) {
	ok := http.HandlerFunc(func(http.ResponseWriter, *http.Request) {})
	ask := func(h http.Handler, origin string) string {
		req := httptest.NewRequest(http.MethodGet, "/", nil)
		req.Header.Set("Origin", origin)
		rec := httptest.NewRecorder()
		h.ServeHTTP(rec, req)
		return rec.Header().Get("Access-Control-Allow-Origin")
	}
	allowed := CORS([]string{"http://localhost:5173"}, ok)
	if ask(allowed, "http://localhost:5173") != "http://localhost:5173" || ask(allowed, "https://evil.example") != "" {
		t.Fatal("CORS allowed the wrong origins")
	}
	if ask(CORS(nil, ok), "http://localhost:5173") != "" {
		t.Fatal("no origins configured: want no CORS headers")
	}
}

func TestStatusWriterDefaultsTo200(t *testing.T) {
	rec := httptest.NewRecorder()
	w := &statusWriter{ResponseWriter: rec}
	_, _ = w.Write([]byte("x"))
	w.WriteHeader(http.StatusTeapot)
	if w.status != http.StatusOK || w.Unwrap() != rec {
		t.Fatalf("status = %d", w.status)
	}
}
