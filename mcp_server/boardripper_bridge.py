"""Ephemeral, opt-in BoardRipper selection relay.

Unauthenticated MCP readers must present the unguessable per-session pairing token.
No TVW/FZ files, images or schematic contents are transmitted or stored.
Single-process ephemeral memory. Not a multi-user persistent database.
"""
import json
import os
import re
import secrets
import time
from collections import OrderedDict

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

TTL_SECONDS = 600
MAX_SESSIONS = 100
MAX_BODY = 2048
MAX_CALLS_PER_MINUTE = 30
_ALLOWED_ORIGINS = {
    s.strip().rstrip("/")
    for s in os.getenv(
        "ARIES_BRIDGE_ORIGINS",
        "https://datvietstr-source.github.io",
    ).split(",")
    if s.strip()
}
_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{32,128}$")
_VALUE_RE = re.compile(r"^[^\x00-\x1f\x7f]{1,100}$")
_VALID_SIDES = {"TOP", "BOTTOM", "UNKNOWN"}
_sessions = OrderedDict()
_rate = {}

def _prune():
    now = time.monotonic()
    for token, rec in list(_sessions.items()):
        if now - rec["created"] >= TTL_SECONDS:
            _sessions.pop(token, None)
    while len(_sessions) > MAX_SESSIONS:
        _sessions.popitem(last=False)
    for key, (start, _count) in list(_rate.items()):
        if now - start > 60:
            _rate.pop(key, None)

def _headers(origin):
    if origin in _ALLOWED_ORIGINS:
        return {
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Methods": "POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type",
            "Access-Control-Max-Age": "600",
            "Vary": "Origin",
            "Cache-Control": "no-store",
        }
    return {"Cache-Control": "no-store"}

def _fail(code, status=400, origin=""):
    return JSONResponse({"status": "ERROR", "code": code},
                        status_code=status, headers=_headers(origin))

def _check_origin(request):
    origin = request.headers.get("origin", "")
    # Do not allow opaque origins or requests from unapproved browser sites.
    return origin if origin in _ALLOWED_ORIGINS else None

def _rate_ok(request):
    # Rate limits are best-effort per process, not a perimeter DoS defense.
    key = request.client.host if request.client else "unknown"
    now = time.monotonic()
    start, count = _rate.get(key, (now, 0))
    if now - start >= 60:
        start, count = now, 0
    _rate[key] = (start, count + 1)
    return count < MAX_CALLS_PER_MINUTE

async def bridge_preflight(request: Request):
    origin = _check_origin(request)
    if origin is None:
        return _fail("ORIGIN_DENIED", 403)
    return Response(status_code=204, headers=_headers(origin))

async def bridge_create_session(request: Request):
    origin = _check_origin(request)
    if origin is None:
        return _fail("ORIGIN_DENIED", 403)
    _prune()
    if not _rate_ok(request):
        return _fail("RATE_LIMIT", 429, origin)
    token = secrets.token_urlsafe(32)
    _sessions[token] = {"created": time.monotonic(), "selection": None}
    _prune()
    return JSONResponse({"status": "OK", "session_token": token,
                         "expires_seconds": TTL_SECONDS},
                        headers=_headers(origin))

def validate_selection(value):
    if not isinstance(value, dict):
        raise ValueError("INVALID_SELECTION")
    if set(value) - {"component", "pin", "net", "side", "source"}:
        raise ValueError("UNEXPECTED_FIELDS")
    out = {}
    for field in ("component", "pin", "net"):
        raw = value.get(field)
        if not isinstance(raw, str) or not _VALUE_RE.fullmatch(raw.strip()):
            raise ValueError("INVALID_" + field.upper())
        out[field] = raw.strip()
    side = value.get("side", "UNKNOWN")
    if side not in _VALID_SIDES:
        raise ValueError("INVALID_SIDE")
    if value.get("source") != "boardripper-lite-user-selection":
        raise ValueError("INVALID_SOURCE")
    out["side"] = side
    out["source"] = "boardripper-lite-user-selection"
    out["confidence"] = "viewer selection only; schematic not cross-verified"
    return out

async def bridge_publish_selection(request: Request):
    origin = _check_origin(request)
    if origin is None:
        return _fail("ORIGIN_DENIED", 403)
    _prune()
    if not _rate_ok(request):
        return _fail("RATE_LIMIT", 429, origin)
    if int(request.headers.get("content-length") or "0") > MAX_BODY:
        return _fail("PAYLOAD_TOO_LARGE", 413, origin)
    body = await request.body()
    if len(body) > MAX_BODY:
        return _fail("PAYLOAD_TOO_LARGE", 413, origin)
    try:
        obj = json.loads(body)
        token = obj["session_token"]
        if not isinstance(token, str) or not _TOKEN_RE.fullmatch(token):
            return _fail("INVALID_SESSION", 400, origin)
        data = validate_selection(obj["selection"])
    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        return _fail("INVALID_RECORD", 400, origin)
    session = _sessions.get(token)
    if session is None:
        return _fail("SESSION_EXPIRED_OR_NOT_FOUND", 404, origin)
    session["selection"] = data
    return JSONResponse({"status": "OK", "received": True}, headers=_headers(origin))

def read_bridge_selection(session_token: str, consume: bool = True) -> dict:
    """MCP read requires the same secret pairing token copied from BoardRipper."""
    _prune()
    if not isinstance(session_token, str) or not _TOKEN_RE.fullmatch(session_token):
        return {"status": "ERROR", "reason": "INVALID_SESSION"}
    session = _sessions.get(session_token)
    if session is None:
        return {"status": "ERROR", "reason": "SESSION_EXPIRED_OR_NOT_FOUND"}
    if session["selection"] is None:
        return {"status": "WAITING_FOR_SELECTION"}
    record = dict(session["selection"])
    if consume:
        session["selection"] = None
    return {"status": "OK", "selection": record}
