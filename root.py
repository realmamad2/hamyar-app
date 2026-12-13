"""GET /api — health/ping (matches src/app/api/route.ts)."""
from __future__ import annotations

from fastapi import APIRouter

router = APIRouter()


@router.get("/api")
async def api_root():
    return {"message": "Hello, world!"}
