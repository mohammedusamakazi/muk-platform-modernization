package platform

import (
	"fmt"
	"math/rand/v2"
	"os"
	"strconv"
	"strings"
)

// Fault injects deliberate failures for release-safety drills. It is off unless
// FAULT_ERROR_RATE is set, and it only touches /api/ paths, so health checks and
// metrics keep working while the API misbehaves. The follow-up project
// (muk-delivery-platform) sets it on a canary to prove automatic rollback.
type Fault struct {
	rate float64
}

// FaultFromEnv reads FAULT_ERROR_RATE: a share of API requests, between 0 and 1,
// that fail with HTTP 500. Empty or unset means 0 (no faults).
func FaultFromEnv() (Fault, error) {
	raw := strings.TrimSpace(os.Getenv("FAULT_ERROR_RATE"))
	if raw == "" {
		return Fault{}, nil
	}
	rate, err := strconv.ParseFloat(raw, 64)
	if err != nil || rate < 0 || rate > 1 {
		return Fault{}, fmt.Errorf("FAULT_ERROR_RATE must be a number between 0 and 1, got %q", raw)
	}
	return Fault{rate: rate}, nil
}

// Rate is the configured failure share (0 when disabled).
func (f Fault) Rate() float64 { return f.rate }

// hit decides whether this request should fail.
func (f Fault) hit(path string) bool {
	return f.rate > 0 && strings.HasPrefix(path, "/api/") && rand.Float64() < f.rate
}
