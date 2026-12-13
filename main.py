"""Hamyar backend — FastAPI application factory and entrypoint.

Run with:
    uvicorn app.main:app --host 0.0.0.0 --port 8000
or:
    python -m app.main
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .db import init_db
from .errors import HttpError, http_error_handler, unhandled_handler
from .routers import ALL_ROUTERS

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STATIC_CLIENT_DIR = PROJECT_ROOT / "static_client"
PUBLIC_DIR = PROJECT_ROOT / "public"


def create_app() -> FastAPI:
    app = FastAPI(
        title="Hamyar API",
        version="1.0.0",
        description="Persian educational help/companionship platform — FastAPI port of the Next.js backend.",
        docs_url="/docs",
        redoc_url=None,
    )

    # CORS — comma-separated origins in CORS_ORIGINS, or "*" for all.
    origins_raw = os.environ.get("CORS_ORIGINS", "*").strip()
    if origins_raw == "*":
        allow_origins = ["*"]
    else:
        allow_origins = [o.strip() for o in origins_raw.split(",") if o.strip()]
    # Capacitor loads the static export from capacitor://localhost on Android.
    allow_origins += ["capacitor://localhost", "http://localhost", "http://localhost:3000"]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allow_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Exception handling — HttpError -> structured Persian envelope, else 500.
    app.add_exception_handler(HttpError, http_error_handler)
    app.add_exception_handler(Exception, unhandled_handler)

    # Ensure the SQLite schema exists (idempotent).
    init_db()
    # Make sure the upload directory exists before StaticFiles mounts it.
    (PUBLIC_DIR / "uploads" / "messages").mkdir(parents=True, exist_ok=True)

    # Mount uploaded message files at /uploads/...
    app.mount("/uploads", StaticFiles(directory=str(PUBLIC_DIR / "uploads")), name="uploads")

    # All API routers.
    for r in ALL_ROUTERS:
        app.include_router(r)

    # Minimal HTML test client at "/".
    @app.get("/", include_in_schema=False)
    async def index():
        idx = STATIC_CLIENT_DIR / "index.html"
        if idx.exists():
            return FileResponse(str(idx))
        return {"message": "Hamyar API. See /docs."}

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run("app.main:app", host=host, port=port, reload=False)
