#!/usr/bin/env python3
"""Trợ lý phần cứng AI: read-only Boardview tools shared by stdio and HTTP ASGI.
OAuth required for all HTTP tool invocations; tenant-scoped ephemeral cache.
"""
import base64
import binascii
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
from collections import OrderedDict

from mcp.server.fastmcp import FastMCP
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp_server.oauth import make_auth

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from boardview_gencad_reader import parse  # same parser as bundled v1.1

TOKEN_VERIFIER, AUTH_SETTINGS = make_auth()
APP = FastMCP("Tro ly phan cung AI - Boardview", stateless_http=True, json_response=True,
              token_verifier=TOKEN_VERIFIER, auth=AUTH_SETTINGS, instructions=(
    "Board-specific, read-only Boardview tools. Verify net and pin data from uploaded source. "
    "Do not infer missing pin nets or millimeter coordinates. "
    "Always cross-check with current motherboard schematic before proposing a measurement."
))
MAX_FILE_BYTES = 15 * 1024 * 1024
MAX_BOARDS = 3
# Handles are cryptographically unguessable; in-memory only, lost on restart.
BOARDS = OrderedDict()

def _owner() -> str | None:
    """Authenticated token identity, absent in unauthenticated/stdio/test calls."""
    current = get_access_token()
    if current is None or not current.subject:
        return None
    # Namespaced by issuer, not merely user name.
    return f"{os.environ['ARIES_OAUTH_ISSUER']}|{current.subject}"

def _load_bytes(content: bytes, filename: str) -> dict:
    owner = _owner()
    if not owner:
        return {"status": "ERROR", "reason": "OAUTH_REQUIRED"}
    if len(content) > MAX_FILE_BYTES:
        return {"status": "ERROR", "reason": "FILE_TOO_LARGE", "max_bytes": MAX_FILE_BYTES}
    if not content:
        return {"status": "ERROR", "reason": "EMPTY_FILE"}
    # Accept only proven text GenCAD; .cad extension alone is never proof.
    import tempfile
    fd, tmp = tempfile.mkstemp(suffix=".cad")
    try:
        with os.fdopen(fd, "wb") as fp: fp.write(content)
        out = parse(tmp)
    except (OSError, ValueError, UnicodeError) as exc:
        return {"status": "UNSUPPORTED_FORMAT", "reason": str(exc)[:300],
                "note": "Text GenCAD 1.x only; FZ, binary BRD, and protected files are not supported."}
    finally:
        try: os.unlink(tmp)
        except OSError: pass
    handle = secrets.token_urlsafe(24)
    out["source"] = Path(filename).name[:160]
    out["sha256"] = hashlib.sha256(content).hexdigest()
    out["_owner"] = owner
    BOARDS[handle] = out
    BOARDS.move_to_end(handle)
    while len(BOARDS) > MAX_BOARDS: BOARDS.popitem(last=False)
    return {"status": "OK", "board_id": handle, "filename": out["source"],
            "format": out["format"], "sha256": out["sha256"],
            "components_count": len(out["components"]),
            "net_count": len(out["nets"]), "units_raw": out["units_raw"],
            "warnings": out["warnings"],
            "lifetime": "Process memory only; board_id expires on restart or cache eviction."}

def _get(board_id: str):
    owner = _owner()
    if owner is None or board_id not in BOARDS or BOARDS[board_id].get("_owner") != owner:
        return None
    BOARDS.move_to_end(board_id)
    return BOARDS[board_id]

@APP.tool()
def boardview_load_base64(filename: str, content_base64: str) -> dict:
    """Load a GenCAD 1.x text boardview provided as base64 bytes. Returns private ephemeral board_id. 
    ChatGPT chat attachments are NOT automatically transferred to this tool; a compatible upload bridge is required.
    Max file size 15 MiB. Never load unknown code or infer encrypted formats.
    """
    if len(content_base64) > (MAX_FILE_BYTES * 4 // 3 + 100):
        return {"status": "ERROR", "reason": "ENCODED_FILE_TOO_LARGE"}
    try:
        data = base64.b64decode(content_base64, validate=True)
    except (binascii.Error, ValueError):
        return {"status": "ERROR", "reason": "INVALID_BASE64"}
    return _load_bytes(data, filename)

@APP.tool()
def boardview_load_local(filename: str) -> dict:
    """Load a local boardview from the explicitly configured ARIES_BOARDVIEW_DIR only.
    Desktop/local runtime only. Never fetch URLs or arbitrary filesystem paths.
    The folder must exist and be configured by the technician.
    """
    return {"status": "ERROR", "reason": "REMOTE_LOCAL_FILE_READING_DISABLED"}

@APP.tool()
def boardview_summary(board_id: str) -> dict:
    """Return verified format, source, units, and component/net counts."""
    board = _get(board_id)
    if not board: return {"status":"ERROR","reason":"BOARD_NOT_FOUND"}
    return {"status":"OK","filename":board["source"],"sha256":board["sha256"],
            "format":board["format"],"units_raw":board["units_raw"],
            "components_count":len(board["components"]),"net_count":len(board["nets"]),
            "warnings":board["warnings"]}

@APP.tool()
def boardview_find_component(board_id: str, reference: str) -> dict:
    """Exact component lookup: position, side, rotation, footprint and SIGNAL/NODE-reported pin nets.
    Pins absent from SIGNALS must be reported UNKNOWN, not unconnected.
    """
    board=_get(board_id)
    if not board: return {"status":"ERROR","reason":"BOARD_NOT_FOUND"}
    comp=board["components"].get(reference.strip())
    if not comp: return {"status":"NOT_FOUND","reference":reference}
    return {"status":"OK","component":comp,"warning":"Pin list is only SIGNAL/NODE data, not full footprint pinout."}

@APP.tool()
def boardview_find_pin(board_id: str, reference: str, pin: str) -> dict:
    """Check an exact reference/pin against SIGNAL/NODE data. Missing mapping is UNKNOWN, not NC."""
    board=_get(board_id)
    if not board: return {"status":"ERROR","reason":"BOARD_NOT_FOUND"}
    comp=board["components"].get(reference.strip())
    if not comp: return {"status":"NOT_FOUND","reference":reference}
    nets=comp["pins"].get(pin.strip())
    if not nets: return {"status":"NET_UNKNOWN","reference":reference,"pin":pin,
                         "warning":"No NODE mapping observed. Do not infer NC or pin function."}
    return {"status":"OK","reference":reference,"pin":pin,"nets":nets}

@APP.tool()
def boardview_trace_net(board_id: str, net: str, offset: int = 0, limit: int = 100) -> dict:
    """List nodes on exact electrical net; paginated max 100 nodes. Does not prove point accessibility."""
    board=_get(board_id)
    if not board: return {"status":"ERROR","reason":"BOARD_NOT_FOUND"}
    if net not in board["nets"]: return {"status":"NOT_FOUND","net":net}
    if not 0 <= offset <= 1000000: return {"status":"ERROR","reason":"BAD_OFFSET"}
    if not 1 <= limit <= 100: return {"status":"ERROR","reason":"BAD_LIMIT"}
    nodes=board["nets"][net]
    return {"status":"OK","net":net,"total_nodes":len(nodes),
            "nodes":nodes[offset:offset+limit],"offset":offset,
            "has_more":offset+limit<len(nodes),
            "warning":"Same net does not prove pad accessibility or safe probing."}

@APP.tool()
def boardview_search(board_id: str, query: str, kind: str = "component", limit: int = 30) -> dict:
    """Case-insensitive substring search component references or net names; max 50 matches."""
    board=_get(board_id)
    if not board: return {"status":"ERROR","reason":"BOARD_NOT_FOUND"}
    if kind not in ("component","net"): return {"status":"ERROR","reason":"BAD_KIND"}
    if not 1 <= limit <= 50: return {"status":"ERROR","reason":"BAD_LIMIT"}
    if not query or len(query)>100: return {"status":"ERROR","reason":"BAD_QUERY"}
    source=board["components"] if kind=="component" else board["nets"]
    results=[name for name in source if query.casefold() in name.casefold()][:limit]
    return {"status":"OK","kind":kind,"query":query,"matches":results}

@APP.tool()
def boardview_unload(board_id: str) -> dict:
    """Forget one boardview from the in-memory cache. No original board file is modified."""
    if _get(board_id) is None:
        return {"status": "NOT_FOUND", "unloaded": False}
    existed=BOARDS.pop(board_id,None) is not None
    return {"status":"OK" if existed else "NOT_FOUND","unloaded":existed}

if __name__ == "__main__":
    # OAuth is HTTP-only: do not run authenticated tools over stdio.
    raise SystemExit("Use uvicorn mcp_server.http_server:application for OAuth MCP.")
