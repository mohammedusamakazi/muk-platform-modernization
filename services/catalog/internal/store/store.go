// Package store is the catalog's own PostgreSQL database (database per service).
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

// ErrNotFound is returned when a product does not exist.
var ErrNotFound = errors.New("not found")

// Product is the catalog's model. Prices are integer cents.
type Product struct {
	SKU         string `json:"sku"`
	Name        string `json:"name"`
	Description string `json:"description"`
	PriceCents  int64  `json:"price_cents"`
	Currency    string `json:"currency"`
}

// Store wraps a connection pool.
type Store struct {
	pool *pgxpool.Pool
}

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

// List returns every product ordered by SKU.
func (s *Store) List(ctx context.Context) ([]Product, error) {
	rows, err := s.pool.Query(ctx,
		`SELECT sku, name, description, price_cents, currency FROM products ORDER BY sku`)
	if err != nil {
		return nil, err
	}
	return pgx.CollectRows(rows, pgx.RowToStructByPos[Product])
}

// Get returns one product or ErrNotFound.
func (s *Store) Get(ctx context.Context, sku string) (Product, error) {
	rows, err := s.pool.Query(ctx,
		`SELECT sku, name, description, price_cents, currency FROM products WHERE sku = $1`, sku)
	if err != nil {
		return Product{}, err
	}
	p, err := pgx.CollectExactlyOneRow(rows, pgx.RowToStructByPos[Product])
	if errors.Is(err, pgx.ErrNoRows) {
		return Product{}, ErrNotFound
	}
	return p, err
}

// Upsert inserts or updates products in one transaction. It is idempotent,
// so the backfill job can be re-run safely.
func (s *Store) Upsert(ctx context.Context, products []Product) error {
	return pgx.BeginFunc(ctx, s.pool, func(tx pgx.Tx) error {
		batch := &pgx.Batch{}
		for _, p := range products {
			batch.Queue(`
				INSERT INTO products (sku, name, description, price_cents, currency, updated_at)
				VALUES ($1, $2, $3, $4, $5, now())
				ON CONFLICT (sku) DO UPDATE SET
					name = EXCLUDED.name,
					description = EXCLUDED.description,
					price_cents = EXCLUDED.price_cents,
					currency = EXCLUDED.currency,
					updated_at = now()`,
				p.SKU, p.Name, p.Description, p.PriceCents, p.Currency)
		}
		return tx.SendBatch(ctx, batch).Close()
	})
}
