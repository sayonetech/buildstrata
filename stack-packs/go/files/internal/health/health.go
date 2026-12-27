// Package health serves the probes: /healthz (the process answers) and /readyz (it can serve: every check passes).
package health

import (
	"context"
	"encoding/json"
	"log/slog"
	"net/http"
	"time"
)

// Timeout bounds each readiness check, so a hung database answers 503 instead of hanging the probe.
const Timeout = 2 * time.Second

// Check returns nil when what it checks works.
type Check func(context.Context) error

type report struct {
	Status string            `json:"status"`
	Checks map[string]string `json:"checks,omitempty"`
}

func write(w http.ResponseWriter, status int, body report) {
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(body) // the client hung up: nothing to do
}

// Live is /healthz: always 200 {"status":"ok"}. It checks nothing else, so a slow database never restarts the app.
func Live(w http.ResponseWriter, _ *http.Request) {
	write(w, http.StatusOK, report{Status: "ok"})
}

// Ready is /readyz: 200 when every check passes, else 503, with each check's result ("ok" or "error").
func Ready(logger *slog.Logger, checks map[string]Check) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		body := report{Status: "ok", Checks: map[string]string{}}
		status := http.StatusOK
		for name, check := range checks {
			ctx, cancel := context.WithTimeout(r.Context(), Timeout)
			err := check(ctx)
			cancel()
			if err != nil {
				logger.WarnContext(r.Context(), "readiness check failed", slog.String("check", name), slog.Any("error", err))
				body.Checks[name], body.Status, status = "error", "unavailable", http.StatusServiceUnavailable
				continue
			}
			body.Checks[name] = "ok"
		}
		write(w, status, body)
	}
}
