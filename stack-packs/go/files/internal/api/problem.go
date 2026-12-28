package api

import (
	"encoding/json"
	"net/http"
	"strings"

	"github.com/danielgtaylor/huma/v2"

	"app/internal/logging"
)

// ProblemContentType is the media type of every API error (RFC 9457).
const ProblemContentType = "application/problem+json"

// Problem is every API error: RFC 9457 problem details plus `code` (stable, for clients to branch on) and the
// `request_id` (to find the request in the logs).
//
//	{"type": "about:blank", "title": "Not Found", "status": 404, "detail": "No such route.",
//	 "instance": "/api/v1/things/9", "code": "not_found", "request_id": "..."}
//
// A validation error adds `errors`, one entry per bad field. Return huma.Error404NotFound(...) and friends from an
// operation: Huma builds a Problem through huma.NewError (set in init below), and fillProblem adds the request's
// path and id. List each code in docs/.
type Problem struct {
	Type      string              `json:"type" doc:"A URI reference for the problem type; about:blank when there is none."`
	Title     string              `json:"title" doc:"The HTTP status text."`
	Status    int                 `json:"status" doc:"The HTTP status code."`
	Detail    string              `json:"detail,omitempty" doc:"What went wrong, for a person."`
	Instance  string              `json:"instance,omitempty" doc:"The path of the request."`
	Code      string              `json:"code" doc:"A stable error code, for programs."`
	RequestID string              `json:"request_id,omitempty" doc:"The request id (X-Request-ID)."`
	Errors    []*huma.ErrorDetail `json:"errors,omitempty" doc:"One entry per invalid field."`
}

func (p *Problem) Error() string  { return p.Detail }
func (p *Problem) GetStatus() int { return p.Status }

// ContentType makes Huma answer with application/problem+json.
func (p *Problem) ContentType(ct string) string {
	if ct == "application/json" {
		return ProblemContentType
	}
	return ct
}

// Code is the default error code for an HTTP status: "invalid" for 422, "rate_limited" for 429, "server_error" for
// 500, else the status text in snake case ("not_found", "method_not_allowed").
func Code(status int) string {
	switch status {
	case http.StatusUnprocessableEntity:
		return "invalid"
	case http.StatusTooManyRequests:
		return "rate_limited"
	case http.StatusInternalServerError:
		return "server_error"
	}
	return strings.ReplaceAll(strings.ToLower(http.StatusText(status)), " ", "_")
}

// NewProblem builds a Problem; errs become its `errors` entries.
func NewProblem(status int, detail string, errs ...error) *Problem {
	p := &Problem{Type: "about:blank", Title: http.StatusText(status), Status: status, Detail: detail, Code: Code(status)}
	for _, err := range errs {
		if err == nil {
			continue
		}
		if d, ok := err.(huma.ErrorDetailer); ok { //nolint:errorlint // Huma passes its details unwrapped
			p.Errors = append(p.Errors, d.ErrorDetail())
		} else {
			p.Errors = append(p.Errors, &huma.ErrorDetail{Message: err.Error()})
		}
	}
	return p
}

func init() {
	huma.NewError = func(status int, msg string, errs ...error) huma.StatusError {
		return NewProblem(status, msg, errs...)
	}
}

// fillProblem is a Huma transformer: it adds the path and the request id to every Problem an operation answers with.
func fillProblem(ctx huma.Context, _ string, v any) (any, error) {
	if p, ok := v.(*Problem); ok {
		if p.Instance == "" {
			p.Instance = ctx.URL().Path
		}
		if p.RequestID == "" {
			p.RequestID = logging.RequestID(ctx.Context())
		}
	}
	return v, nil
}

// WriteProblem answers a plain net/http request (outside Huma) with a Problem.
func WriteProblem(w http.ResponseWriter, r *http.Request, status int, detail string) {
	p := NewProblem(status, detail)
	p.Instance = r.URL.Path
	p.RequestID = logging.RequestID(r.Context())
	w.Header().Set("Content-Type", ProblemContentType)
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(p) // the client hung up: nothing to do
}
