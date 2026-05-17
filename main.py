"""
FastAPI application factory.
"""
import re

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.logging import setup_logging
from app.api.routes import health, extract as extract_router


def _make_unique_id(route) -> str:
    """
    Stable, collision-free operationId for every route.
    FastAPI's default uses only the function name, which collides when the
    same function name appears in multiple routers.
    """
    path_slug = re.sub(r"[^a-zA-Z0-9]", "_", route.path).strip("_")
    method = list(route.methods)[0].lower() if route.methods else "get"
    return f"{method}_{path_slug}"


def create_app() -> FastAPI:
    setup_logging()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "REST API for automatic jewelry data extraction from vendor PDFs. "
            "Supports Qubestar Packing Lists and VED Estimate formats."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        # Prevents operationId collisions that cause Swagger to silently
        # drop or merge endpoint definitions.
        generate_unique_id_function=_make_unique_id,
    )

    # ── CORS ──────────────────────────────────────────────────────────────────
    # allow_origins=["*"] is fine for local dev.
    # In production, replace "*" with your Streamlit deployment URL, e.g.:
    #   allow_origins=["https://your-app.streamlit.app"]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,   # must be False when allow_origins=["*"]
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Routers ───────────────────────────────────────────────────────────────
    app.include_router(health.router)
    app.include_router(extract_router.router)

    return app


app = create_app()
