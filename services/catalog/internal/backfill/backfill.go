// Package backfill copies product data out of the monolith's legacy schema
// into the catalog database. It is the one-time data migration of phase 1.
//
// It is idempotent (upsert by SKU) and read-only against the monolith, so it
// can be re-run at any time, e.g. right before the final traffic cut-over.
package backfill

import (
	"context"
	"fmt"
	"log/slog"
	"strconv"
	"strings"
	"time"

	"github.com/jackc/pgx/v5"

	"github.com/mohammedusamakazi/northwind-platform-modernization/services/catalog/internal/store"
)

// Writer is the part of the catalog store the backfill needs.
type Writer interface {
	Upsert(ctx context.Context, products []store.Product) error
}

// Run copies every product from the monolith database at sourceURL.
func Run(ctx context.Context, sourceURL string, dst Writer) (int, error) {
	src, err := waitForSource(ctx, sourceURL)
	if err != nil {
		return 0, err
	}
	defer src.Close(ctx)

	rows, err := src.Query(ctx,
		`SELECT sku, name, coalesce(description, ''), price::text FROM products ORDER BY sku`)
	if err != nil {
		return 0, err
	}
	var products []store.Product
	for rows.Next() {
		var p store.Product
		var price string
		if err := rows.Scan(&p.SKU, &p.Name, &p.Description, &price); err != nil {
			return 0, err
		}
		if p.PriceCents, err = DollarsToCents(price); err != nil {
			return 0, fmt.Errorf("product %s: %w", p.SKU, err)
		}
		p.Currency = "USD"
		products = append(products, p)
	}
	if err := rows.Err(); err != nil {
		return 0, err
	}
	return len(products), dst.Upsert(ctx, products)
}

// waitForSource connects to the monolith and waits until its products table
// exists and has been seeded (on a fresh cluster the monolith may still be starting).
func waitForSource(ctx context.Context, url string) (*pgx.Conn, error) {
	deadline := time.Now().Add(5 * time.Minute)
	for {
		conn, err := pgx.Connect(ctx, url)
		if err == nil {
			var count int
			err = conn.QueryRow(ctx,
				`SELECT CASE WHEN to_regclass('public.products') IS NULL THEN 0
				             ELSE (SELECT count(*) FROM products) END`).Scan(&count)
			if err == nil && count > 0 {
				return conn, nil
			}
			if err == nil {
				err = fmt.Errorf("monolith products table is empty")
			}
			conn.Close(ctx)
		}
		if time.Now().After(deadline) {
			return nil, fmt.Errorf("monolith database not ready: %w", err)
		}
		slog.Info("waiting for monolith data", "err", err)
		select {
		case <-ctx.Done():
			return nil, ctx.Err()
		case <-time.After(3 * time.Second):
		}
	}
}

// DollarsToCents converts the monolith's NUMERIC(10,2) text ("48.50") to cents (4850)
// without going through floating point.
func DollarsToCents(s string) (int64, error) {
	whole, frac, _ := strings.Cut(strings.TrimSpace(s), ".")
	if len(frac) > 2 {
		return 0, fmt.Errorf("price %q has more than two decimals", s)
	}
	frac += strings.Repeat("0", 2-len(frac))
	dollars, err := strconv.ParseInt(whole, 10, 64)
	if err != nil {
		return 0, fmt.Errorf("price %q: %w", s, err)
	}
	cents, err := strconv.ParseInt(frac, 10, 64)
	if err != nil || dollars < 0 {
		return 0, fmt.Errorf("price %q is not a positive amount", s)
	}
	return dollars*100 + cents, nil
}
