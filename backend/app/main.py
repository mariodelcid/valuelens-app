"""ValueLens API."""

from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.auth import hash_password
from app.config import settings
from app.database import init_db, session_scope
from app.services.store import ensure_demo_user, ensure_universe

log = logging.getLogger("valuelens")


def _startup_refresh() -> None:
    from app.services.refresh import refresh_core, valuations_exist

    try:
        if valuations_exist():
            log.info("valuations already cached; skipping startup refresh")
            return
        log.info("no valuations yet; refreshing the core universe in the background")
        refresh_core(use_edgar=settings.use_edgar)
    except Exception:
        log.exception("startup refresh failed")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    init_db()
    with session_scope() as db:
        ensure_universe(db)
        ensure_demo_user(db, settings.demo_email, hash_password(settings.demo_password))
    if settings.refresh_on_startup:
        threading.Thread(target=_startup_refresh, name="valuelens-refresh", daemon=True).start()
    yield


app = FastAPI(title="ValueLens", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.frontend_origins) or ["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)
