"""Public, zero-login MCP tools. No user/session persistence."""
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp_server.public_logic import inspect_inline

PUBLIC_APP = FastMCP(
    "Tro ly phan cung AI - public",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[
            "tro-ly-phan-cung-ai-mcp.onrender.com",
            "tro-ly-phan-cung-ai-mcp.onrender.com:*",
        ],
        allowed_origins=[
            "https://mcptest.io",
            "https://chatgpt.com",
            "https://tro-ly-phan-cung-ai-mcp.onrender.com",
        ],
    ),
    instructions=(
        "Public read-only tools; no account required. "
        "Boardview files are parsed in memory in a single request, not saved. "
        "Never invent nets, pad coordinates or voltages. "
        "For persistent authenticated Boardview tools connect /private/mcp."
    ),
)

@PUBLIC_APP.tool()
def boardview_supported_formats() -> dict:
    """Public: report genuinely supported Boardview types and privacy limits, without uploading files."""
    return {
        "status":"OK",
        "supported":["plain-text GenCAD 1.x"],
        "not_verified":["binary .BRD", "encrypted .FZ", "proprietary formats"],
        "anonymous_max_bytes": 2097152,
        "anonymous_mode":"one request, no cache; do not assume attachments automatically reach MCP",
        "private_mode":"OAuth endpoint /private/mcp when configured"
    }

@PUBLIC_APP.tool()
def boardview_inspect_inline(filename: str, content_base64: str,
                             operation: str = "summary", reference: str = "",
                             pin: str = "", net: str = "") -> dict:
    """Public: inspect a small GenCAD text boardview in ONE tool call. 
    Operations: summary, component, pin, net. Max 2 MiB decoded.
    Data are parsed and discarded; no board ID, cross-user cache or login.
    Client must provide base64 explicitly; chat attachments are not forwarded automatically.
    """
    return inspect_inline(filename, content_base64, operation, reference, pin, net)
