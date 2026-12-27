package logging

import (
	"bytes"
	"context"
	"encoding/json"
	"log/slog"
	"strings"
	"testing"
)

func TestJSONLineWithRequestIDAndMasking(t *testing.T) {
	var out bytes.Buffer
	logger := New(&out, slog.LevelInfo, true).With("service", "api")
	ctx := WithRequestID(context.Background(), "req-1")

	logger.InfoContext(ctx, "signed in", slog.Group("user", "id", 7, "Email", "a@example.com", slog.Group("auth", "access_token", "t")))

	var line map[string]any
	if err := json.Unmarshal(out.Bytes(), &line); err != nil {
		t.Fatalf("not one JSON line: %q", out.String())
	}
	if line["request_id"] != "req-1" || line["service"] != "api" {
		t.Fatalf("line = %v", line)
	}
	user, _ := line["user"].(map[string]any)
	auth, _ := user["auth"].(map[string]any)
	if user["Email"] != Redacted || auth["access_token"] != Redacted || user["id"] != float64(7) {
		t.Fatalf("user = %v", user)
	}
}

func TestTextAndLevel(t *testing.T) {
	var out bytes.Buffer
	logger := New(&out, slog.LevelWarn, false).WithGroup("g")

	logger.Info("hidden")
	logger.Warn("shown", "password", "hunter2")

	if text := out.String(); strings.Contains(text, "hidden") || strings.Contains(text, "hunter2") || !strings.Contains(text, "g.password="+Redacted) {
		t.Fatalf("out = %q", text)
	}
	if RequestID(context.Background()) != "" {
		t.Fatal("no request id outside a request")
	}
}

func TestMasked(t *testing.T) {
	for key, want := range map[string]bool{"user_id": false, "PHONE_NUMBER": true, "api_key": true, "path": false} {
		if Masked(key) != want {
			t.Errorf("Masked(%q) = %v", key, !want)
		}
	}
}
