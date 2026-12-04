---
name: aries-boardview
description: Read accessible motherboard boardview data, including text-based GenCAD CAD, to identify components, pins, nets, board side and positions; relate these to the current schematic without inventing missing data.
---

# Boardview handling
First identify the **actual file format**, not merely its extension. Boardview `.cad`, `.brd`,
`.fz`, `.bdv`, etc. may refer to different encodings. Do not claim universal support.
For text GenCAD (`$HEADER`, `GENCAD`, `$COMPONENTS`, `$SHAPES`, `$SIGNALS`):
- Read component `COMPONENT`, `PLACE`, `LAYER`, `ROTATION`, `SHAPE`.
- Read footprint pins from `$SHAPES`, and pin-to-net connections only from
  `$SIGNALS` `SIGNAL <net>` / `NODE <ref> <pin>`.
- Keep units and coordinates as found; never label them mm without verifying `UNITS`.
- A pad exists even if no `NODE` is given: call its net **not verified**.
- Confirm `TOP/BOTTOM`; do not mirror or rotate pad coordinates without correct geometry.
- If a parser/runtime is actually available, it may be used. Otherwise request a compatible
  export (CSV/JSON/plain GenCAD) or clear boardviewer screenshot.
- For encrypted/binary `.fz` or incompatible `.brd`, state **UNSUPPORTED FORMAT** until decoded;
  do not fabricate refs or pretend a parser was run.

# Repair integration
A valid output includes component reference, footprint/pin, actual net, board side,
X/Y source coordinates, other *verified* points on the same net, and confidence.
Prefer a safe, accessible capacitor/coil/test pad over tiny IC legs **only when the same net is verified**.
Do not confuse a generic reference schematic with current boardview evidence.


## Bundled GenCAD text converter (read-only)

For **ASCII GenCAD 1.x** files with a verified `$HEADER` and `GENCAD 1.x` marker,
a stdlib Python helper is bundled at `./tools/boardview_gencad_reader.py`.
If a Python execution environment with access to the user's boardview file is
actually available, run ONE of:

```bash
python tools/boardview_gencad_reader.py board.cad --summary
python tools/boardview_gencad_reader.py board.cad --component U2601
python tools/boardview_gencad_reader.py board.cad --net NCT7718_DXP
python tools/boardview_gencad_reader.py board.cad --export board.json
```

The helper reads only; it does not modify the input boardview.
It parses COMPONENT, PLACE, LAYER, ROTATION, SHAPE and SIGNAL/NODE.
It does **not** infer unconnected pins, transform footprint pad coordinates,
normalize file units, or prove physical measurement accessibility.

**Tool-access gate:** Merely bundling this Python file inside a skills-only
plugin does NOT register a callable ChatGPT tool, enable Python execution,
or grant access to user-uploaded boardview bytes. Check actual runtime
permissions before saying the helper ran. If execution is unavailable, ask
for a CSV/JSON export created using the included offline instructions.
Local MCP server is included in `mcp_server/server.py` and declared in root `mcp.json`. Use its `boardview_load_base64` or `boardview_load_local` only when the MCP is actually connected. Chat attachments are not automatically transferred into MCP tools. The local stdio configuration requires a desktop/local execution environment and appropriate permissions. Other formats including FZ and binary BRD are unsupported.

**Formats:** `.cad` text GenCAD is supported by this helper. `.brd`, `.fz`,
and other binary/encrypted variants are NOT supported by this helper;
do not classify them as supported merely by filename. A compatible
external parser / permitted export is required. Never claim a decoded
netlist unless produced by actually decoding the current file.


## Optional visual engine (v1.6)
When deployed with Thermetery backend, `boardview_formats_visual`, `boardview_inspect_visual`,
and `boardview_render_visual` become available for supported TVW/FZ/GenCAD variants.
Use `skills/boardview-visual-analysis/SKILL.md`. The original GenCAD helper remains separate.
Do not conclude TVW/FZ work from extension alone; verify by parsing a real file.
Tool output is a component-center coordinate map, not an exact pad trace diagram.
