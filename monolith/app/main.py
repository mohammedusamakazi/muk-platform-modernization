"""Northwind Goods: the legacy monolith (catalog, inventory, orders, payments in one process)."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

from . import catalog, catalog_acl, config, db, inventory, orders, payments, seed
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


@app.exception_handler(catalog_acl.CatalogUnavailable)
def catalog_unavailable(_: Request, exc: catalog_acl.CatalogUnavailable) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": f"catalog unavailable: {exc}"})
