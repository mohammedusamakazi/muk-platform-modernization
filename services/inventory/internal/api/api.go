// Package api serves GET /api/stock/{sku} with the same JSON shape the monolith used.
package api

import (
	"context"
	"encoding/json"
	"errors"
	"log/slog"
	"net/http"

	"github.com/mohammedusamakazi/northwind-platform-modernization/services/inventory/internal/store"
)

// Reader is the read side of the store.
type Reader interface {
	Level(ctx context.Context, sku string) (store.Level, error)
}

// Routes registers the inventory endpoints on mux.
func Routes(mux *http.ServeMux, stock Reader) {
	mux.HandleFunc("GET /api/stock/{sku}", func(w http.ResponseWriter, r *http.Request) {
		sku := r.PathValue("sku")
		level, err := stock.Level(r.Context(), sku)
		switch {
		case errors.Is(err, store.ErrNotFound):
			writeJSON(w, http.StatusNotFound, map[string]string{"detail": "unknown sku " + sku})
		case err != nil:
			slog.Error("request failed", "err", err)
			writeJSON(w, http.StatusInternalServerError, map[string]string{"detail": "internal error"})
		default:
			writeJSON(w, http.StatusOK, level)
		}
	})
}

func writeJSON(w http.ResponseWriter, status int, body any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(body)
}
