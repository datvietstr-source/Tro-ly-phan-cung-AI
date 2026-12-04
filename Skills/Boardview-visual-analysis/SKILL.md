---
name: boardview-visual-analysis
description: Verify and visualize PCB Boardview TVW, FZ, GenCAD when a live compatible parser and renderer are available; never invent component positions or copper traces.
---

# Boardview visualization
1. Identify physical file encoding through an actual parser, not by extension alone. TVW variants differ; FZ may be encrypted and require an authorized decryption key.
2. Use `boardview_formats_visual` to check live backend presence before promising TVW/FZ support.
3. Only call `boardview_inspect_visual` or `boardview_render_visual` if the MCP client actually provides the file bytes as base64. **ChatGPT file attachments are not automatically passed to MCP tools.** If unavailable, ask for an upload using a separately verified browser upload path, or an export/screenshot.
4. Parse the CURRENT motherboard only. Never reuse coordinates or nets from another motherboard.
5. On a net request (e.g. VCCGT), first verify that the exact net exists in `signals`. List all confirmed (ref, pin) connections and mark missing data as unknown.
6. `boardview_render_visual` renders COMPONENT CENTERS for the chosen TOP/BOTTOM side. This is a spatial map from the parsed source, **not** a photograph, footprint-accurate pad map, or authoritative copper-trace geometry. Bottom mirror is for physical side viewing.
7. Do not equate component on the VCCGT net with its role as PWM controller / high-side MOSFET / low-side MOSFET / inductor without schematic circuit verification.
8. Never claim a successful render, pin trace, path or voltage without receiving the actual parser output.
9. Respect read-only policy, confidentiality, and size limits. Never ask users to upload protected designs publicly without consent.
10. In repair mode still direct ONE safe multimeter measurement then STOP.

# Limitations
- FZ encryption keys are not handled by the public anonymous tool. Never request a secret key in public chat.
- No persistent Boardview storage, no universal parser coverage, no automatic upload of ChatGPT attachments.
- Downstream LGPL parser is an optional external library, not silently bundled as the plugin's own source.
