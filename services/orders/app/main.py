"""Northwind orders service (extracted from the monolith in phase 3)."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

from . import api, catalog_client, config, db, saga
from .messaging.consumer import EventConsumer
from .messaging.events import INVENTORY_TOPIC, PAYMENTS_TOPIC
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

    workers = []
    if config.KAFKA_BOOTSTRAP_SERVERS:  # unset in unit tests
        brokers = config.KAFKA_BOOTSTRAP_SERVERS
        workers = [
            OutboxRelay(brokers, config.SERVICE_NAME),
            EventConsumer(brokers, "orders.inventory-events", INVENTORY_TOPIC,
                          saga.INVENTORY_HANDLERS, config.SERVICE_NAME),
            EventConsumer(brokers, "orders.payments-events", PAYMENTS_TOPIC,
                          saga.PAYMENTS_HANDLERS, config.SERVICE_NAME),
        ]
        for worker in workers:
            worker.start()
    yield
    for worker in workers:
        worker.stop()
    engine.dispose()


app = FastAPI(title="Northwind orders", lifespan=lifespan)
instrument_app(app, config.SERVICE_NAME)
app.include_router(api.router)


@app.exception_handler(catalog_client.CatalogUnavailable)
def catalog_unavailable(_: Request, exc: catalog_client.CatalogUnavailable) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": f"catalog unavailable: {exc}"})
