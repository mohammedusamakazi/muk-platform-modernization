// Package store is the inventory's own PostgreSQL database (database per service).
package store

import (
	"context"
	"embed"
	"errors"
	"fmt"
	"io/fs"
	"log/slog"
	"sort"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
)

//go:embed migrations/*.sql
var migrations embed.FS

// ErrNotFound is returned when a SKU is not stocked.
var ErrNotFound = errors.New("not found")

// Level is the public view of one SKU's stock.
type Level struct {
	SKU       string `json:"sku"`
	Available int    `json:"available"`
}

// Store wraps a connection pool.
type Store struct {
	pool *pgxpool.Pool
}

// Pool exposes the pool to the saga, outbox and consumer, which manage their own transactions.
func (s *Store) Pool() *pgxpool.Pool { return s.pool }

// Open connects and waits (up to three minutes) for the database to accept connections.
func Open(ctx context.Context, url string) (*Store, error) {
	pool, err := pgxpool.New(ctx, url)
	if err != nil {
		return nil, fmt.Errorf("parse database url: %w", err)
	}
	deadline := time.Now().Add(3 * time.Minute)
	for {
		err = pool.Ping(ctx)
		if err == nil {
			return &Store{pool: pool}, nil
		}
		if time.Now().After(deadline) {
			pool.Close()
			return nil, fmt.Errorf("database not reachable: %w", err)
		}
		slog.Info("waiting for database", "err", err)
		select {
		case <-ctx.Done():
			pool.Close()
			return nil, ctx.Err()
		case <-time.After(2 * time.Second):
		}
	}
}

// Close releases the pool.
func (s *Store) Close() { s.pool.Close() }

// Migrate applies embedded SQL migrations in file-name order, once each.
func (s *Store) Migrate(ctx context.Context) error {
	if _, err := s.pool.Exec(ctx,
		`CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())`,
	); err != nil {
		return err
	}
	names, err := fs.Glob(migrations, "migrations/*.sql")
	if err != nil {
		return err
	}
	sort.Strings(names)
	for _, name := range names {
		body, err := migrations.ReadFile(name)
		if err != nil {
			return err
		}
		err = pgx.BeginFunc(ctx, s.pool, func(tx pgx.Tx) error {
			tag, err := tx.Exec(ctx,
				`INSERT INTO schema_migrations (version) VALUES ($1) ON CONFLICT DO NOTHING`, name)
			if err != nil || tag.RowsAffected() == 0 {
				return err // already applied, or failed
			}
			_, err = tx.Exec(ctx, string(body))
			return err
		})
		if err != nil {
			return fmt.Errorf("migration %s: %w", name, err)
		}
	}
	return nil
}

// Level returns the available quantity for one SKU.
func (s *Store) Level(ctx context.Context, sku string) (Level, error) {
	var l Level
	err := s.pool.QueryRow(ctx, `SELECT sku, available FROM stock WHERE sku = $1`, sku).
		Scan(&l.SKU, &l.Available)
	if errors.Is(err, pgx.ErrNoRows) {
		return Level{}, ErrNotFound
	}
	return l, err
}

// UpsertLevels sets opening stock (used by the backfill). Existing reservations are kept.
func (s *Store) UpsertLevels(ctx context.Context, levels []Level) error {
	return pgx.BeginFunc(ctx, s.pool, func(tx pgx.Tx) error {
		batch := &pgx.Batch{}
		for _, l := range levels {
			batch.Queue(`
				INSERT INTO stock (sku, available, reserved, updated_at) VALUES ($1, $2, 0, now())
				ON CONFLICT (sku) DO UPDATE SET available = EXCLUDED.available, updated_at = now()`,
				l.SKU, l.Available)
		}
		return tx.SendBatch(ctx, batch).Close()
	})
}
