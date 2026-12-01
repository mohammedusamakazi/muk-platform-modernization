// Package seed loads the opening stock snapshot used to start fresh
// environments after the monolith is gone (phase 4). It only runs against an
// empty stock table.
package seed

import (
	"context"
	_ "embed"
	"encoding/json"

	"github.com/jackc/pgx/v5/pgxpool"

	"github.com/mohammedusamakazi/northwind-platform-modernization/services/inventory/internal/store"
)

//go:embed stock.json
var snapshot []byte

// Levels returns the embedded snapshot.
func Levels() ([]store.Level, error) {
	var levels []store.Level
	err := json.Unmarshal(snapshot, &levels)
	return levels, err
}

// Writer is the part of the inventory store seeding needs.
type Writer interface {
	Pool() *pgxpool.Pool
	UpsertLevels(ctx context.Context, levels []store.Level) error
}

// Run seeds an empty stock table and returns how many SKUs were written.
func Run(ctx context.Context, st Writer) (int, error) {
	var count int
	if err := st.Pool().QueryRow(ctx, `SELECT count(*) FROM stock`).Scan(&count); err != nil || count > 0 {
		return 0, err
	}
	levels, err := Levels()
	if err != nil {
		return 0, err
	}
	return len(levels), st.UpsertLevels(ctx, levels)
}
