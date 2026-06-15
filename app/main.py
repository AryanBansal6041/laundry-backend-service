import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import admin, auth, challans, dashboards, me, quality, reports, setup, tracking
from app.core.config import settings
from app.core.logging_config import setup_logging
from app.db.database import engine
from app.middleware import RequestIDMiddleware

setup_logging()
logger = logging.getLogger("laundrotrack")


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await engine.dispose()


app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)

app.add_middleware(RequestIDMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:8080",
        "http://127.0.0.1:8080",
        "http://[::1]:8080",
    ],
    # Cover localhost variants (different localhost hosts and any local port).
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["content-type", "authorization"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    request_id = getattr(request.state, "request_id", None)
    logger.error(
        "unhandled_exception",
        extra={"request_id": request_id, "error": str(exc)},
        exc_info=True,
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "status_code": 500},
        headers={"X-Request-ID": request_id} if request_id else {},
    )


api_prefix = "/api/v1"

app.include_router(auth.router, prefix=api_prefix)
app.include_router(me.router, prefix=api_prefix)
app.include_router(admin.router, prefix=api_prefix)
app.include_router(setup.router, prefix=api_prefix)
app.include_router(challans.router, prefix=api_prefix)
app.include_router(tracking.router, prefix=api_prefix)
app.include_router(dashboards.router, prefix=api_prefix)
app.include_router(quality.router, prefix=api_prefix)
app.include_router(reports.router, prefix=api_prefix)


@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "ok", "app": settings.APP_NAME}


@app.get("/_test/error", include_in_schema=False)
async def trigger_error():
    raise RuntimeError("Intentional test error")
