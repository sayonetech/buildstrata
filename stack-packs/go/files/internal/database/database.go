// Package database opens the connection pool to DATABASE_URL (PostgreSQL, through pgx).
//
// The pool connects on first use, so the app starts while the database is still coming up; /readyz says when it
// answers. Pass the pool to the code that needs it (sqlc, GORM's pgx driver or plain pgx).
package database

import (
	"context"
	"errors"
	"net/url"
	"strconv"
	"time"

	"github.com/jackc/pgx/v5/pgxpool"
)

// Supported reports whether this starter has a driver for the URL's scheme: postgres:// or postgresql://.
// Another database (D3) needs its own driver here.
func Supported(databaseURL string) bool {
	u, err := url.Parse(databaseURL)
	return err == nil && (u.Scheme == "postgres" || u.Scheme == "postgresql")
}

// StatementTimeout is how long the server lets one statement run before it cancels it, unless DATABASE_URL sets
// statement_timeout itself (?statement_timeout=60000, in milliseconds). A query that needs longer sets its own with
// SET LOCAL statement_timeout in its transaction.
const StatementTimeout = 30 * time.Second

// ConnectTimeout bounds opening one connection, unless DATABASE_URL sets connect_timeout (in seconds).
const ConnectTimeout = 5 * time.Second

// Open returns a pool for databaseURL without connecting.
func Open(ctx context.Context, databaseURL string) (*pgxpool.Pool, error) {
	cfg, err := pgxpool.ParseConfig(databaseURL)
	if err != nil {
		// The error text can hold the password: keep only that the URL is wrong.
		return nil, errors.New("DATABASE_URL is not a valid PostgreSQL URL")
	}
	if _, set := cfg.ConnConfig.RuntimeParams["statement_timeout"]; !set {
		cfg.ConnConfig.RuntimeParams["statement_timeout"] = strconv.FormatInt(StatementTimeout.Milliseconds(), 10)
	}
	if cfg.ConnConfig.ConnectTimeout == 0 {
		cfg.ConnConfig.ConnectTimeout = ConnectTimeout
	}
	return pgxpool.NewWithConfig(ctx, cfg)
}
