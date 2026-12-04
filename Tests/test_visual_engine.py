"""Unit tests for visual layout without pretending to test real TVW/FZ parser."""
import io
import unittest
from PIL import Image
from mcp_server.visual_engine import render_model, summarize

class Part:
    def __init__(self,x,y,side):
        self.x=x;self.y=y;self.layer=side

class TestModel:
    components={"PL1":Part(0,0,"TOP"),"PU1":Part(10,10,"TOP"),"R2":Part(4,5,"BOTTOM")}
    signals={"VCCGT":[("PL1","1"),("PU1","3"),("R2","1")]}
    def nets_for_component(self,ref):
        return [(n,p) for n,items in self.signals.items() for r,p in items if r==ref]

class TestVisual(unittest.TestCase):
    def test_png(self):
        png,meta=render_model(TestModel(),"VCCGT","TOP",512)
        self.assertEqual(Image.open(io.BytesIO(png)).size,(512,584))
        self.assertEqual(meta["highlighted_component_count"],2)
    def test_mirror(self):
        png,meta=render_model(TestModel(),"VCCGT","BOTTOM",512)
        self.assertTrue(meta["mirrored_bottom"])
    def test_unknown_net(self):
        with self.assertRaisesRegex(ValueError,"NET_NOT_FOUND"):
            render_model(TestModel(),"VCCGT_FAKE")
    def test_metadata(self):
        self.assertEqual(summarize(TestModel())["nets_count"],1)
if __name__=="__main__": unittest.main()
