// Package logging builds the app's logger (log/slog): text or JSON on stdout, the request id on every line logged
// with a request's context, and personal or secret values masked by key.
//
// Log ids, not personal data. Masking looks at attribute keys only, never at the message text:
//
//	slog.InfoContext(ctx, "booking created", "booking_id", id)   // good
//	slog.InfoContext(ctx, "login", "email", email)               // "email" is masked: [REDACTED]
package logging

import (
	"context"
	"io"
	"log/slog"
	"strings"
)

// Redacted replaces the value of every masked key.
const Redacted = "[REDACTED]"

// masked are the key fragments whose values never reach a log line (case-insensitive, anywhere in the key):
// Rails' generated filter list plus authorization, cookie and phone. Add your own here.
var masked = []string{
	"passw", "email", "secret", "token", "_key", "crypt", "salt", "certificate", "otp", "ssn", "cvv", "cvc",
	"authorization", "cookie", "phone",
}

// Masked reports whether a key's value is hidden in logs.
func Masked(key string) bool {
	key = strings.ToLower(key)
	for _, part := range masked {
		if strings.Contains(key, part) {
			return true
		}
	}
	return false
}

func mask(_ []string, attr slog.Attr) slog.Attr {
	if attr.Value.Kind() != slog.KindGroup && Masked(attr.Key) {
		return slog.String(attr.Key, Redacted)
	}
	return attr
}

// New returns a logger writing to w at level: JSON when json is true, else text.
func New(w io.Writer, level slog.Level, json bool) *slog.Logger {
	opts := &slog.HandlerOptions{Level: level, ReplaceAttr: mask}
	var handler slog.Handler
	if json {
		handler = slog.NewJSONHandler(w, opts)
	} else {
		handler = slog.NewTextHandler(w, opts)
	}
	return slog.New(contextHandler{handler})
}

type requestIDKey struct{}

// WithRequestID returns a context carrying the request id.
func WithRequestID(ctx context.Context, id string) context.Context {
	return context.WithValue(ctx, requestIDKey{}, id)
}

// RequestID returns the request id in ctx, or "" outside a request.
func RequestID(ctx context.Context) string {
	id, _ := ctx.Value(requestIDKey{}).(string)
	return id
}

// contextHandler adds request_id to every record logged with a request's context (slog.InfoContext and friends).
// On a logger made with WithGroup, it lands inside that group.
type contextHandler struct{ slog.Handler }

func (h contextHandler) Handle(ctx context.Context, record slog.Record) error {
	if id := RequestID(ctx); id != "" {
		record.AddAttrs(slog.String("request_id", id))
	}
	return h.Handler.Handle(ctx, record)
}

func (h contextHandler) WithAttrs(attrs []slog.Attr) slog.Handler {
	return contextHandler{h.Handler.WithAttrs(attrs)}
}

func (h contextHandler) WithGroup(name string) slog.Handler {
	return contextHandler{h.Handler.WithGroup(name)}
}
