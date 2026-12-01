package backfill

import "testing"

func TestDollarsToCents(t *testing.T) {
	cases := map[string]int64{"48.50": 4850, "48.5": 4850, "249": 24900, "0.07": 7, " 22.50 ": 2250}
	for in, want := range cases {
		got, err := DollarsToCents(in)
		if err != nil || got != want {
			t.Errorf("DollarsToCents(%q) = %d, %v; want %d", in, got, err, want)
		}
	}
}

func TestDollarsToCentsRejectsBadInput(t *testing.T) {
	for _, in := range []string{"1.234", "abc", "-1.00", ""} {
		if _, err := DollarsToCents(in); err == nil {
			t.Errorf("DollarsToCents(%q) should fail", in)
		}
	}
}
