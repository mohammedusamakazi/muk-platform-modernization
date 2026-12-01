package api

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/mohammedusamakazi/northwind-platform-modernization/services/catalog/internal/store"
)

type fakeStore map[string]store.Product

func (f fakeStore) List(context.Context) ([]store.Product, error) {
	out := make([]store.Product, 0, len(f))
	for _, p := range f {
		out = append(out, p)
	}
	return out, nil
}

func (f fakeStore) Get(_ context.Context, sku string) (store.Product, error) {
	p, ok := f[sku]
	if !ok {
		return store.Product{}, store.ErrNotFound
	}
	return p, nil
}

func newServer() *http.ServeMux {
	mux := http.NewServeMux()
	Routes(mux, fakeStore{
		"NW-1002": {SKU: "NW-1002", Name: "Ceramic Pour-Over Set", PriceCents: 4850, Currency: "USD"},
	})
	return mux
}

// The public contract: these field names and types must match the monolith's response.
func TestProductDetailKeepsThePublicContract(t *testing.T) {
	rec := httptest.NewRecorder()
	newServer().ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/api/products/NW-1002", nil))

	if rec.Code != http.StatusOK {
		t.Fatalf("status = %d, want 200", rec.Code)
	}
	var body map[string]any
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil {
		t.Fatal(err)
	}
	for _, field := range []string{"sku", "name", "description", "price_cents", "currency"} {
		if _, ok := body[field]; !ok {
			t.Errorf("response is missing %q: %s", field, rec.Body.String())
		}
	}
	if body["price_cents"] != float64(4850) {
		t.Errorf("price_cents = %v, want 4850", body["price_cents"])
	}
}

func TestUnknownProductIs404(t *testing.T) {
	rec := httptest.NewRecorder()
	newServer().ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/api/products/NW-0000", nil))
	if rec.Code != http.StatusNotFound {
		t.Fatalf("status = %d, want 404", rec.Code)
	}
}

func TestListReturnsAnArray(t *testing.T) {
	rec := httptest.NewRecorder()
	newServer().ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/api/products", nil))
	var body []store.Product
	if err := json.Unmarshal(rec.Body.Bytes(), &body); err != nil || len(body) != 1 {
		t.Fatalf("body = %s, err = %v", rec.Body.String(), err)
	}
}
