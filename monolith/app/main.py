"""Northwind Goods: the legacy monolith, on its way out.

Phase 4a: payments has moved to the payments service, which took over the
payment consumer groups. The monolith no longer consumes events; it only keeps
its outbox relay running so any already-committed payment events are drained,
and it remains the read-only source for the payments backfill. It is deleted
in the next commit.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

from . import catalog, catalog_acl, config, db, payments, seed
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

    relay = None
    if config.KAFKA_BOOTSTRAP_SERVERS:  # drain the outbox; consume nothing
        relay = OutboxRelay(config.KAFKA_BOOTSTRAP_SERVERS, config.SERVICE_NAME)
        relay.start()
    yield
    if relay is not None:
        relay.stop()
    engine.dispose()


app = FastAPI(title="Northwind Goods monolith", lifespan=lifespan)
instrument_app(app, config.SERVICE_NAME)
for module in (catalog, payments):
    app.include_router(module.router)


@app.exception_handler(catalog_acl.CatalogUnavailable)
def catalog_unavailable(_: Request, exc: catalog_acl.CatalogUnavailable) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": f"catalog unavailable: {exc}"})
