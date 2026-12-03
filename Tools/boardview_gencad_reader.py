#!/usr/bin/env python3
"""Read-only GenCAD 1.x Boardview explorer. Python 3.9+, standard library only.
Does not modify source files. Not a universal BRD/FZ decoder.
"""
import argparse
import json
import re
from pathlib import Path

MAX_BYTES = 100 * 1024 * 1024
SECTION = re.compile(r"^\$([A-Za-z][A-Za-z0-9_]*)\s*$")
COMP = re.compile(r"^COMPONENT\s+(.+?)\s*$")
SHAPE = re.compile(r"^SHAPE\s+(.+?)(?:\s+[-+\d.]+\s+[-+\d.]+)?\s*$")
NODE = re.compile(r"^NODE\s+(\S+)\s+(\S+)")
SIGNAL = re.compile(r"^SIGNAL\s+(.+?)\s*$")

def tokenize_value(s):
    s=s.strip()
    if len(s)>1 and s[0]=='"' and s[-1]=='"':
        return s[1:-1]
    return s

def parse(path):
    path=Path(path)
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("File >100 MB; refusing")
    raw=path.read_bytes()
    if b'\x00' in raw[:4096]:
        raise ValueError("Binary/encoded data; not plain GenCAD. UNSUPPORTED FORMAT")
    data=raw.decode("utf-8-sig", errors="replace")
    if not (re.search(r"(?m)^\$HEADER\s*$",data) and
            re.search(r"(?m)^GENCAD\s+1\.",data)):
        raise ValueError("Not a verified GenCAD 1.x text header. UNSUPPORTED FORMAT")
    comps={}
    nets={}
    section=None
    cur_comp=None
    cur_net=None
    units=None
    for line in data.splitlines():
        line=line.strip()
        if not line:
            continue
        sm=SECTION.fullmatch(line)
        if sm:
            section=sm.group(1).upper()
            cur_comp=None
            cur_net=None
            continue
        if section=="HEADER" and line.startswith("UNITS "):
            units=line[6:].strip()
        elif section=="COMPONENTS":
            cm=COMP.match(line)
            if cm:
                cur_comp=tokenize_value(cm.group(1))
                comps.setdefault(cur_comp,{"reference":cur_comp,"x":None,"y":None,
                                           "side":None,"rotation":None,"shape":None,
                                           "pins":{}})
                continue
            if cur_comp:
                c=comps[cur_comp]
                spl=line.split()
                if spl[0]=="PLACE" and len(spl)>=3:
                    try: c["x"],c["y"]=float(spl[1]),float(spl[2])
                    except ValueError: pass
                elif spl[0]=="LAYER" and len(spl)>=2: c["side"]=spl[1]
                elif spl[0]=="ROTATION" and len(spl)>=2:
                    try: c["rotation"]=float(spl[1])
                    except ValueError: pass
                elif spl[0]=="SHAPE" and len(spl)>=2: c["shape"]=spl[1]
        elif section=="SIGNALS":
            nm=SIGNAL.match(line)
            if nm:
                cur_net=tokenize_value(nm.group(1))
                nets.setdefault(cur_net,[])
                continue
            if cur_net is not None:
                nd=NODE.match(line)
                if nd:
                    ref,pin=nd.groups()
                    connection={"reference":ref,"pin":pin}
                    nets[cur_net].append(connection)
                    if ref in comps:
                        c=comps[ref]
                        c["pins"].setdefault(pin,[]).append(cur_net)
    # GenCAD may declare SIGNALS before COMPONENTS; attach in a second pass.
    for net,nodes in nets.items():
        for nd in nodes:
            c=comps.get(nd["reference"])
            if c:
                l=c["pins"].setdefault(nd["pin"],[])
                if net not in l:l.append(net)
    return {"format":"GenCAD 1.x text", "source":path.name,"units_raw":units,
            "components":comps,"nets":nets,
            "warnings":["Pin list contains only SIGNAL/NODE declarations; missing net ≠ NC.",
                        "X/Y are source units, not verified mm or absolute pad positions."]}

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("boardview")
    g=a.add_mutually_exclusive_group(required=True)
    g.add_argument("--summary", action="store_true")
    g.add_argument("--component",help="Component reference, e.g. U2601")
    g.add_argument("--net",help="Exact signal name, e.g. 1V_VCCGT")
    g.add_argument("--export",metavar="FILE.json",help="Write component/net database to JSON")
    args=a.parse_args()
    try:
        out=parse(args.boardview)
        if args.summary:
            result={"format":out["format"],"source":out["source"],
                    "components_count":len(out["components"]),"net_count":len(out["nets"]),
                    "units_raw":out["units_raw"],"warnings":out["warnings"]}
        elif args.component:
            result=out["components"].get(args.component)
            if result is None:result={"error":"COMPONENT NOT FOUND"}
        elif args.net:
            result={"net":args.net,"nodes":out["nets"].get(args.net,[])}
            if args.net not in out["nets"]:result["error"]="NET NOT FOUND"
        else:
            Path(args.export).write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf-8")
            result={"exported":args.export,"components_count":len(out["components"]),
                    "net_count":len(out["nets"])}
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (OSError,ValueError) as exc:
        print(json.dumps({"status":"UNSUPPORTED FORMAT / ERROR","reason":str(exc)},ensure_ascii=False))
        raise SystemExit(2)

if __name__=="__main__":
    main()
