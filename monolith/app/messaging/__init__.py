"""Transactional outbox, outbox relay and idempotent event consumer.

The same small package is copied into every Python service (ADR 0012): it only
depends on the service's ``app.db`` (``Base`` and ``SessionLocal``).
"""
