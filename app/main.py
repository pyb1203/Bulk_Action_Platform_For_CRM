from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.router import api_router
from app.core.broker import broker
from app.core.config import settings
from app.core.database import close_db_connection, init_db_connection


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
    """Initialize and cleanly dispose DB pool and Taskiq broker resources."""
    try:
        await init_db_connection()

        if not broker.is_worker_process:
            await broker.startup()
        
        yield
    finally:
        try:
            if not broker.is_worker_process:
                await broker.shutdown()
        finally:
            await close_db_connection()


app = FastAPI(title=settings.APP_NAME, debug=settings.DEBUG, lifespan=lifespan)
app.include_router(api_router, prefix="/api/v1")


@app.get("/health", tags=["Health"])
async def health_check() -> dict[str, str]:
    return {"status": "ok"}
