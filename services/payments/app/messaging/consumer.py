"""Idempotent Kafka consumer.

Each message is handled in one database transaction that also records its
``event_id`` in ``processed_events``; a redelivered event is skipped. The
offset is committed only after that transaction commits (at-least-once
delivery + idempotent handling = effectively-once processing).

A failing message is retried in place with backoff, which preserves per-order
ordering. One consumer thread per topic keeps one slow topic from blocking another.
"""

import json
import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime

from confluent_kafka import Consumer, Message
from opentelemetry import propagate, trace
from opentelemetry.trace import SpanKind
from sqlalchemy import DateTime, String
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Mapped, Session, mapped_column

from ..db import Base, SessionLocal
from ..observability import EVENTS_CONSUMED

log = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)

Handler = Callable[[Session, dict], None]


class RetryLater(Exception):
    """Raised by a handler that cannot process an event yet (e.g. a related event
    from another topic has not arrived). The message is retried after a pause."""


class ProcessedEvent(Base):
    __tablename__ = "processed_events"

    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


def handle_event(event: dict, handlers: dict[str, Handler], service: str) -> bool:
    """Run the handler for ``event`` exactly once. Returns False for duplicates/ignored."""
    handler = handlers.get(event["event_type"])
    if handler is None:
        return False
    with SessionLocal() as session, session.begin():
        first_time = session.execute(
            insert(ProcessedEvent)
            .values(event_id=event["event_id"])
            .on_conflict_do_nothing()
            .returning(ProcessedEvent.event_id)
        ).first()
        if first_time is None:
            return False
        handler(session, event)
    EVENTS_CONSUMED.labels(service, event["event_type"]).inc()
    return True


class EventConsumer(threading.Thread):
    def __init__(
        self,
        bootstrap_servers: str,
        group_id: str,
        topic: str,
        handlers: dict[str, Handler],
        service: str,
    ) -> None:
        super().__init__(name=f"consumer-{topic}", daemon=True)
        self._config = {
            "bootstrap.servers": bootstrap_servers,
            "group.id": group_id,
            "enable.auto.commit": False,
            "auto.offset.reset": "earliest",
            "topic.metadata.refresh.interval.ms": 10000,
        }
        self._topic = topic
        self._handlers = handlers
        self._service = service
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        consumer = Consumer(self._config)
        consumer.subscribe([self._topic])
        try:
            while not self._stop.is_set():
                message = consumer.poll(1.0)
                if message is None:
                    continue
                if message.error():
                    log.warning("consumer error on %s: %s", self._topic, message.error())
                    continue
                if self._process_with_retry(message):
                    consumer.commit(message=message, asynchronous=False)
        finally:
            consumer.close()

    def _process_with_retry(self, message: Message) -> bool:
        delay = 0.5
        while not self._stop.is_set():
            try:
                self._process(message)
                return True
            except RetryLater as exc:
                log.info("retrying %s later: %s", self._topic, exc)
            except Exception:  # noqa: BLE001 - poison messages are retried, never dropped
                log.exception("failed to handle message from %s", self._topic)
            self._stop.wait(delay)
            delay = min(delay * 2, 10)
        return False  # shutting down: leave the offset uncommitted

    def _process(self, message: Message) -> None:
        event = json.loads(message.value())
        headers = {k: v.decode() for k, v in (message.headers() or []) if v is not None}
        with tracer.start_as_current_span(
            f"consume {event['event_type']}",
            context=propagate.extract(headers),
            kind=SpanKind.CONSUMER,
        ) as span:
            span.set_attribute("messaging.destination.name", self._topic)
            span.set_attribute("order.id", event.get("data", {}).get("order_id", ""))
            handle_event(event, self._handlers, self._service)
