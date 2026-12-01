-- Catalog owns product data from phase 1. Money is integer minor units (cents),
-- unlike the monolith's NUMERIC dollars; the backfill job converts.
CREATE TABLE IF NOT EXISTS products (
    sku         TEXT PRIMARY KEY,
    name        TEXT        NOT NULL,
    description TEXT        NOT NULL DEFAULT '',
    price_cents BIGINT      NOT NULL CHECK (price_cents >= 0),
    currency    CHAR(3)     NOT NULL DEFAULT 'USD',
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
