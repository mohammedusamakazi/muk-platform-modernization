// Package backfill copies opening stock out of the monolith's legacy `stock`
// table into the inventory database: the one-time data migration of phase 2.
// Idempotent (upsert by SKU) and read-only against the monolith.
package backfill

import (
	"context"
	"fmt"
	"log/slog"
	"time"

	"github.com/jackc/pgx/v5"

	"github.com/mohammedusamakazi/northwind-platform-modernization/services/inventory/internal/store"
)

// Writer is the part of the inventory store the backfill needs.
type Writer interface {
	UpsertLevels(ctx context.Context, levels []store.Level) error
}

// Run copies every stock row from the monolith database at sourceURL.
func Run(ctx context.Context, sourceURL string, dst Writer) (int, error) {
	src, err := waitForSource(ctx, sourceURL)
	if err != nil {
		return 0, err
	}
	defer src.Close(ctx)

	rows, err := src.Query(ctx, `SELECT sku, quantity FROM stock ORDER BY sku`)
	if err != nil {
		return 0, err
	}
	levels, err := pgx.CollectRows(rows, pgx.RowToStructByPos[store.Level])
	if err != nil {
		return 0, err
	}
	return len(levels), dst.UpsertLevels(ctx, levels)
}

func waitForSource(ctx context.Context, url string) (*pgx.Conn, error) {
	deadline := time.Now().Add(5 * time.Minute)
	for {
		conn, err := pgx.Connect(ctx, url)
		if err == nil {
			var count int
			err = conn.QueryRow(ctx,
				`SELECT CASE WHEN to_regclass('public.stock') IS NULL THEN 0
				             ELSE (SELECT count(*) FROM stock) END`).Scan(&count)
			if err == nil && count > 0 {
				return conn, nil
			}
			if err == nil {
				err = fmt.Errorf("monolith stock table is empty")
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
