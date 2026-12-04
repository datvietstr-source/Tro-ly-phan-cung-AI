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

    def test_link_from_paired_board_without_selected_pin(self):
        from urllib.parse import parse_qs, urlsplit

        signature = "b" * 64
        special_board = {**B, "file_name": "Bo thử & #1.fz", "fingerprint": signature}
        self.assertEqual(self.publish(board=special_board, selection=None).status_code, 200)
        read = self.read()
        self.assertEqual(read["status"], "WAITING_FOR_SELECTION")
        self.assertTrue(read["measurement_link_base"])
        result = bridge.measurement_link(self.token, "PCH_PWROK", "U12", "D5")
        self.assertEqual(result["status"], "OPEN_TO_VERIFY")
        self.assertNotIn(self.token, result["url"])
        url = urlsplit(result["url"])
        self.assertEqual(url.hostname, "datvietstr-source.github.io")
        self.assertEqual(url.query, "")
        self.assertEqual(parse_qs(url.fragment), {
            "aries_measure": ["1"], "board_sig": [signature], "board_file": ["Bo thử & #1.fz"],
            "net": ["PCH_PWROK"], "ref": ["U12"], "pin": ["D5"],
        })

    def test_link_changes_binding_with_the_board(self):
        self.publish(board={**A, "fingerprint": "a" * 64}, selection=PIN)
        self.publish(board={**B, "fingerprint": "b" * 64}, selection=None)
        result = bridge.measurement_link(self.token, "PCH_PWROK")
        self.assertIn("b" * 64, result["url"])
        self.assertNotIn("a" * 64, result["url"])
        self.assertEqual(self.read()["status"], "WAITING_FOR_SELECTION")

    def test_missing_fingerprint_half_pin_and_invalid_signature_fail(self):
        self.publish(board=A, selection=None)
        self.assertEqual(bridge.measurement_link(self.token, "PCH_PWROK")["reason"], "NO_VERIFIED_BOARD_CONTEXT")
        self.assertEqual(bridge.measurement_link(self.token, reference="U12")["reason"], "EXPECTED_NET_OR_REFERENCE_AND_PIN")
        self.assertEqual(self.publish(board={**A, "fingerprint": "not-a-digest"}, selection=None).status_code, 400)


if __name__ == "__main__":
    unittest.main()
