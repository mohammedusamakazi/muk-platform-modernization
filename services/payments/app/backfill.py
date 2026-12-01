"""Phase 4 data migration: copy payments out of the monolith.

Run as a Kubernetes Job (``python -m app.backfill``) after the monolith has
stopped consuming events. PENDING payments are copied too: their StockReserved
event will be handled here, because this service inherits the monolith's
consumer groups. Legacy result codes are translated by the ACL on the way in.
"""

import logging
import time

from sqlalchemy import create_engine, inspect, select, text

from . import config, db
from .acl import legacypay
from .models import Payment

log = logging.getLogger("backfill")


def to_cents(amount) -> int:
    return round(amount * 100)


def run() -> int:
    target = db.init_engine(config.database_url())
    db.wait_for_database(target)
    db.Base.metadata.create_all(target)

    source = create_engine(config.source_database_url())
    db.wait_for_database(source)
    deadline = time.monotonic() + 300
    while not inspect(source).has_table("payments"):
        if time.monotonic() > deadline:
            raise TimeoutError("monolith payments table never appeared")
        time.sleep(3)

    with source.connect() as src:
        rows = src.execute(
            text(
                "SELECT id, order_id, amount, status, legacy_result_code, legacy_txn_id,"
                " created_at FROM payments"
            )
        ).all()

    copied = 0
    with db.SessionLocal() as session:
        for row in rows:
            if session.scalar(select(Payment.id).where(Payment.order_id == row.order_id)):
                continue
            decline_reason = None
            if row.status == "DECLINED":
                outcome = legacypay.translate({"RESULT": row.legacy_result_code})
                decline_reason = outcome.decline_reason
            session.add(
                Payment(
                    id=row.id,
                    order_id=row.order_id,
                    amount_cents=to_cents(row.amount),
                    currency="USD",
                    status=row.status,
                    decline_reason=decline_reason,
                    provider_ref=row.legacy_txn_id,
                    created_at=row.created_at,
                )
            )
            copied += 1
        session.commit()
    return copied


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    log.info("backfill complete: %d payments copied", run())
