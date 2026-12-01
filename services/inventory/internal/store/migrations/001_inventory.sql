-- Inventory owns stock from phase 2.
CREATE TABLE IF NOT EXISTS stock (
    sku        TEXT PRIMARY KEY,
    available  INTEGER     NOT NULL CHECK (available >= 0),
    reserved   INTEGER     NOT NULL DEFAULT 0 CHECK (reserved >= 0),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row per order line held for an order. RESERVED -> COMMITTED | RELEASED.
CREATE TABLE IF NOT EXISTS reservations (
    order_id   TEXT        NOT NULL,
    sku        TEXT        NOT NULL REFERENCES stock (sku),
    quantity   INTEGER     NOT NULL CHECK (quantity > 0),
    status     TEXT        NOT NULL CHECK (status IN ('RESERVED', 'COMMITTED', 'RELEASED')),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (order_id, sku)
);

-- Transactional outbox: events are written here in the same transaction as the
-- stock change, then published to Kafka by the relay.
CREATE TABLE IF NOT EXISTS outbox (
    id            BIGSERIAL PRIMARY KEY,
    event_id      TEXT        NOT NULL UNIQUE,
    topic         TEXT        NOT NULL,
    message_key   TEXT        NOT NULL,
    event_type    TEXT        NOT NULL,
    payload       JSONB       NOT NULL,
    trace_headers JSONB       NOT NULL DEFAULT '{}',
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    published_at  TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS outbox_unpublished ON outbox (id) WHERE published_at IS NULL;

-- Consumer-side deduplication (Kafka delivers at least once).
CREATE TABLE IF NOT EXISTS processed_events (
    event_id     TEXT PRIMARY KEY,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
