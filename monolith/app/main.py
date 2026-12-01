"""Northwind Goods: the legacy monolith.

Phase 2: catalog and inventory have moved out. The monolith still owns orders
and payments, and now talks to inventory through Redpanda events.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

from . import catalog, catalog_acl, config, db, order_saga, orders, payments, seed
from .messaging.consumer import EventConsumer
from .messaging.events import INVENTORY_TOPIC
from .messaging.outbox import OutboxRelay
from .observability import instrument_app, setup_tracing

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
setup_tracing(config.SERVICE_NAME)


@asynccontextmanager
async def lifespan(_: FastAPI):
    engine = db.init_engine(config.database_url())
    SQLAlchemyInstrumentor().instrument(engine=engine)
    db.wait_for_database(engine)
    db.Base.metadata.create_all(engine)
    with db.SessionLocal() as session:
        seed.seed_if_empty(session)

    workers = []
    if config.KAFKA_BOOTSTRAP_SERVERS:  # unset in unit tests
        workers = [
            OutboxRelay(config.KAFKA_BOOTSTRAP_SERVERS, config.SERVICE_NAME),
            EventConsumer(
                config.KAFKA_BOOTSTRAP_SERVERS,
                group_id="monolith-orders",
                topic=INVENTORY_TOPIC,
                handlers=order_saga.HANDLERS,
                service=config.SERVICE_NAME,
            ),
        ]
        for worker in workers:
            worker.start()
    yield
    for worker in workers:
        worker.stop()
    engine.dispose()


app = FastAPI(title="Northwind Goods monolith", lifespan=lifespan)
instrument_app(app, config.SERVICE_NAME)
for module in (catalog, orders, payments):
    app.include_router(module.router)


@app.exception_handler(catalog_acl.CatalogUnavailable)
def catalog_unavailable(_: Request, exc: catalog_acl.CatalogUnavailable) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": f"catalog unavailable: {exc}"})
