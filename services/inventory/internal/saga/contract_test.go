package saga

// Contract tests against /contracts/events. Producer side: the events inventory
// builds must validate against their schema. Consumer side: inventory must be
// able to read the canonical examples of the events it consumes.

import (
	"bytes"
	"encoding/json"
	"os"
	"path/filepath"
	"testing"

	"github.com/santhosh-tekuri/jsonschema/v6"
)

const contracts = "../../../../contracts/events"

func validate(t *testing.T, schemaName string, event any) {
	t.Helper()
	path, err := filepath.Abs(filepath.Join(contracts, schemaName+".schema.json"))
	if err != nil {
		t.Fatal(err)
	}
	schema, err := jsonschema.NewCompiler().Compile(path)
	if err != nil {
		t.Fatalf("compile %s: %v", schemaName, err)
	}
	raw, err := json.Marshal(event)
	if err != nil {
		t.Fatal(err)
	}
	instance, err := jsonschema.UnmarshalJSON(bytes.NewReader(raw))
	if err != nil {
		t.Fatal(err)
	}
	if err := schema.Validate(instance); err != nil {
		t.Errorf("%s does not match its contract: %v\n%s", schemaName, err, raw)
	}
}

const orderID = "3f2c8a4e-9b1d-4c7e-a5f0-1d2e3f4a5b6c"

func TestStockReservedMatchesContract(t *testing.T) {
	event, err := Event("StockReserved", StockReserved{OrderID: orderID})
	if err != nil {
		t.Fatal(err)
	}
	validate(t, "stock-reserved", event)
}

func TestStockRejectedMatchesContract(t *testing.T) {
	event, err := Event("StockRejected", StockRejected{OrderID: orderID, Reason: "out_of_stock", SKU: "NW-1012"})
	if err != nil {
		t.Fatal(err)
	}
	validate(t, "stock-rejected", event)
}

func readExample(t *testing.T, name string, into any) {
	t.Helper()
	raw, err := os.ReadFile(filepath.Join(contracts, "examples", name+".json"))
	if err != nil {
		t.Fatal(err)
	}
	var envelope struct {
		Data json.RawMessage `json:"data"`
	}
	if err := json.Unmarshal(raw, &envelope); err != nil {
		t.Fatal(err)
	}
	if err := json.Unmarshal(envelope.Data, into); err != nil {
		t.Fatal(err)
	}
}

func TestReadsTheOrderPlacedExample(t *testing.T) {
	var order OrderPlaced
	readExample(t, "order-placed", &order)
	if order.OrderID == "" || len(order.Items) == 0 || order.Items[0].Quantity == 0 {
		t.Fatalf("could not read the fields inventory needs: %+v", order)
	}
}

func TestReadsTheOrderCancelledExample(t *testing.T) {
	var ref OrderRef
	readExample(t, "order-cancelled", &ref)
	if ref.OrderID == "" {
		t.Fatal("order_id missing")
	}
}

func TestLinesMergesAndSortsSKUs(t *testing.T) {
	var order OrderPlaced
	if err := json.Unmarshal([]byte(`{"order_id":"x","items":[
		{"sku":"NW-1006","quantity":2},{"sku":"NW-1001","quantity":1},{"sku":"NW-1006","quantity":1}]}`), &order); err != nil {
		t.Fatal(err)
	}
	got := Lines(order)
	if len(got) != 2 || got[0].sku != "NW-1001" || got[1].sku != "NW-1006" || got[1].quantity != 3 {
		t.Fatalf("Lines = %+v", got)
	}
}
