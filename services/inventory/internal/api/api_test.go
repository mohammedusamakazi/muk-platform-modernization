package api

import (
	"context"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/mohammedusamakazi/northwind-platform-modernization/services/inventory/internal/store"
)

type fakeStock map[string]int

func (f fakeStock) Level(_ context.Context, sku string) (store.Level, error) {
	n, ok := f[sku]
	if !ok {
		return store.Level{}, store.ErrNotFound
	}
	return store.Level{SKU: sku, Available: n}, nil
}

func TestStockLevelKeepsThePublicContract(t *testing.T) {
	mux := http.NewServeMux()
	Routes(mux, fakeStock{"NW-1001": 99})
	rec := httptest.NewRecorder()
	mux.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/api/stock/NW-1001", nil))
	if rec.Code != http.StatusOK || strings.TrimSpace(rec.Body.String()) != `{"sku":"NW-1001","available":99}` {
		t.Fatalf("got %d %s", rec.Code, rec.Body.String())
	}
}

func TestUnknownSKUIs404(t *testing.T) {
	mux := http.NewServeMux()
	Routes(mux, fakeStock{})
	rec := httptest.NewRecorder()
	mux.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/api/stock/NW-0000", nil))
	if rec.Code != http.StatusNotFound {
		t.Fatalf("status = %d", rec.Code)
	}
}
