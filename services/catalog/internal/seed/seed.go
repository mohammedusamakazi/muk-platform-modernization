// Package seed loads the catalog snapshot used to start fresh environments
// after the monolith is gone (phase 4). It is the data the backfill migrated,
// frozen as a fixture; it only runs against an empty catalog.
package seed

import (
	"context"
	_ "embed"
	"encoding/json"

	"github.com/mohammedusamakazi/northwind-platform-modernization/services/catalog/internal/store"
)

//go:embed products.json
var snapshot []byte

// Store is the part of the catalog store seeding needs.
type Store interface {
	List(ctx context.Context) ([]store.Product, error)
	Upsert(ctx context.Context, products []store.Product) error
}

// Products returns the embedded snapshot.
func Products() ([]store.Product, error) {
	var products []store.Product
	err := json.Unmarshal(snapshot, &products)
	return products, err
}

// Run seeds an empty catalog and returns how many products were written.
func Run(ctx context.Context, st Store) (int, error) {
	existing, err := st.List(ctx)
	if err != nil || len(existing) > 0 {
		return 0, err
	}
	products, err := Products()
	if err != nil {
		return 0, err
	}
	return len(products), st.Upsert(ctx, products)
}
