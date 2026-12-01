package seed

import "testing"

func TestSnapshotIsValid(t *testing.T) {
	levels, err := Levels()
	if err != nil {
		t.Fatal(err)
	}
	if len(levels) != 12 {
		t.Fatalf("got %d SKUs, want 12", len(levels))
	}
	for _, l := range levels {
		if l.SKU == "" || l.Available < 0 {
			t.Errorf("bad level %+v", l)
		}
	}
}
