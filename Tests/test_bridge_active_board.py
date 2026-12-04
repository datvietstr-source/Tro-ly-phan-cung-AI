import unittest

from starlette.applications import Starlette
from starlette.routing import Route
from starlette.testclient import TestClient

from mcp_server import boardripper_bridge as bridge


ORIGIN = next(iter(bridge._ALLOWED_ORIGINS))
PIN = {"component": "U12", "pin": "D5", "net": "VCCGT", "side": "BOTTOM",
       "source": "boardripper-lite-user-selection"}
A = {"id": "1:2", "file_name": "bo-A.tvw", "revision": "rev 2"}
B = {"id": "2:0", "file_name": "bo-B.fz", "revision": None}


class BridgeBoardTest(unittest.TestCase):
    def setUp(self):
        bridge._sessions.clear()
        bridge._rate.clear()
        self.client = TestClient(Starlette(routes=[
            Route("/session", bridge.bridge_create_session, methods=["POST"]),
            Route("/selection", bridge.bridge_publish_selection, methods=["POST"]),
        ]), headers={"Origin": ORIGIN})
        session = self.client.post("/session").json()
        self.assertTrue(session["board_context"])
        self.token = session["session_token"]

    def publish(self, **payload):
        return self.client.post("/selection", json={"session_token": self.token, **payload})

    def read(self):
        return bridge.read_bridge_selection(self.token)

    def test_switch_clears_unread_pin(self):
        self.assertEqual(self.publish(board=A, selection=PIN).status_code, 200)
        self.assertEqual(self.publish(board=B, selection=None).status_code, 200)
        self.assertEqual(self.read(), {"status": "WAITING_FOR_SELECTION", "board": B})
        new_pin = {**PIN, "component": "PL300", "pin": "1", "net": "VCCIO"}
        self.assertEqual(self.publish(board=B, selection=new_pin).status_code, 200)
        result = self.read()
        self.assertEqual(result["board"], B)
        self.assertEqual(result["selection"]["net"], "VCCIO")
        self.assertEqual(self.read(), {"status": "WAITING_FOR_SELECTION", "board": B})

    def test_preserves_alphanumeric_pin_and_parser_revision(self):
        self.publish(board=A, selection=PIN)
        record = self.read()
        self.assertEqual(record["selection"]["pin"], "D5")
        self.assertEqual(record["board"], A)

    def test_close_all_clears_context(self):
        self.publish(board=A, selection=PIN)
        self.publish(board=None, selection=None)
        self.assertEqual(self.read(), {"status": "WAITING_FOR_SELECTION", "board": None})

    def test_previous_viewer_without_board_still_reads(self):
        self.assertEqual(self.publish(selection=PIN).status_code, 200)
        result = self.read()
        self.assertEqual(result["selection"]["component"], PIN["component"])
        self.assertNotIn("board", result)

    def test_rejects_pin_without_board_and_keeps_good_context(self):
        self.publish(board=A, selection=PIN)
        self.assertEqual(self.publish(board=None, selection=PIN).status_code, 400)
        self.assertEqual(self.publish(selection=PIN).status_code, 400)
        self.assertEqual(self.read()["board"], A)


if __name__ == "__main__":
    unittest.main()
