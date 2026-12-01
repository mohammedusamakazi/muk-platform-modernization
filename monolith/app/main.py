"""Northwind Goods: the legacy monolith (catalog, inventory, orders, payments in one process)."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

from . import catalog, config, db, inventory, orders, payments, seed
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
    yield
    engine.dispose()


app = FastAPI(title="Northwind Goods monolith", lifespan=lifespan)
instrument_app(app, config.SERVICE_NAME)
for module in (catalog, inventory, orders, payments):
    app.include_router(module.router)
