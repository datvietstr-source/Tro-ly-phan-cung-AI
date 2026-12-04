"""Opt-in ephemeral board net lookup. No uploaded file, coordinates or schematics."""
import json
import re
from urllib.parse import quote, urlencode

from starlette.requests import Request
from starlette.responses import JSONResponse

from mcp_server import boardripper_bridge as bridge

MAX_BODY = 768 * 1024
MAX_ROWS = 14000
MAX_ACTIVE_INDEXES = 6
KINDS = {"pin", "test", "resistor", "unaddressable"}
SIDES = {"TOP", "BOTTOM"}
_NAME = re.compile(r"^[^\x00-\x1f\x7f]{1,100}$")


def _valid_text(s):
    return isinstance(s, str) and s == s.strip() and _NAME.fullmatch(s)


async def bridge_publish_net_index(request: Request):
    origin = bridge._check_origin(request)
    if origin is None:
        return bridge._fail("ORIGIN_DENIED", 403)
    bridge._prune()
    if not bridge._rate_ok(request):
        return bridge._fail("RATE_LIMIT", 429, origin)
    buf = bytearray()
    async for chunk in request.stream():
        if len(buf) + len(chunk) > MAX_BODY:
            return bridge._fail("NET_INDEX_TOO_LARGE", 413, origin)
        buf.extend(chunk)
    try:
        obj = json.loads(buf)
        if not isinstance(obj, dict) or set(obj) != {"session_token", "board_fingerprint", "rows"}:
            raise ValueError()
        token, fingerprint, rows = (obj[k] for k in ("session_token", "board_fingerprint", "rows"))
        if not isinstance(token, str) or not bridge._TOKEN_RE.fullmatch(token):
            raise ValueError()
        if not isinstance(fingerprint, str) or not bridge._FINGERPRINT.fullmatch(fingerprint):
            raise ValueError()
        if not isinstance(rows, list) or len(rows) > MAX_ROWS:
            raise ValueError()
    except (ValueError, TypeError, UnicodeDecodeError, RecursionError):
        return bridge._fail("INVALID_NET_INDEX", 400, origin)
    session = bridge._sessions.get(token)
    if not session:
        return bridge._fail("SESSION_EXPIRED_OR_NOT_FOUND", 404, origin)
    if (session.get("board") or {}).get("fingerprint") != fingerprint:
        return bridge._fail("BOARD_CHANGED_OR_NOT_SYNCED", 409, origin)
    if not rows:
        session.pop("net_index", None)
        return JSONResponse({"status": "OK", "nets": 0, "pins": 0}, headers=bridge._headers(origin))
    if not session.get("net_index") and sum(bool(s.get("net_index")) for s in bridge._sessions.values()) >= MAX_ACTIVE_INDEXES:
        return bridge._fail("NET_INDEX_CAPACITY", 429, origin)
    by_net = {}
    for row in rows:
        if not isinstance(row, list) or len(row) != 6:
            return bridge._fail("INVALID_NET_INDEX_ROW", 400, origin)
        net, ref, pin, side, kind, area = row
        if (not all(_valid_text(v) for v in (net, ref, pin)) or
            not isinstance(side, str) or side not in SIDES or
            not isinstance(kind, str) or kind not in KINDS or
            type(area) is not int or not 0 <= area <= 1_000_000):
            return bridge._fail("INVALID_NET_INDEX_ROW", 400, origin)
        by_net.setdefault(net, []).append((ref, pin, side, kind, area))
    session["net_index"] = by_net
    return JSONResponse({"status": "OK", "nets": len(by_net), "pins": len(rows)}, headers=bridge._headers(origin))


def _match(items, value):
    if value in items:
        return value
    matches = [s for s in items if s.upper() == value.upper()]
    return matches[0] if len(matches) == 1 else None


def lookup_board_net(session_token, net="", reference="", pin=""):
    bridge._prune()
    if not isinstance(session_token, str) or not bridge._TOKEN_RE.fullmatch(session_token):
        return {"status": "ERROR", "reason": "INVALID_SESSION"}
    for value in (net, reference, pin):
        if not isinstance(value, str) or (value and not _valid_text(value)):
            return {"status": "ERROR", "reason": "INVALID_QUERY"}
    if not (net or reference) or (pin and not reference):
        return {"status": "ERROR", "reason": "REQUIRE_NET_OR_REFERENCE"}
    s = bridge._sessions.get(session_token)
    if not s:
        return {"status": "ERROR", "reason": "SESSION_EXPIRED_OR_NOT_FOUND"}
    board, index = s.get("board"), s.get("net_index")
    if not board or not board.get("fingerprint") or not index:
        return {"status": "ERROR", "reason": "NET_INDEX_NOT_SYNCED", "hint": "Open the correct board, pair Aries Bridge and press Đồng bộ net/chân."}
    name = _match(index, net) if net else None
    if net and not name:
        suggestions = [n for n in index if net.upper() in n.upper()][:8]
        return {"status": "NET_NOT_FOUND", "net": net, "matches": suggestions}
    sets = ((name, index[name]),) if name else index.items()
    entries = [(n, *entry) for n, group in sets for entry in group]
    if reference:
        matched = _match({row[1] for row in entries}, reference)
        entries = [row for row in entries if row[1] == matched and (not pin or row[2] == pin)]
    if not entries:
        return {"status": "TARGET_NOT_FOUND"}
    def spot(row):
        n, ref, p, side, kind, _ = row
        return {"net": n, "reference": ref, "pin": p, "side": side, "kind": kind}
    candidate = entries[0] if pin and len(entries) == 1 and entries[0][4] != "unaddressable" else None
    if name and not reference:
        tests = [row for row in entries if row[4] == "test"]
        if len(tests) == 1:
            candidate = tests[0]
        elif not tests:
            resistors = [row for row in entries if row[4] == "resistor" and row[5] > 0]
            if resistors:
                candidate = sorted(resistors, key=lambda row: (-row[5], row[1].upper(), row[2]))[0]
    # Defensive uniqueness check across the board; never emit a link for an ambiguous pad.
    if candidate and sum(e[0:3] == candidate[0:3] for e in entries) > 1:
        candidate = None
    target = spot(candidate) if candidate else None
    url = None
    if target or name:
        selectors = ({"net": target["net"], "ref": target["reference"], "pin": target["pin"]}
                     if target else {"net": name})
        url = bridge._measurement_link_base(board) + "&" + urlencode(selectors, quote_via=quote)
    return {"status": "OK", "source": "net/pin index decoded by the paired BoardRipper viewer",
            "board": {"file_name": board["file_name"], "revision": board["revision"]},
            "net": name, "node_count": len(entries), "nodes": [spot(r) for r in entries[:24]],
            "truncated": len(entries) > 24, "recommended_pad": target, "url": url,
            "limits": "Electrical membership only. No schematic voltage, sequencing or physical accessibility inferred."}
