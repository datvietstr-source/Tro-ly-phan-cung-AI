import unittest
from urllib.parse import parse_qs, urlsplit

from starlette.applications import Starlette
from starlette.routing import Route
from starlette.testclient import TestClient

from mcp_server import boardripper_bridge as bridge
from mcp_server.boardripper_net_index import bridge_publish_net_index, lookup_board_net

FINGER_A = 'a' * 64
FINGER_B = 'b' * 64
BOARD_A = {"id":"1:0","file_name":"test Synthetic TVW.tvw","revision":None,"fingerprint":FINGER_A}
BOARD_B = {**BOARD_A,"id":"2:0","fingerprint":FINGER_B}
ROWS = [
    ["SYS_PWROK","PCH","A5","TOP","pin",1],
    ["SYS_PWROK","NR152","2","TOP","resistor",4],
    ["SYS_PWROK","NR151","1","TOP","resistor",4],
    ["PCH_PWROK","NR149","2","TOP","resistor",4],
    ["SYS_PWROK","TP2","1","TOP","unaddressable",4],
]


class NetIndexTest(unittest.TestCase):
    def setUp(self):
        bridge._sessions.clear()
        bridge._rate.clear()
        self.c = TestClient(Starlette(routes=[
            Route('/session',bridge.bridge_create_session,methods=['POST']),
            Route('/selection',bridge.bridge_publish_selection,methods=['POST']),
            Route('/net-index',bridge_publish_net_index,methods=['POST']),
        ]),headers={"Origin":next(iter(bridge._ALLOWED_ORIGINS))})
        s=self.c.post('/session').json()
        self.assertTrue(s['net_index'])
        self.token=s['session_token']
        self.assertEqual(self.select(BOARD_A).status_code,200)

    def select(self,board):
        return self.c.post('/selection',json={"session_token":self.token,"board":board,"selection":None})

    def index(self,rows=ROWS,fingerprint=FINGER_A,**kwargs):
        return self.c.post('/net-index',json={"session_token":self.token,"board_fingerprint":fingerprint,"rows":rows},**kwargs)

    def test_probe_returns_verified_exact_link_even_with_no_selected_pin(self):
        self.assertEqual(self.index().status_code,200)
        r=lookup_board_net(self.token,net="sys_pwrok")
        self.assertEqual(r['status'],'OK')
        self.assertEqual(r['recommended_pad'],{'reference':'NR151','pin':'1','side':'TOP','net':'SYS_PWROK','kind':'resistor'})
        args=parse_qs(urlsplit(r['url']).fragment)
        self.assertEqual((args['ref'],args['pin'],args['board_sig']),(['NR151'],['1'],[FINGER_A]))
        self.assertNotIn(self.token,r['url'])
        self.assertTrue(bridge.read_bridge_selection(self.token)['net_index_ready'])

    def test_index_scope_requires_session_and_is_dropped_on_switch(self):
        self.assertEqual(self.index().status_code,200)
        self.assertEqual(lookup_board_net('x'*43,net="SYS_PWROK")['reason'],'SESSION_EXPIRED_OR_NOT_FOUND')
        self.select(BOARD_B)
        self.assertEqual(self.index().status_code,409)
        self.assertEqual(lookup_board_net(self.token,net="SYS_PWROK")['reason'],'NET_INDEX_NOT_SYNCED')

    def test_same_board_pin_event_does_not_clear_index(self):
        self.index()
        self.select(BOARD_A)
        self.assertEqual(lookup_board_net(self.token,net="PCH_PWROK")['recommended_pad']['pin'],'2')
        self.index(rows=[])
        self.assertEqual(lookup_board_net(self.token,net="SYS_PWROK")['reason'],'NET_INDEX_NOT_SYNCED')

    def test_rejects_bad_origin_bad_rows_and_unaddressable_point(self):
        self.assertEqual(self.index(headers={'Origin':'https://example.com'}).status_code,403)
        self.assertEqual(self.index(rows=[['x','p','1',[],'pin',0]]).status_code,400)
        self.assertEqual(self.index(rows=[['x','p','1','TOP','pin',True]]).status_code,400)
        self.index()
        rc=lookup_board_net(self.token,reference='TP2',pin='1')
        self.assertIsNone(rc['recommended_pad'])
        self.assertIsNone(rc['url'])
        self.assertEqual(lookup_board_net(self.token,net='SYS_PWR')['status'],'NET_NOT_FOUND')


if __name__ == '__main__':
    unittest.main()
