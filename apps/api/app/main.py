import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.bootstrap import ensure_admin, ensure_knowledge, get_odoo, sync_until_ready
from app.config import get_settings
from app.db import SessionLocal, init_db
from app.logging_setup import RequestLogMiddleware, configure_logging
from app.odoo_client import OdooError
from app.routers import platform, trade


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    if os.environ.get("GTO_SKIP_STARTUP") == "1":
        yield
        return
    settings.assert_production_secrets()
    init_db()
    with SessionLocal() as db:
        ensure_admin(db)
        ensure_knowledge(db)
    threading.Thread(target=sync_until_ready, name="odoo-company-sync", daemon=True).start()
    yield
    get_odoo().close()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="GulfTradeOS", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list(),
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "X-Company-Id", "X-N8N-Secret"],
    )
    app.add_middleware(RequestLogMiddleware)

    @app.exception_handler(OdooError)
    async def handle_odoo(_request, exc: OdooError):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    app.include_router(platform.router)
    app.include_router(trade.router)
    return app


app = create_app()
