"""Stateless anonymous Boardview analysis. Never caches user data."""
import base64
import binascii
import os
import tempfile
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from boardview_gencad_reader import parse

PUBLIC_MAX_BYTES = 2 * 1024 * 1024
MAX_NODES = 50

def inspect_inline(filename: str, content_base64: str, operation: str = "summary",
                   reference: str = "", pin: str = "", net: str = "") -> dict:
    """Single-request analysis. Payload is discarded after tool returns."""
    if operation not in ("summary", "component", "pin", "net"):
        return {"status": "ERROR", "reason": "BAD_OPERATION"}
    if not isinstance(content_base64, str) or len(content_base64) > (PUBLIC_MAX_BYTES * 4 // 3 + 100):
        return {"status": "ERROR", "reason": "TOO_LARGE", "limit_bytes": PUBLIC_MAX_BYTES}
    try:
        content = base64.b64decode(content_base64, validate=True)
    except (ValueError, binascii.Error):
        return {"status": "ERROR", "reason": "INVALID_BASE64"}
    if not content or len(content) > PUBLIC_MAX_BYTES:
        return {"status": "ERROR", "reason": "EMPTY_OR_TOO_LARGE"}
    fd, tmp = tempfile.mkstemp(suffix=".cad")
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(content)
        parsed = parse(tmp)
    except (OSError, ValueError, UnicodeError) as exc:
        return {"status": "UNSUPPORTED_FORMAT", "reason": str(exc)[:250]}
    finally:
        try: os.unlink(tmp)
        except OSError: pass
    basic = {"status": "OK", "filename": Path(filename or "board.cad").name[:120],
             "format": parsed["format"], "units_raw": parsed["units_raw"],
             "warnings": parsed["warnings"], "retention": "not stored by tool"}
    if operation == "summary":
        return {**basic, "components_count": len(parsed["components"]),
                "net_count": len(parsed["nets"])}
    if operation in ("component", "pin"):
        c = parsed["components"].get(reference.strip()[:120])
        if not c: return {"status": "NOT_FOUND", "reference": reference[:120]}
        if operation == "component": return {**basic, "component": c}
        if not pin or len(pin)>80: return {"status": "ERROR", "reason":"INVALID_PIN"}
        found = c["pins"].get(pin.strip())
        return {**basic, "reference":reference, "pin":pin,
                "status":"OK" if found else "NET_UNKNOWN",
                "nets": found if found else []}
    if not net or len(net)>160:
        return {"status": "ERROR", "reason":"INVALID_NET"}
    nodes = parsed["nets"].get(net)
    if nodes is None: return {"status": "NOT_FOUND", "net": net}
    return {**basic, "net":net, "nodes":nodes[:MAX_NODES],
            "total_nodes":len(nodes), "truncated":len(nodes)>MAX_NODES}
