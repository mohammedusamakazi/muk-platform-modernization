"""Phase 3 data migration: copy order history out of the monolith.

Run as a Kubernetes Job (``python -m app.backfill``). It reads the monolith's
frozen ``orders`` / ``order_lines`` tables, converts NUMERIC dollars to cents
and inserts any order the orders service does not have yet. Idempotent and
read-only against the monolith.
"""

import logging
import time
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import create_engine, inspect, text

from . import config, db
from .models import Order, OrderLine

log = logging.getLogger("backfill")


def to_cents(amount: Decimal) -> int:
    return int((Decimal(amount) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _wait_for_table(engine, table: str, timeout_s: float = 300) -> None:
    deadline = time.monotonic() + timeout_s
    while not inspect(engine).has_table(table):
        if time.monotonic() > deadline:
            raise TimeoutError(f"monolith table {table} never appeared")
        log.info("waiting for monolith table %s", table)
        time.sleep(3)


def run() -> int:
    target = db.init_engine(config.database_url())
    db.wait_for_database(target)
    db.Base.metadata.create_all(target)

    source = create_engine(config.source_database_url())
    db.wait_for_database(source)
    _wait_for_table(source, "order_lines")

    with source.connect() as src:
        orders = src.execute(
            text("SELECT id, customer_id, status, cancel_reason, total, created_at FROM orders")
        ).all()
        lines = defaultdict(list)
        for row in src.execute(text("SELECT order_id, sku, quantity, unit_price FROM order_lines")):
            lines[row.order_id].append(row)

    copied = 0
    with db.SessionLocal() as session:
        for row in orders:
            if session.get(Order, row.id) is not None:
                continue
            session.add(
                Order(
                    id=row.id,
                    customer_id=row.customer_id,
                    status=row.status,
                    cancel_reason=row.cancel_reason,
                    total_cents=to_cents(row.total),
                    currency="USD",
                    created_at=row.created_at,
                    lines=[
                        OrderLine(sku=line.sku, quantity=line.quantity,
                                  unit_price_cents=to_cents(line.unit_price))
                        for line in lines[row.id]
                    ],
                )
            )
            copied += 1
        session.commit()
    return copied


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    log.info("backfill complete: %d orders copied", run())
