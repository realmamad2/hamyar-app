"""HTTP error type and FastAPI exception handler (port of apiHandler + HttpError)."""
from __future__ import annotations

from typing import Optional

from fastapi import Request
from fastapi.responses import JSONResponse


class HttpError(Exception):
    """A thrown HTTP error: status code, Persian message, optional field errors."""

    def __init__(self, status: int, message: str, errors: Optional[dict] = None) -> None:
        super().__init__(message)
        self.status = status
        self.message = message
        self.errors = errors


async def http_error_handler(_: Request, exc: HttpError) -> JSONResponse:
    body: dict = {"message": exc.message}
    if exc.errors:
        body["errors"] = exc.errors
    return JSONResponse(body, status_code=exc.status)


async def unhandled_handler(_: Request, exc: Exception) -> JSONResponse:
    # Mirrors apiHandler's catch-all: log + generic Persian 500.
    import traceback
    traceback.print_exc()
    return JSONResponse({"message": "خطای سرور. بعداً تلاش کنید."}, status_code=500)


async def parse_json_body(request: Request) -> dict:
    """Read the request body as JSON; raise HttpError(400) on bad/empty JSON.

    Mirrors the original ``try { body = await req.json() } catch { 400 }``.
    """
    import json
    raw = await request.body()
    if not raw:
        # Empty body behaves like {} for routes that swallow parse errors
        # (requests/[id]/complete) — but most routes expect an object. Callers
        # that need "bad JSON -> 400" get it here; callers that want {} on
        # failure should use ``parse_json_or_empty``.
        raise HttpError(400, "درخواست نامعتبر است.")
    try:
        data = json.loads(raw)
    except Exception:
        raise HttpError(400, "درخواست نامعتبر است.")
    if not isinstance(data, dict):
        raise HttpError(400, "درخواست نامعتبر است.")
    return data


async def parse_json_or_empty(request: Request) -> dict:
    """Like parse_json_body but returns {} on bad/empty JSON (complete-route semantics)."""
    import json
    raw = await request.body()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}
