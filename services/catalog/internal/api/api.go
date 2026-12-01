// Package api serves the public catalog endpoints. The JSON shape is exactly
// the one the monolith served, so the gateway can switch backends invisibly.
package api

import (
	"context"
	"encoding/json"
	"errors"
	"log/slog"
	"net/http"

	"github.com/mohammedusamakazi/northwind-platform-modernization/services/catalog/internal/store"
)

// Reader is the read side of the store, so handlers can be tested without a database.
type Reader interface {
	List(ctx context.Context) ([]store.Product, error)
	Get(ctx context.Context, sku string) (store.Product, error)
}

// Routes registers the catalog endpoints on mux.
func Routes(mux *http.ServeMux, products Reader) {
	mux.HandleFunc("GET /api/products", func(w http.ResponseWriter, r *http.Request) {
		list, err := products.List(r.Context())
		if err != nil {
			internalError(w, err)
			return
		}
		if list == nil {
			list = []store.Product{}
		}
		writeJSON(w, http.StatusOK, list)
	})

	mux.HandleFunc("GET /api/products/{sku}", func(w http.ResponseWriter, r *http.Request) {
		sku := r.PathValue("sku")
		p, err := products.Get(r.Context(), sku)
		if errors.Is(err, store.ErrNotFound) {
			writeJSON(w, http.StatusNotFound, map[string]string{"detail": "unknown sku " + sku})
			return
		}
		if err != nil {
			internalError(w, err)
			return
		}
		writeJSON(w, http.StatusOK, p)
	})
}

func writeJSON(w http.ResponseWriter, status int, body any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(body)
}

func internalError(w http.ResponseWriter, err error) {
	slog.Error("request failed", "err", err)
	writeJSON(w, http.StatusInternalServerError, map[string]string{"detail": "internal error"})
}
