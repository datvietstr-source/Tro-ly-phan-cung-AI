"""Ephemeral, opt-in BoardRipper selection relay.

Unauthenticated MCP readers must present the unguessable per-session pairing token.
Board metadata, selected pins, and an optional consented net index in RAM.
No TVW/FZ byte files, coordinates, images or schematics are transferred.
Single-process ephemeral memory. Not a multi-user persistent database.
"""
import json
import os
import re
import secrets
import time
from collections import OrderedDict
from urllib.parse import quote, urlencode

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

TTL_SECONDS = 600
_BOARD_ID = re.compile(r"^[1-9][0-9]{0,11}:(?:0|[1-9][0-9]{0,5})$")
_BOARD_FIELD = re.compile(r"^[^\x00-\x1f\x7f]{1,240}$")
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
_FINGERPRINT = re.compile(r"^[0-9a-f]{64}$")
_VIEWER = "https://datvietstr-source.github.io/BoardRipper-aries-bridge/"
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
    _sessions[token] = {"created": time.monotonic(), "selection": None, "board_aware": False, "board": None}
    _prune()
    return JSONResponse({"status": "OK", "session_token": token,
                         "expires_seconds": TTL_SECONDS, "board_context": True, "measurement_links": True,
                         "net_index": True},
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

def validate_board(value):
    if value is None:
        return None
    required_keys = {"id", "file_name", "revision"}
    if not isinstance(value, dict) or not required_keys <= set(value) <= required_keys | {"fingerprint"}:
        raise ValueError("INVALID_BOARD")
    board_id, name, revision = (value[key] for key in ("id", "file_name", "revision"))
    if not isinstance(board_id, str) or not _BOARD_ID.fullmatch(board_id):
        raise ValueError("INVALID_BOARD_ID")
    if not isinstance(name, str) or not _BOARD_FIELD.fullmatch(name):
        raise ValueError("INVALID_BOARD_FILENAME")
    if revision is not None and (
        not isinstance(revision, str) or not _BOARD_FIELD.fullmatch(revision)
    ):
        raise ValueError("INVALID_BOARD_REVISION")
    out = {"id": board_id, "file_name": name, "revision": revision}
    if "fingerprint" in value:
        fingerprint = value["fingerprint"]
        if not isinstance(fingerprint, str) or not _FINGERPRINT.fullmatch(fingerprint):
            raise ValueError("INVALID_BOARD_FINGERPRINT")
        out["fingerprint"] = fingerprint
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
        has_board = "board" in obj
        board = validate_board(obj["board"]) if has_board else None
        selection = obj["selection"]
        data = None if has_board and selection is None else validate_selection(selection)
        if has_board and board is None and data is not None:
            raise ValueError("BOARD_REQUIRED")
    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        return _fail("INVALID_RECORD", 400, origin)
    session = _sessions.get(token)
    if session is None:
        return _fail("SESSION_EXPIRED_OR_NOT_FOUND", 404, origin)
    if session["board_aware"] and not has_board:
        return _fail("BOARD_CONTEXT_REQUIRED", 400, origin)
    if has_board:
        previous_fingerprint = (session["board"] or {}).get("fingerprint")
        if previous_fingerprint != (board or {}).get("fingerprint"):
            session.pop("net_index", None)
        session["board_aware"] = True
        session["board"] = board
    # Publish snapshot atomically, even if the new board has no selected pin.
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
    context = {}
    if session["board_aware"]:
        current = session["board"]
        context["board"] = dict(current) if current is not None else None
        if current and current.get("fingerprint"):
            context["net_index_ready"] = bool(session.get("net_index"))
            # Available even on the previous MCP tool schema and without a selected pin.
            context["measurement_link_base"] = _measurement_link_base(current)
    if session["selection"] is None:
        return {"status": "WAITING_FOR_SELECTION", **context}
    record = dict(session["selection"])
    if consume:
        session["selection"] = None
    return {"status": "OK", "selection": record, **context}


def _measurement_link_base(board):
    query = urlencode({"aries_measure": "1", "board_sig": board["fingerprint"],
                       "board_file": board["file_name"]}, quote_via=quote)
    return _VIEWER + "#" + query

def measurement_link(session_token: str, net: str = "", reference: str = "", pin: str = "") -> dict:
    """Build a board-scoped link without claiming the point exists before local verification."""
    selector = {}
    for key, value in (("net", net), ("ref", reference), ("pin", pin)):
        if not isinstance(value, str) or (value and not _VALUE_RE.fullmatch(value.strip())):
            return {"status": "ERROR", "reason": "INVALID_TARGET"}
        if value:
            selector[key] = value.strip()
    if ("ref" in selector) != ("pin" in selector) or not ("net" in selector or "ref" in selector):
        return {"status": "ERROR", "reason": "EXPECTED_NET_OR_REFERENCE_AND_PIN"}

    result = read_bridge_selection(session_token, consume=False)
    if result["status"] == "ERROR":
        return result
    link_base = result.get("measurement_link_base")
    if not link_base:
        return {"status": "ERROR", "reason": "NO_VERIFIED_BOARD_CONTEXT",
                "hint": "Open the correct board in the updated viewer and reconnect Aries Bridge."}
    board = result["board"]
    return {
        "status": "OPEN_TO_VERIFY",
        "url": link_base + "&" + urlencode(selector, quote_via=quote),
        "board": {"file_name": board["file_name"], "revision": board["revision"]},
        "target": selector,
        "verification": "The viewer must match the board and resolve the exact local target before highlighting.",
    }
