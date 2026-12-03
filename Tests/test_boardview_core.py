import base64
import importlib.util
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

# Stub only registration; no MCP protocol networking is claimed here.
mcp = types.ModuleType("mcp")
smod = types.ModuleType("mcp.server")
fast = types.ModuleType("mcp.server.fastmcp")
class FakeFastMCP:
    def __init__(self,*args,**kwargs): self.tools={}
    def tool(self):
        def decorate(fn): self.tools[fn.__name__]=fn; return fn
        return decorate
    def run(self,**kwargs): raise RuntimeError("not part of these tests")
fast.FastMCP=FakeFastMCP
sys.modules.update({"mcp":mcp,"mcp.server":smod,"mcp.server.fastmcp":fast})
server=Path(__file__).resolve().parents[1]/"mcp_server"/"server.py"
spec=importlib.util.spec_from_file_location("aries_boardview_mcp",str(server))
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

DEMO=b"""$HEADER
GENCAD 1.4
UNITS USER 1000
$ENDHEADER
$COMPONENTS
COMPONENT R817
PLACE 3623.000 3275.000
LAYER TOP
ROTATION 270.00
SHAPE ABC 0 0
COMPONENT U2601
PLACE 5314.910 3952.050
LAYER BOTTOM
ROTATION 225.00
SHAPE MSOP8-1H44 0 0
$ENDCOMPONENTS
$SIGNALS
SIGNAL NCT7718_DXP
NODE U2601 2
NODE R817 2
SIGNAL GND
NODE U2601 5
$ENDSIGNALS
"""

class TestBoardview(unittest.TestCase):
    def setUp(self):
        module.BOARDS.clear()
        self.loaded=module.boardview_load_base64("demo.cad",base64.b64encode(DEMO).decode())
        self.assertEqual(self.loaded["status"],"OK")
        self.board_id=self.loaded["board_id"]
    def test_summary(self):
        s=module.boardview_summary(self.board_id)
        self.assertEqual((s["components_count"],s["net_count"]),(2,2))
        self.assertEqual(s["units_raw"],"USER 1000")
    def test_component(self):
        c=module.boardview_find_component(self.board_id,"U2601")["component"]
        self.assertEqual(c["side"],"BOTTOM")
        self.assertEqual(c["shape"],"MSOP8-1H44")
    def test_pin(self):
        self.assertEqual(module.boardview_find_pin(self.board_id,"U2601","2")["nets"],["NCT7718_DXP"])
        self.assertEqual(module.boardview_find_pin(self.board_id,"U2601","1")["status"],"NET_UNKNOWN")
    def test_net(self):
        x=module.boardview_trace_net(self.board_id,"NCT7718_DXP",limit=1)
        self.assertEqual(x["total_nodes"],2)
        self.assertTrue(x["has_more"])
    def test_find(self):
        self.assertEqual(module.boardview_search(self.board_id,"2601")["matches"],["U2601"])
    def test_invalid(self):
        r=module.boardview_load_base64("binary.fz",base64.b64encode(b"\x00ABC\x00").decode())
        self.assertEqual(r["status"],"UNSUPPORTED_FORMAT")
        self.assertEqual(module.boardview_load_base64("x.cad","invalid@@@")["reason"],"INVALID_BASE64")
    def test_local_folder_guard(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t)/"board.cad").write_bytes(DEMO)
            old=os.environ.get("ARIES_BOARDVIEW_DIR")
            os.environ["ARIES_BOARDVIEW_DIR"]=t
            try:
                self.assertEqual(module.boardview_load_local("board.cad")["status"],"OK")
                self.assertEqual(module.boardview_load_local("../escape.cad")["reason"],"INVALID_PATH")
            finally:
                if old is None: os.environ.pop("ARIES_BOARDVIEW_DIR",None)
                else: os.environ["ARIES_BOARDVIEW_DIR"]=old
    def test_unload(self):
        self.assertTrue(module.boardview_unload(self.board_id)["unloaded"])
        self.assertEqual(module.boardview_summary(self.board_id)["status"],"ERROR")

if __name__=="__main__":
    unittest.main()
