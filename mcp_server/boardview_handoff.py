"""Aries Boardview one-time handoff: explicit consent, bounded in-RAM data, no persistence.

Security: a random token is a bearer capability. Treat links as secrets.
Use a single worker for in-memory handoff; an external store is needed for multi-worker.
"""
import base64
import binascii
import secrets
import threading
import time
from pathlib import Path
from starlette.responses import Response, JSONResponse

MAX_FILE_BYTES = 3 * 1024 * 1024
MAX_PENDING = 6
TTL_SECONDS = 300
BOARD_EXTS = {".tvw", ".fz", ".cad", ".brd", ".bdv", ".bv", ".brd2"}
FRONTEND_ORIGIN = "https://datvietstr-source.github.io"
BOARD_URL = "https://datvietstr-source.github.io/BoardRipper-aries-bridge/"
_store = {}
_lock = threading.Lock()

def _expire(now):
    for k, row in list(_store.items()):
        if row["expires"] < now:
            del _store[k]

def stage_boardview(filename: str, content_base64: str, confirmed: bool = False) -> dict:
    """Stage an explicitly authorized small Boardview file for one-time transfer.
    No parsing or public file listing; only a 256-bit random one-time token.
    """
    if not confirmed:
        return {"status": "CONSENT_REQUIRED", "message": "Confirm upload to Render before staging."}
    name = Path(filename.replace("\\", "/")).name[:128]
    suffix = Path(name).suffix.lower()
    if suffix not in BOARD_EXTS or not name or "/" in name:
        return {"status": "ERROR", "reason": "UNSUPPORTED_EXTENSION"}
    if len(content_base64) > ((MAX_FILE_BYTES + 2)//3)*4 + 16:
        return {"status": "ERROR", "reason": "TOO_LARGE"}
    try:
        raw = base64.b64decode(content_base64, validate=True)
    except (ValueError, binascii.Error):
        return {"status": "ERROR", "reason": "INVALID_BASE64"}
    if not raw or len(raw) > MAX_FILE_BYTES:
        return {"status": "ERROR", "reason": "EMPTY_OR_TOO_LARGE"}
    now = time.monotonic()
    token = secrets.token_urlsafe(32)
    with _lock:
        _expire(now)
        if len(_store) >= MAX_PENDING:
            return {"status": "BUSY", "reason": "TOO_MANY_PENDING_UPLOADS"}
        _store[token] = {"name": name, "bytes": raw, "expires": now + TTL_SECONDS}
    return {
        "status": "READY",
        "filename": name,
        "size_bytes": len(raw),
        "expires_seconds": TTL_SECONDS,
        "open_url": BOARD_URL + "#aries_import=" + token,
        "privacy": "Temporary bytes held in the MCP server memory; one successful retrieval consumes them.",
    }

async def deliver_boardview(request):
    """GET /bridge/boardview/{token}. Read once with explicit GitHub Pages Origin."""
    origin = request.headers.get("origin", "")
    common = {"Cache-Control": "no-store", "Vary": "Origin"}
    if origin != FRONTEND_ORIGIN:
        return JSONResponse({"error": "ORIGIN_NOT_ALLOWED"}, status_code=403, headers=common)
    token = request.path_params.get("token", "")
    if not (25 <= len(token) <= 70):
        return JSONResponse({"error": "INVALID_TOKEN"}, status_code=404, headers=common)
    with _lock:
        _expire(time.monotonic())
        row = _store.pop(token, None)
    headers = {**common, "Access-Control-Allow-Origin": FRONTEND_ORIGIN}
    if not row:
        return JSONResponse({"error": "EXPIRED_OR_ALREADY_USED"}, status_code=404, headers=headers)
    from urllib.parse import quote
    headers["Content-Disposition"] = "attachment; filename*=UTF-8''" + quote(row["name"])
    headers["X-Boardview-Filename"] = quote(row["name"])
    headers["Access-Control-Expose-Headers"] = "X-Boardview-Filename"
    return Response(row["bytes"], media_type="application/octet-stream", headers=headers)
