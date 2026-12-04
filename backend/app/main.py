import logging
import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path

import structlog
from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.errors import install_error_handlers
from app.routers import account, auth, bookings, featured, hosts, listings, meta, uploads


def configure_logging() -> None:
    s = get_settings()
    logging.basicConfig(level=s.log_level, format="%(message)s")
    structlog.configure(
        processors=[
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer() if s.environment == "production" else structlog.dev.ConsoleRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(s.log_level)),
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    s.validate_production()
    configure_logging()
    if s.dev_otp:
        structlog.get_logger().warning(
            "dev_otp_code_enabled", detail="any phone or email can sign in with the DEV_OTP_CODE. Never expose this server."
        )
    yield


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(
        title="ZOURE API",
        version="1.0.0",
        description="Events, activities, fitness, shows and restaurants: discovery, hosting, booking and check-in for Nepal.",
        lifespan=lifespan,
        docs_url="/docs",
        openapi_url="/openapi.json",
    )
    # CORS is locked to the frontend origins (FRONTEND_URL, comma separated).
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.frontend_origins,
        allow_credentials=False,  # tokens travel in the Authorization header
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
        expose_headers=["Retry-After"],
        max_age=600,
    )
    install_error_handlers(app)

    api = APIRouter(prefix="/api/v1")
    # One line per router. Add yours here; where paths overlap, list static paths before /{slug} ones.
    api.include_router(auth.router)
    api.include_router(account.router)
    api.include_router(uploads.router)
    # Register public routes before parameterized private host routes.
    api.include_router(listings.router)
    api.include_router(meta.router)
    api.include_router(bookings.router)
    api.include_router(featured.router)
    api.include_router(hosts.hosts_router)
    api.include_router(hosts.host_listing_router)
    app.include_router(api)

    if s.storage_backend == "local":
        mimetypes.add_type("image/webp", ".webp")  # Windows may not know it; uploads are always WebP
        public_dir = Path(s.local_upload_dir) / "public"
        public_dir.mkdir(parents=True, exist_ok=True)
        app.mount("/uploads/public", StaticFiles(directory=public_dir), name="uploads")  # private/ is never mounted

    @app.get("/healthz", include_in_schema=False)
    async def healthz():
        return {"status": "ok"}

    return app


app = create_app()
