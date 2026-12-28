package config

import (
	"log/slog"
	"strings"
	"testing"
)

func env(values map[string]string) func(string) string {
	return func(name string) string { return values[name] }
}

func TestDefaults(t *testing.T) {
	cfg, err := Load(env(nil))
	if err != nil {
		t.Fatal(err)
	}
	if cfg.Port != DefaultPort || cfg.Env != "production" || cfg.LogLevel != slog.LevelInfo || cfg.LogJSON {
		t.Fatalf("defaults = %+v", cfg)
	}
	if cfg.APIDocs || cfg.Development() || len(cfg.CORSOrigins) != 0 || cfg.SentryEnvironment != "production" {
		t.Fatalf("defaults = %+v", cfg)
	}
	if cfg.RateLimit != DefaultRateLimit || cfg.TrustProxy {
		t.Fatalf("defaults = %+v", cfg)
	}
}

func TestValues(t *testing.T) {
	cfg, err := Load(env(map[string]string{
		"PORT":                  "9000",
		"APP_ENV":               "Development",
		"LOG_LEVEL":             "debug",
		"LOG_FORMAT":            "json",
		"CORS_ORIGINS":          "http://localhost:5173, https://app.example.com,",
		"DATABASE_URL":          "postgres://u:p@db:5432/app",
		"SENTRY_DSN":            "https://public-key-at-sentry.example.com/1",
		"SENTRY_ENVIRONMENT":    "local",
		"API_DOCS_ENABLED":      "false",
		"RATE_LIMIT_PER_MINUTE": "20",
		"TRUST_PROXY":           "true",
	}))
	if err != nil {
		t.Fatal(err)
	}
	if cfg.Port != 9000 || cfg.Env != "development" || cfg.LogLevel != slog.LevelDebug || !cfg.LogJSON {
		t.Fatalf("cfg = %+v", cfg)
	}
	if len(cfg.CORSOrigins) != 2 || cfg.CORSOrigins[1] != "https://app.example.com" {
		t.Fatalf("CORSOrigins = %q", cfg.CORSOrigins)
	}
	if cfg.APIDocs || !cfg.Development() || cfg.SentryEnvironment != "local" || cfg.DatabaseURL == "" || cfg.SentryDSN == "" {
		t.Fatalf("cfg = %+v", cfg)
	}
	if cfg.RateLimit != 20 || !cfg.TrustProxy {
		t.Fatalf("cfg = %+v", cfg)
	}
}

func TestDocsOnInDevelopment(t *testing.T) {
	cfg, err := Load(env(map[string]string{"APP_ENV": "test"}))
	if err != nil || !cfg.APIDocs {
		t.Fatalf("APIDocs = %v, err = %v", cfg.APIDocs, err)
	}
}

func TestBadValuesAreAllReported(t *testing.T) {
	_, err := Load(env(map[string]string{
		"PORT":                  "70000",
		"LOG_LEVEL":             "loud",
		"CORS_ORIGINS":          "localhost:3000,https://ok.example.com/path",
		"API_DOCS_ENABLED":      "maybe",
		"RATE_LIMIT_PER_MINUTE": "0",
		"TRUST_PROXY":           "perhaps",
	}))
	if err == nil {
		t.Fatal("want an error")
	}
	for _, name := range []string{"PORT", "LOG_LEVEL", `"localhost:3000"`, `"https://ok.example.com/path"`, "API_DOCS_ENABLED", "RATE_LIMIT_PER_MINUTE", "TRUST_PROXY"} {
		if !strings.Contains(err.Error(), name) {
			t.Errorf("error %q does not name %s", err, name)
		}
	}
}
