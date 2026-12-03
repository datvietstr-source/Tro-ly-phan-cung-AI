"""Two strictly isolated MCP endpoints:
  /mcp          public, zero-login, stateless read-only
  /private/mcp  OAuth required, per-user in-memory Boardview cache
OAuth is optional for public access but never bypassed for private operations.
"""
import contextlib
import os
from starlette.applications import Starlette
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.requests import Request
from starlette.routing import Mount, Route
from mcp_server.public_server import PUBLIC_APP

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
        "anonymous":"stateless inline analysis; max 2 MiB; GenCAD text only",
        "authenticated":"OAuth bearer token required for private tools",
    })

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
    Route("/.well-known/openai-apps-challenge", domain_challenge, methods=["GET"]),
]
if PRIVATE_APP is not None:
    routes.append(Mount("/private", app=PRIVATE_APP.streamable_http_app()))
routes.append(Mount("/", app=PUBLIC_APP.streamable_http_app()))
application = Starlette(routes=routes, lifespan=lifespan)
