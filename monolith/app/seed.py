"""Demo data: the store's catalog and opening stock levels.

Treated as "existing production data" that later phases migrate with backfill jobs.
"""

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Product, Stock

# sku, name, description, price (USD), opening stock
CATALOG: list[tuple[str, str, str, str, int]] = [
    ("NW-1001", "Walnut Desk Organizer", "Walnut tray with three compartments.", "34.00", 100),
    ("NW-1002", "Ceramic Pour-Over Set", "Dripper, carafe and two cups.", "48.50", 100),
    ("NW-1003", "Linen Throw Blanket", "Stonewashed linen, 130 x 170 cm.", "79.00", 100),
    ("NW-1004", "Cast Iron Skillet", "Pre-seasoned 10 inch skillet.", "42.00", 100),
    ("NW-1005", "Merino Wool Socks", "Three pairs, cushioned sole.", "27.00", 100),
    ("NW-1006", "Bamboo Cutting Board", "End-grain board with juice groove.", "22.50", 100),
    ("NW-1007", "Glass Storage Jars", "Set of four with bamboo lids.", "31.00", 100),
    ("NW-1008", "Canvas Weekender Bag", "Waxed canvas with leather handles.", "129.00", 100),
    ("NW-1009", "Brass Desk Lamp", "Adjustable arm, warm LED.", "89.00", 100),
    ("NW-1010", "Stoneware Dinner Plates", "Set of four, matte glaze.", "64.00", 100),
    ("NW-1011", "Espresso Grinder", "Conical burr, 40 grind settings.", "249.00", 25),
    ("NW-1012", "Archive Edition Lantern", "Discontinued. Kept for order history.", "55.00", 0),
]


def seed_if_empty(session: Session) -> None:
    if session.scalar(select(func.count()).select_from(Product)):
        return
    for sku, name, description, price, _quantity in CATALOG:
        session.add(Product(sku=sku, name=name, description=description, price=Decimal(price)))
    session.flush()
    for sku, *_rest, quantity in CATALOG:
        session.add(Stock(sku=sku, quantity=quantity))
    session.commit()
