import base64
import os
import unittest

from mcp_server.public_logic import inspect_inline

SAMPLE = b"""$HEADER
GENCAD 1.4
UNITS INCH
$ENDHEADER
$COMPONENTS
COMPONENT U1
PLACE 12.5 17.5
LAYER TOP
ROTATION 90
SHAPE SOIC8
COMPONENT R1
PLACE 1 2
LAYER BOTTOM
$ENDCOMPONENTS
$SIGNALS
SIGNAL NET_TEST
NODE U1 5
NODE R1 1
$ENDSIGNALS
"""
ENC = base64.b64encode(SAMPLE).decode()

class Tests(unittest.TestCase):
    def test_summary(self):
        x=inspect_inline('sample.cad',ENC)
        self.assertEqual(x['status'],'OK')
        self.assertEqual(x['components_count'],2)
        self.assertEqual(x['net_count'],1)
    def test_component(self):
        x=inspect_inline('sample.cad',ENC,'component','U1')
        self.assertEqual(x['component']['x'],12.5)
    def test_pin(self):
        x=inspect_inline('sample.cad',ENC,'pin','U1','5')
        self.assertEqual(x['nets'],['NET_TEST'])
    def test_unknown_pin(self):
        x=inspect_inline('sample.cad',ENC,'pin','U1','2')
        self.assertEqual(x['status'],'NET_UNKNOWN')
    def test_net(self):
        x=inspect_inline('sample.cad',ENC,'net',net='NET_TEST')
        self.assertEqual(x['total_nodes'],2)
    def test_bad_format(self):
        x=inspect_inline('foo.fz',base64.b64encode(b'\\x00\\x01').decode())
        self.assertEqual(x['status'],'UNSUPPORTED_FORMAT')
    def test_bad_base64(self):
        self.assertEqual(inspect_inline('x.cad','---')['reason'],'INVALID_BASE64')
    def test_oversize(self):
        self.assertEqual(inspect_inline('x.cad','Z' * 3000000)['reason'],'TOO_LARGE')
    def test_no_disk_retention(self):
        from unittest.mock import patch
        import mcp_server.public_logic as logic
        paths=[]
        real=logic.tempfile.mkstemp
        def mock(*args,**kwargs):
            fd,path=real(*args,**kwargs)
            paths.append(path)
            return fd,path
        with patch.object(logic.tempfile,'mkstemp', side_effect=mock):
            inspect_inline('sample.cad',ENC)
        self.assertTrue(paths)
        self.assertTrue(all(not os.path.exists(x) for x in paths))

if __name__=='__main__':
    unittest.main()
