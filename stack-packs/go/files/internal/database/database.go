// Package database opens the connection pool to DATABASE_URL (PostgreSQL, through pgx).
//
// The pool connects on first use, so the app starts while the database is still coming up; /readyz says when it
// answers. Pass the pool to the code that needs it (sqlc, GORM's pgx driver or plain pgx).
package database

import (
	"context"
	"errors"
	"net/url"

	"github.com/jackc/pgx/v5/pgxpool"
)

// Supported reports whether this starter has a driver for the URL's scheme: postgres:// or postgresql://.
// Another database (D3) needs its own driver here.
func Supported(databaseURL string) bool {
	u, err := url.Parse(databaseURL)
	return err == nil && (u.Scheme == "postgres" || u.Scheme == "postgresql")
}

// Open returns a pool for databaseURL without connecting.
func Open(ctx context.Context, databaseURL string) (*pgxpool.Pool, error) {
	cfg, err := pgxpool.ParseConfig(databaseURL)
	if err != nil {
		// The error text can hold the password: keep only that the URL is wrong.
		return nil, errors.New("DATABASE_URL is not a valid PostgreSQL URL")
	}
	return pgxpool.NewWithConfig(ctx, cfg)
}
