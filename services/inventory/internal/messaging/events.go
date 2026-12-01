// Package messaging implements the event envelope, the transactional outbox,
// the outbox relay and an idempotent consumer on top of PostgreSQL and Kafka.
package messaging

import (
	"crypto/rand"
	"encoding/json"
	"fmt"
	"time"
)

// Topics. Schemas live in /contracts/events.
const (
	OrdersTopic    = "orders.events"
	InventoryTopic = "inventory.events"
	PaymentsTopic  = "payments.events"
)

// Envelope is the shared shape of every event.
type Envelope struct {
	EventID      string          `json:"event_id"`
	EventType    string          `json:"event_type"`
	EventVersion int             `json:"event_version"`
	OccurredAt   time.Time       `json:"occurred_at"`
	Producer     string          `json:"producer"`
	Data         json.RawMessage `json:"data"`
}

// NewEnvelope wraps data in a fresh envelope.
func NewEnvelope(eventType, producer string, data any) (Envelope, error) {
	raw, err := json.Marshal(data)
	if err != nil {
		return Envelope{}, err
	}
	return Envelope{
		EventID:      newUUID(),
		EventType:    eventType,
		EventVersion: 1,
		OccurredAt:   time.Now().UTC(),
		Producer:     producer,
		Data:         raw,
	}, nil
}

// newUUID returns a random (version 4) UUID.
func newUUID() string {
	var b [16]byte
	_, _ = rand.Read(b[:])
	b[6] = (b[6] & 0x0f) | 0x40
	b[8] = (b[8] & 0x3f) | 0x80
	return fmt.Sprintf("%x-%x-%x-%x-%x", b[0:4], b[4:6], b[6:8], b[8:10], b[10:16])
}

// headerCarrier adapts a map to OpenTelemetry's TextMapCarrier.
type headerCarrier map[string]string

func (c headerCarrier) Get(key string) string { return c[key] }
func (c headerCarrier) Set(key, value string) { c[key] = value }
func (c headerCarrier) Keys() []string {
	keys := make([]string, 0, len(c))
	for k := range c {
		keys = append(keys, k)
	}
	return keys
}
