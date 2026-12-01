"""The monolith's single shared schema.

Every module reads and writes every table. That coupling is the reason the
migration exists.

Phase 1: the catalog service owns product data. The ``products`` table below is
frozen: the monolith no longer reads it (it calls the catalog through
``catalog_acl``), and the foreign keys into it are gone. It stays only as the
backfill source and as a rollback path, and is dropped with the monolith in phase 4.

Phase 2: the same happens to ``stock``, now owned by the inventory service.

Phase 3: and to ``orders`` / ``order_lines``, now owned by the orders service.
What is left alive is ``payments``.
"""

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _now() -> datetime:
    return datetime.now(UTC)


class Product(Base):
    """FROZEN since phase 1: backfill source only. Owned by the catalog service."""

    __tablename__ = "products"

    sku: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))  # legacy: dollars, not cents


class Stock(Base):
    """FROZEN since phase 2: backfill source only. Owned by the inventory service."""

    __tablename__ = "stock"

    sku: Mapped[str] = mapped_column(String(32), primary_key=True)
    quantity: Mapped[int] = mapped_column(Integer)  # units available to sell


class Order(Base):
    """FROZEN since phase 3: backfill source only. Owned by the orders service."""

    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20))
    cancel_reason: Mapped[str | None] = mapped_column(String(40), nullable=True)
    total: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    lines: Mapped[list["OrderLine"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", lazy="selectin"
    )


class OrderLine(Base):
    __tablename__ = "order_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"))
    sku: Mapped[str] = mapped_column(String(32))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))

    order: Mapped[Order] = relationship(back_populates="lines")


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    order_id: Mapped[str] = mapped_column(String(36), unique=True)  # orders live elsewhere now
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    status: Mapped[str] = mapped_column(String(20))  # PENDING | CAPTURED | DECLINED | VOIDED
    # LegacyPay's raw codes are still stored here, but never leave the monolith:
    # payment_events (the ACL) translates them before anything is published.
    legacy_result_code: Mapped[str | None] = mapped_column(String(4), nullable=True)
    legacy_txn_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
