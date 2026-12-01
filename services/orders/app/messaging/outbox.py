"""Transactional outbox.

``add_event`` writes the event into the ``outbox`` table in the *same* database
transaction as the business change, so a state change and its event are
committed together or not at all. ``OutboxRelay`` later publishes unpublished
rows to Kafka (at-least-once; consumers deduplicate by ``event_id``).
"""

import json
import logging
import threading
from datetime import UTC, datetime

from confluent_kafka import Producer
from opentelemetry import propagate, trace
from opentelemetry.trace import SpanKind
from sqlalchemy import BigInteger, DateTime, String, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..db import Base, SessionLocal
from ..observability import OUTBOX_PENDING
from .events import envelope

log = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


class OutboxMessage(Base):
    __tablename__ = "outbox"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(36), unique=True)
    topic: Mapped[str] = mapped_column(String(100))
    message_key: Mapped[str] = mapped_column(String(100))
    event_type: Mapped[str] = mapped_column(String(50))
    payload: Mapped[dict] = mapped_column(JSONB)
    trace_headers: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


def add_event(
    session: Session, topic: str, key: str, event_type: str, data: dict, producer: str
) -> dict:
    """Stage an event in the caller's transaction. Nothing is sent until commit + relay."""
    event = envelope(event_type, data, producer)
    carrier: dict[str, str] = {}
    propagate.inject(carrier)  # remember the trace this event belongs to
    session.add(
        OutboxMessage(
            event_id=event["event_id"],
            topic=topic,
            message_key=key,
            event_type=event_type,
            payload=event,
            trace_headers=carrier,
        )
    )
    return event


class OutboxRelay(threading.Thread):
    """Polls the outbox and publishes to Kafka. Safe to run in several replicas
    (rows are claimed with ``FOR UPDATE SKIP LOCKED``)."""

    def __init__(self, bootstrap_servers: str, service: str, batch_size: int = 100) -> None:
        super().__init__(name="outbox-relay", daemon=True)
        self._producer_config = {
            "bootstrap.servers": bootstrap_servers,
            "enable.idempotence": True,
            "acks": "all",
            "linger.ms": 5,
        }
        self._service = service
        self._batch_size = batch_size
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        producer = Producer(self._producer_config)
        while not self._stop.is_set():
            try:
                sent = self.publish_batch(producer)
                self._report_backlog()
            except Exception:  # noqa: BLE001 - keep relaying; the next pass retries
                log.exception("outbox relay pass failed")
                sent = 0
                self._stop.wait(2)
            if sent == 0:
                self._stop.wait(0.5)

    def publish_batch(self, producer: Producer) -> int:
        errors: list[str] = []

        def on_delivery(err, _msg):
            if err is not None:
                errors.append(str(err))

        with SessionLocal() as session, session.begin():
            rows = session.scalars(
                select(OutboxMessage)
                .where(OutboxMessage.published_at.is_(None))
                .order_by(OutboxMessage.id)
                .limit(self._batch_size)
                .with_for_update(skip_locked=True)
            ).all()
            for row in rows:
                parent = propagate.extract(row.trace_headers or {})
                with tracer.start_as_current_span(
                    f"publish {row.event_type}", context=parent, kind=SpanKind.PRODUCER
                ) as span:
                    span.set_attribute("messaging.destination.name", row.topic)
                    span.set_attribute("order.id", row.message_key)
                    headers: dict[str, str] = {}
                    propagate.inject(headers)
                    producer.produce(
                        row.topic,
                        key=row.message_key,
                        value=json.dumps(row.payload).encode(),
                        headers=list(headers.items()),
                        on_delivery=on_delivery,
                    )
            if rows:
                if producer.flush(10) > 0 or errors:
                    raise RuntimeError(f"kafka delivery failed: {errors or 'flush timeout'}")
                now = datetime.now(UTC)
                for row in rows:
                    row.published_at = now
        return len(rows)

    def _report_backlog(self) -> None:
        with SessionLocal() as session:
            pending = session.scalar(
                select(func.count())
                .select_from(OutboxMessage)
                .where(OutboxMessage.published_at.is_(None))
            )
        OUTBOX_PENDING.labels(self._service).set(pending or 0)
