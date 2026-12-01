package seed

import "testing"

func TestSnapshotIsValid(t *testing.T) {
	products, err := Products()
	if err != nil {
		t.Fatal(err)
	}
	if len(products) != 12 {
		t.Fatalf("got %d products, want 12", len(products))
	}
	for _, p := range products {
		if p.SKU == "" || p.Name == "" || p.PriceCents <= 0 || p.Currency != "USD" {
			t.Errorf("bad product %+v", p)
		}
	}
}
