package platform

import (
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestFaultFromEnv(t *testing.T) {
	cases := []struct {
		raw     string
		rate    float64
		wantErr bool
	}{
		{"", 0, false},
		{"0", 0, false},
		{"0.3", 0.3, false},
		{"1", 1, false},
		{"1.5", 0, true},
		{"-0.1", 0, true},
		{"lots", 0, true},
	}
	for _, c := range cases {
		t.Setenv("FAULT_ERROR_RATE", c.raw)
		fault, err := FaultFromEnv()
		if (err != nil) != c.wantErr {
			t.Fatalf("%q: err = %v, wantErr %v", c.raw, err, c.wantErr)
		}
		if fault.Rate() != c.rate {
			t.Fatalf("%q: rate = %v, want %v", c.raw, fault.Rate(), c.rate)
		}
	}
}

func serve(t *testing.T, fault Fault, path string) int {
	t.Helper()
	mux := http.NewServeMux()
	RegisterOps(mux)
	mux.HandleFunc("GET /api/products", func(w http.ResponseWriter, _ *http.Request) {
		_, _ = w.Write([]byte(`[]`))
	})
	rec := httptest.NewRecorder()
	Wrap("catalog", mux, fault).ServeHTTP(rec, httptest.NewRequest(http.MethodGet, path, nil))
	return rec.Code
}

func TestWrapInjectsFaultsOnlyIntoTheAPI(t *testing.T) {
	always := Fault{rate: 1}
	if got := serve(t, always, "/api/products"); got != http.StatusInternalServerError {
		t.Fatalf("API with rate 1: status %d, want 500", got)
	}
	if got := serve(t, always, "/healthz"); got != http.StatusOK {
		t.Fatalf("healthz with rate 1: status %d, want 200 (probes must keep passing)", got)
	}
	if got := serve(t, Fault{}, "/api/products"); got != http.StatusOK {
		t.Fatalf("API with faults off: status %d, want 200", got)
	}
}
