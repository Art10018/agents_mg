from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.config import settings
from app.core.exceptions import FIPError, NotFoundError, UnauthorizedError
from app.core.logging import setup_logging
from app.db.session import async_session_factory, engine


async def seed_on_startup():
    from app.bootstrap import seed_default_assets

    async with async_session_factory() as session:
        await seed_default_assets(session)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    setup_logging()
    await seed_on_startup()
    yield
    await engine.dispose()


app = FastAPI(
    title="Financial Intelligence Platform",
    description=settings.disclaimer,
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(api_router, prefix="/api/v1")


@app.middleware("http")
async def add_disclaimer_header(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-FIP-Disclaimer"] = settings.disclaimer
    return response


@app.exception_handler(FIPError)
async def fip_error_handler(request: Request, exc: FIPError):
    status = 404 if isinstance(exc, NotFoundError) else 403 if isinstance(exc, UnauthorizedError) else 400
    return JSONResponse(
        status_code=status,
        content={"success": False, "error": {"message": str(exc)}},
    )


@app.get("/health")
async def health():
    return {
        "status": "healthy",
        "version": "0.1.0",
        "disclaimer": settings.disclaimer,
    }
