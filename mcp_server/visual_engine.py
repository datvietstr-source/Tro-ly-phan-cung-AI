"""Visual boardview adapter for Thermetery (LGPL external library).
Only uses verified model.components, model.signals coordinates; does not invent copper traces.
Untrusted files are bounded. No long-lived persistence; temp file is unlinked.
"""
from __future__ import annotations
import base64
import binascii
import io
import math
import os
import sys
import tempfile
from pathlib import Path
from collections import defaultdict

MAX_BYTES = 4 * 1024 * 1024
MAX_IMG = 1024
ALLOWED = {".tvw", ".fz", ".cad", ".brd", ".brd2", ".bv"}
UPSTREAM = os.getenv("ARIES_BOARDVIEW_LIB", "/opt/thermetery-boardview")
if UPSTREAM not in sys.path and Path(UPSTREAM, "src", "parsers", "boardview.py").is_file():
    sys.path.insert(0, UPSTREAM)

def _decode(filename, data64):
    suffix=Path(str(filename or "")).suffix.lower()
    if suffix not in ALLOWED: raise ValueError("UNSUPPORTED_EXTENSION")
    if not isinstance(data64,str) or len(data64)>MAX_BYTES*4//3+20:
        raise ValueError("FILE_TOO_LARGE")
    try: data=base64.b64decode(data64,validate=True)
    except (ValueError,binascii.Error): raise ValueError("INVALID_BASE64")
    if not data or len(data)>MAX_BYTES: raise ValueError("FILE_TOO_LARGE_OR_EMPTY")
    return suffix,data

def _parse(suffix,content):
    try: from src.parsers.boardview import parse
    except ImportError as e:
        raise RuntimeError("THERMETERY_ENGINE_NOT_INSTALLED: "+str(e)) from e
    fd, path=tempfile.mkstemp(prefix="aries_board_",suffix=suffix)
    try:
        with os.fdopen(fd,"wb") as f:f.write(content)
        # No publicly accepted encryption keys. RC6 FZ requiring a private key fails closed.
        model=parse(path)
        if not isinstance(getattr(model,"components",None),dict) or not isinstance(getattr(model,"signals",None),dict):
            raise ValueError("INVALID_PARSER_RESULT")
        return model
    finally:
        try: os.unlink(path)
        except OSError:pass

def _side(value):
    s=str(value or "UNKNOWN").upper()
    if "TOP" in s or s=="T":return "TOP"
    if "BOTTOM" in s or s=="B":return "BOTTOM"
    return s

def summarize(model):
    sides=defaultdict(int)
    for c in model.components.values():sides[_side(getattr(c,"layer",None))]+=1
    return {"components_count":len(model.components),"nets_count":len(model.signals),
            "component_sides":dict(sides),
            "coordinate_units":"native boardview units, not guaranteed mm",
            "render_type":"component-center location map; not a PCB photograph or copper trace map"}

def inspect(filename, data64, net="", reference="", limit=80):
    suffix,data=_decode(filename,data64)
    model=_parse(suffix,data)
    base={"status":"OK","format":suffix.lstrip("."),"source":"decoded current file",
          **summarize(model),"data_retention":"request-only; no persistent file"}
    limit=max(1,min(int(limit),200))
    if reference:
        c=model.components.get(reference)
        if c is None:return {**base,"status":"COMPONENT_NOT_FOUND","reference":reference}
        return {**base,"component":{"ref":reference,"x":c.x,"y":c.y,"side":_side(c.layer),
                "rotation":getattr(c,"rotation",None)},
                "pin_nets":[{"net":n,"pin":p} for n,p in model.nets_for_component(reference)][:limit]}
    if net:
        if net not in model.signals:
            return {**base,"status":"NET_NOT_FOUND","net":net}
        nodes=model.signals[net]
        rows=[]
        for ref,pin in nodes[:limit]:
            c=model.components.get(ref)
            rows.append({"reference":ref,"pin":pin,
                         "component_center_x":getattr(c,"x",None),
                         "component_center_y":getattr(c,"y",None),
                         "side":_side(c.layer) if c else "UNKNOWN"})
        return {**base,"net":net,"node_count":len(nodes),"nodes":rows,
                "truncated":len(nodes)>limit,
                "warning":"node positions are component centers, NOT exact pad coordinates"}
    return base

def render_model(model, net="", side="TOP", size=896):
    from PIL import Image, ImageDraw, ImageFont
    size=max(320,min(MAX_IMG,int(size)))
    side=_side(side)
    if side not in {"TOP","BOTTOM"}:raise ValueError("SIDE_MUST_BE_TOP_OR_BOTTOM")
    if net and net not in model.signals:raise ValueError("NET_NOT_FOUND")
    objs=[]
    for ref,c in model.components.items():
        if _side(getattr(c,"layer",None))!=side:continue
        try:x,y=float(c.x),float(c.y)
        except (ValueError,TypeError):continue
        if math.isfinite(x) and math.isfinite(y):objs.append((ref,x,y))
    if not objs:raise ValueError("NO_COMPONENT_COORDINATES_FOR_SIDE")
    # Every reported point is the reference component CENTER. BOTTOM is mirrored for physical viewing.
    xs=[v[1] for v in objs];ys=[v[2] for v in objs]
    xmin,xmax=min(xs),max(xs);ymin,ymax=min(ys),max(ys)
    margin=max(32,size//14); usable=size-2*margin
    span=max(xmax-xmin,ymax-ymin,1e-9);scale=usable/span
    dx=(size-(xmax-xmin)*scale)/2;dy=(size-(ymax-ymin)*scale)/2
    def project(x,y):
        px=dx+(x-xmin)*scale
        py=size-(dy+(y-ymin)*scale)
        if side=="BOTTOM":px=size-px
        return int(round(px)),int(round(py))
    im=Image.new("RGB",(size,size+72),(11,23,39))
    d=ImageDraw.Draw(im)
    d.rectangle((0,0,size-1,size-1),outline=(46,87,118),width=2)
    hit={str(ref) for ref,_ in model.signals.get(net,[])}
    coords={ref:(x,y) for ref,x,y in objs}
    for ref,x,y in objs:
        px,py=project(x,y)
        d.ellipse((px-1,py-1,px+1,py+1),fill=(83,115,143))
    hits=[(ref,coords[ref]) for ref in hit if ref in coords]
    for ref,(x,y) in hits:
        px,py=project(x,y)
        d.ellipse((px-6,py-6,px+6,py+6),fill=(255,210,45),outline=(255,255,240),width=2)
        d.text((px+8,py-7),ref[:24],fill=(255,245,180))
    title=f"BOARDVIEW COMPONENT-CENTER MAP | {side}"
    d.text((12,size+8),title,fill=(232,241,250))
    d.text((12,size+29),("Net: "+net[:65] if net else "All components; no net selected"),fill=(255,224,96))
    d.text((12,size+49),"Not PCB photo | no copper-trace claims | raw units",fill=(160,190,210))
    b=io.BytesIO()
    im.save(b,"PNG",optimize=True)
    return b.getvalue(),{"side":side,"components_on_side":len(objs),
            "net":net,"highlighted_component_count":len(hits),
            "mirrored_bottom":side=="BOTTOM",
            "warning":"Highlighted dots are COMPONENT CENTERS; pin pads and copper traces are not drawn."}

def render(filename,data64,net="",side="TOP",size=896):
    suffix,data=_decode(filename,data64)
    model=_parse(suffix,data)
    png,info=render_model(model,net=net,side=side,size=size)
    return png,{"status":"OK","format":suffix.lstrip("."),**summarize(model),**info,
                "data_retention":"request-only; no persistent file"}
