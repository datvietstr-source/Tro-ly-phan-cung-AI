"""Public, zero-login MCP tools. No user/session persistence."""
from mcp.server.fastmcp import FastMCP, Image
from mcp.server.transport_security import TransportSecuritySettings
from mcp_server.public_logic import inspect_inline
from mcp_server.visual_engine import inspect as inspect_visual, render as render_visual
from mcp_server.boardripper_bridge import measurement_link, read_bridge_selection
from mcp_server.boardripper_net_index import lookup_board_net
PUBLIC_APP = FastMCP(
    "Tro ly phan cung AI - public",
    stateless_http=True, json_response=True,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=["tro-ly-phan-cung-ai-mcp.onrender.com",
                       "tro-ly-phan-cung-ai-mcp.onrender.com:*",
                       "localhost:*", "127.0.0.1:*"],
        allowed_origins=["https://chatgpt.com", "https://mcptest.io",
                         "https://tro-ly-phan-cung-ai-mcp.onrender.com"],
    ),
    instructions=("Public read-only tools; no account required. "
                  "Boardview files are parsed in memory in a single request, not saved. "
                  "Never invent nets, pad coordinates or voltages. "
                  "For persistent authenticated Boardview tools connect /private/mcp.")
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


@PUBLIC_APP.tool()
def boardview_formats_visual() -> dict:
    """Supported parsers require installed Thermetery backend. Do not promise every TVW/FZ variant."""
    from pathlib import Path
    import os
    base = os.getenv("ARIES_BOARDVIEW_LIB", "/opt/thermetery-boardview")
    installed = Path(base, "src", "parsers", "boardview.py").is_file()
    return {
        "status": "OK" if installed else "ENGINE_NOT_INSTALLED",
        "formats_if_backend_installed": [".tvw", ".fz", ".cad", ".brd", ".brd2", ".bv"],
        "encrypted_fz": "unsupported without a separately authorized key; no public key upload",
        "max_binary_bytes": 4194304,
        "rendering": "component-center map, not board photograph or copper trace geometry",
        "file_transfer": "base64 tool argument only; ChatGPT attachments are not automatically forwarded",
    }

@PUBLIC_APP.tool()
def boardview_inspect_visual(filename: str, content_base64: str,
                             net: str = "", reference: str = "") -> dict:
    """Read TVW/FZ/GenCAD file bytes, or query the paired BoardRipper viewer.
    Paired mode: filename="aries-paired-board", content_base64=Aries Bridge session token
    (already Base64url); net or reference names the query. Do not paste the secret in replies.
    """
    if filename == "aries-paired-board":
        return lookup_board_net(content_base64, net=net, reference=reference)
    try:
        return inspect_visual(filename, content_base64, net=net, reference=reference)
    except Exception as exc:
        return {"status": "ERROR", "reason": type(exc).__name__ + ": " + str(exc)[:220]}

@PUBLIC_APP.tool()
def boardview_render_visual(filename: str, content_base64: str, net: str = "",
                            side: str = "TOP", size: int = 768):
    """Return actual rendered PNG based on verified component centers. NO physical copper traces."""
    try:
        png, metadata = render_visual(filename, content_base64, net=net, side=side, size=size)
        # FastMCP 1.x recognizes its Image return value and wraps as MCP image content.
        return Image(data=png, format="png")
    except Exception as exc:
        return {"status": "ERROR", "reason": type(exc).__name__ + ": " + str(exc)[:220]} 
        
@PUBLIC_APP.tool()
def boardripper_read_selected_pin(session_token: str) -> dict:
    """Read selected BoardRipper component, pin and net.
    When available, board is the active file identity for this session (even if
    no pin is selected); only a parser-provided revision label is reported. An
    optional measurement_link_base is bound to that board; append a URL-encoded
    net, or ref and pin together, to ask the local viewer to resolve the target.
    """
    return read_bridge_selection(session_token, consume=True)
@PUBLIC_APP.tool()
def boardripper_open_measurement_link(session_token: str, net: str = "",
                                      reference: str = "", pin: str = "") -> dict:
    """Open BoardRipper to locate and highlight an exact measurement net or component/pin.
    The local viewer verifies the board and target on tap. Link creation does not prove
    the target exists and does not send any board contents to the MCP server.
    """
    return measurement_link(session_token, net=net, reference=reference, pin=pin)

@PUBLIC_APP.tool()
def boardripper_query_board(session_token: str, net: str = "", reference: str = "",
                           pin: str = "") -> dict:
    """Query exact net/member pins already decoded by the paired BoardRipper browser.
    First click Đồng bộ net/chân in that viewer. If a suitable verified pad exists,
    return its original pin, side and a board-bound focus URL. No schematic inference.
    """
    return lookup_board_net(session_token, net=net, reference=reference, pin=pin)

# >>> ARIES BOARDVIEW v2.5 BEGIN (append once in public_server.py)
from pathlib import Path as _AriesPath
from mcp_server.boardview_handoff import stage_boardview as _aries_stage_boardview
_ARIES_PICKER_URI = "ui://aries/boardview-picker.html"

@PUBLIC_APP.resource(
    _ARIES_PICKER_URI,
    mime_type="text/html;profile=mcp-app",
)
def aries_boardview_picker_resource() -> str:
    """Inline MCP App for choosing a Boardview file in ChatGPT."""
    return _AriesPath(__file__).with_name("boardview_picker.html").read_text(encoding="utf-8")

@PUBLIC_APP.tool(
    meta={
        "ui": {
            "resourceUri": _ARIES_PICKER_URI
        },
        "openai/outputTemplate": _ARIES_PICKER_URI
    }
)
def boardview_choose_or_change() -> dict:
    """Show Boardview picker in ChatGPT when user asks to open, change or upload a Boardview.
    ChatGPT file library selection depends on client support. The viewer is BoardRipper Lite.
    """
    return {"status": "PICKER_READY",
            "instructions": "Use the attached MCP App to choose a TVW/FZ/CAD/BRD file. "
                            "The user must confirm temporary transfer before staging.",
            "fallback_url": "https://datvietstr-source.github.io/BoardRipper-aries-bridge/"}

@PUBLIC_APP.tool()
def boardview_stage_file(filename: str, content_base64: str, confirmed: bool = False) -> dict:
    """Internal UI handoff. Stage up to 3 MiB after user confirmation, return single-use BoardRipper link.
    Do not call without explicit user consent; never stage sensitive customer files without permission.
    """
    return _aries_stage_boardview(filename, content_base64, confirmed)
# <<< ARIES BOARDVIEW v2.5 END
