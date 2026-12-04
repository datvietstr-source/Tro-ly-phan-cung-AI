"""Two strictly isolated MCP endpoints:
  /mcp          public, zero-login, stateless read-only
  /private/mcp  OAuth required, per-user in-memory Boardview cache
OAuth is optional for public access but never bypassed for private operations.
"""
import contextlib
import os
from pathlib import Path
from starlette.applications import Starlette
from starlette.responses import JSONResponse, PlainTextResponse, HTMLResponse, Response
from starlette.requests import Request
from starlette.routing import Mount, Route
from mcp_server.public_server import PUBLIC_APP
from mcp_server.boardripper_bridge import (
    bridge_preflight,
bridge_create_session,
bridge_publish_selection
)
from mcp_server.boardview_handoff import deliver_boardview
from mcp_server.boardripper_net_index import bridge_publish_net_index
keys = ("ARIES_MCP_URL", "ARIES_OAUTH_ISSUER", "ARIES_OAUTH_JWKS_URL")
present = [bool(os.getenv(k)) for k in keys]
if any(present) and not all(present):
    raise RuntimeError("OAuth configuration incomplete; set all three ARIES_* variables or none")
PRIVATE_APP = None
if all(present):
    if not os.getenv("ARIES_MCP_URL", "").endswith("/private/mcp"):
        raise RuntimeError("ARIES_MCP_URL must end in /private/mcp for protected endpoint")
    from mcp_server.server import APP as PRIVATE_APP

async def health(request: Request):
    return JSONResponse({
        "status":"OK", "service":"Trợ lý phần cứng AI Boardview MCP",
        "public_mcp":"/mcp",
        "private_mcp":"/private/mcp" if PRIVATE_APP is not None else "disabled",
        "anonymous":"stateless inline GenCAD 2 MiB; optional TVW/FZ/BRD visual engine 4 MiB",
        "authenticated":"OAuth bearer token required for private tools",
    })

async def visual_upload_form(request: Request):
    return HTMLResponse("""<!doctype html><html lang="vi"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Trợ lý bo mạch – xem Boardview</title>
<style>body{font-family:system-ui;background:#101e2d;color:white;max-width:620px;margin:30px auto;padding:16px}
input,select,button{display:block;margin:12px 0;padding:12px;width:100%;box-sizing:border-box}
button{background:#0a9cdd;border:0;color:white;font-weight:bold}small{color:#b9cbdb}</style>
<h2>Trợ lý bo mạch AI</h2>
<p>Hiển thị bản đồ vị trí linh kiện từ file Boardview thật (không phải ảnh PCB).</p>
<form method="POST" action="/boardview/render" enctype="multipart/form-data">
<label>Chọn file Boardview TVW, FZ, CAD, BRD (tối đa 4 MiB)
<input name="file" type="file" accept=".tvw,.fz,.cad,.brd,.brd2,.bv" required></label>
<label>Net (để trống nếu xem toàn bộ) <input name="net" maxlength="120" placeholder="VCCGT"></label>
<label>Mặt bo <select name="side"><option>TOP</option><option>BOTTOM</option></select></label>
<button type="submit">Tạo ảnh PNG</button>
</form>
<small>Ảnh đánh dấu tâm linh kiện, KHÔNG biểu diễn tọa độ pad, đường đồng hoặc ảnh chụp mạch.
Dữ liệu được gửi qua HTTPS tới server công khai để phân tích tạm thời; không tải tài liệu bảo mật nếu chưa được phép.
File FZ mã hóa có thể không mở được nếu thiếu khóa hợp lệ.</small>
</html>""",headers={"Cache-Control":"no-store"})

async def visual_upload_render(request: Request):
    if int(request.headers.get("content-length","0") or 0) > 5*1024*1024:
        return JSONResponse({"status":"ERROR","reason":"REQUEST_TOO_LARGE"},status_code=413)
    from mcp_server.visual_engine import _parse, render_model, ALLOWED, MAX_BYTES
    try:
        form=await request.form(max_files=1,max_fields=3)
        upload=form.get("file")
        if upload is None: raise ValueError("MISSING_FILE")
        suffix=Path(upload.filename or "").suffix.lower()
        if suffix not in ALLOWED:raise ValueError("UNSUPPORTED_EXTENSION")
        data=await upload.read(MAX_BYTES+1)
        if not data or len(data)>MAX_BYTES:raise ValueError("FILE_TOO_LARGE_OR_EMPTY")
        from mcp_server.visual_engine import _parse
        model=_parse(suffix,data)
        net=str(form.get("net","")).strip()[:120]
        side=str(form.get("side","TOP")).strip().upper()
        png,metadata=render_model(model,net=net,side=side,size=896)
        return Response(png,media_type="image/png",
                        headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})
    except Exception as exc:
        return JSONResponse({"status":"ERROR","reason":(type(exc).__name__+": "+str(exc))[:250]},
                            status_code=422,headers={"Cache-Control":"no-store"})

async def domain_challenge(request: Request):
    token = os.getenv("OPENAI_APPS_CHALLENGE", "")
    if not token: return PlainTextResponse("Not configured", status_code=404)
    return PlainTextResponse(token, headers={"Cache-Control":"no-store"})

@contextlib.asynccontextmanager
async def lifespan(app):
    async with PUBLIC_APP.session_manager.run():
        if PRIVATE_APP is not None:
            async with PRIVATE_APP.session_manager.run():
                yield
        else:
            yield

routes = [
    Route("/", health, methods=["GET"]),
    Route("/health", health, methods=["GET"]),
    Route("/boardview", visual_upload_form, methods=["GET"]),
    Route("/boardview/render", visual_upload_render, methods=["POST"]),
    Route("/.well-known/openai-apps-challenge", domain_challenge, methods=["GET"]),
    Route("/bridge/session", bridge_preflight, methods=["OPTIONS"]),
    Route("/bridge/session", bridge_create_session, methods=["POST"]),
    Route("/bridge/selection", bridge_preflight, methods=["OPTIONS"]),
    Route("/bridge/selection", bridge_publish_selection, methods=["POST"]),
    Route("/bridge/net-index", bridge_preflight, methods=["OPTIONS"]),
    Route("/bridge/net-index", bridge_publish_net_index, methods=["POST"]),
  Route("/bridge/boardview/{token}", deliver_boardview, methods=["GET"]),
]
if PRIVATE_APP is not None:
    routes.append(Mount("/private", app=PRIVATE_APP.streamable_http_app()))
routes.append(Mount("/", app=PUBLIC_APP.streamable_http_app()))
application = Starlette(routes=routes, lifespan=lifespan)
