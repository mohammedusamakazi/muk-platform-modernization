// Package saga is inventory's part of the checkout saga:
//
//	OrderPlaced    -> reserve every line, or none   -> StockReserved | StockRejected
//	OrderConfirmed -> reserved units become sold      (no event)
//	OrderCancelled -> release the reservation         (compensation, no event)
//
// Every handler runs inside the consumer's transaction, so stock changes, the
// reservation rows and the outgoing event commit together.
package saga

import (
	"context"
	"encoding/json"
	"errors"
	"sort"

	"github.com/jackc/pgx/v5"

	"github.com/mohammedusamakazi/northwind-platform-modernization/services/inventory/internal/messaging"
)

const producer = "inventory"

// OrderPlaced is the part of the OrderPlaced event inventory reads.
type OrderPlaced struct {
	OrderID string `json:"order_id"`
	Items   []struct {
		SKU      string `json:"sku"`
		Quantity int    `json:"quantity"`
	} `json:"items"`
}

// OrderRef is the payload of OrderConfirmed / OrderCancelled (only the id matters here).
type OrderRef struct {
	OrderID string `json:"order_id"`
}

// StockReserved is published when every line is reserved.
type StockReserved struct {
	OrderID string `json:"order_id"`
}

// StockRejected is published when any line cannot be reserved.
type StockRejected struct {
	OrderID string `json:"order_id"`
	Reason  string `json:"reason"`
	SKU     string `json:"sku"`
}

var errInsufficientStock = errors.New("insufficient stock")

// Handlers maps event types on orders.events to their handlers.
func Handlers() map[string]messaging.Handler {
	return map[string]messaging.Handler{
		"OrderPlaced":    onOrderPlaced,
		"OrderConfirmed": onOrderConfirmed,
		"OrderCancelled": onOrderCancelled,
	}
}

// line is one SKU and the total quantity requested for it.
type line struct {
	sku      string
	quantity int
}

// Lines merges duplicate SKUs and sorts them, so concurrent reservations always
// lock stock rows in the same order and cannot deadlock.
func Lines(order OrderPlaced) []line {
	totals := map[string]int{}
	for _, item := range order.Items {
		totals[item.SKU] += item.Quantity
	}
	out := make([]line, 0, len(totals))
	for sku, qty := range totals {
		out = append(out, line{sku: sku, quantity: qty})
	}
	sort.Slice(out, func(i, j int) bool { return out[i].sku < out[j].sku })
	return out
}

func onOrderPlaced(ctx context.Context, tx pgx.Tx, event messaging.Envelope) error {
	var order OrderPlaced
	if err := json.Unmarshal(event.Data, &order); err != nil {
		return err
	}

	// A savepoint lets us undo a partial reservation but still record the rejection.
	savepoint, err := tx.Begin(ctx)
	if err != nil {
		return err
	}
	shortSKU, err := reserve(ctx, savepoint, order)
	if errors.Is(err, errInsufficientStock) {
		if err := savepoint.Rollback(ctx); err != nil {
			return err
		}
		return publish(ctx, tx, order.OrderID, "StockRejected",
			StockRejected{OrderID: order.OrderID, Reason: "out_of_stock", SKU: shortSKU})
	}
	if err != nil {
		_ = savepoint.Rollback(ctx)
		return err
	}
	if err := savepoint.Commit(ctx); err != nil {
		return err
	}
	return publish(ctx, tx, order.OrderID, "StockReserved", StockReserved{OrderID: order.OrderID})
}

func reserve(ctx context.Context, tx pgx.Tx, order OrderPlaced) (string, error) {
	for _, l := range Lines(order) {
		tag, err := tx.Exec(ctx, `
			UPDATE stock SET available = available - $2, reserved = reserved + $2, updated_at = now()
			WHERE sku = $1 AND available >= $2`, l.sku, l.quantity)
		if err != nil {
			return "", err
		}
		if tag.RowsAffected() == 0 {
			return l.sku, errInsufficientStock // unknown SKU or not enough units
		}
		if _, err := tx.Exec(ctx, `
			INSERT INTO reservations (order_id, sku, quantity, status) VALUES ($1, $2, $3, 'RESERVED')`,
			order.OrderID, l.sku, l.quantity); err != nil {
			return "", err
		}
	}
	return "", nil
}

func onOrderConfirmed(ctx context.Context, tx pgx.Tx, event messaging.Envelope) error {
	var ref OrderRef
	if err := json.Unmarshal(event.Data, &ref); err != nil {
		return err
	}
	return settle(ctx, tx, ref.OrderID, "COMMITTED",
		`UPDATE stock s SET reserved = s.reserved - r.quantity, updated_at = now()
		 FROM reservations r
		 WHERE r.order_id = $1 AND r.status = 'RESERVED' AND s.sku = r.sku`)
}

func onOrderCancelled(ctx context.Context, tx pgx.Tx, event messaging.Envelope) error {
	var ref OrderRef
	if err := json.Unmarshal(event.Data, &ref); err != nil {
		return err
	}
	return settle(ctx, tx, ref.OrderID, "RELEASED",
		`UPDATE stock s SET available = s.available + r.quantity,
		                    reserved  = s.reserved  - r.quantity, updated_at = now()
		 FROM reservations r
		 WHERE r.order_id = $1 AND r.status = 'RESERVED' AND s.sku = r.sku`)
}

// settle applies stockUpdate to the order's open reservations and closes them.
// Orders with no open reservation (e.g. already rejected) are a no-op.
func settle(ctx context.Context, tx pgx.Tx, orderID, status, stockUpdate string) error {
	if _, err := tx.Exec(ctx, stockUpdate, orderID); err != nil {
		return err
	}
	_, err := tx.Exec(ctx, `
		UPDATE reservations SET status = $2, updated_at = now()
		WHERE order_id = $1 AND status = 'RESERVED'`, orderID, status)
	return err
}

// Event builds the envelope for an outgoing inventory event (exported for contract tests).
func Event(eventType string, data any) (messaging.Envelope, error) {
	return messaging.NewEnvelope(eventType, producer, data)
}

func publish(ctx context.Context, tx pgx.Tx, orderID, eventType string, data any) error {
	event, err := Event(eventType, data)
	if err != nil {
		return err
	}
	return messaging.Enqueue(ctx, tx, messaging.InventoryTopic, orderID, event)
}
