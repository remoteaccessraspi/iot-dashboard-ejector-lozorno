import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _text(path):

    return (ROOT / path).read_text(encoding="utf-8")


class DeadCodeTests(unittest.TestCase):

    def test_startup_comment_sends_a_pending_stop(self):

        text = _text("iot_core/devices/invt_gd20.py")

        self.assertNotIn("existujúci gd20_run neposiela", text)
        self.assertIn("Čakajúci STOP áno", text)

    def test_unread_position_percent_is_gone(self):

        text = _text("iot_core/devices/em2rs_556.py")

        self.assertNotIn("_actual_position_pct", text)

    def test_loop_modules_share_the_modbus_call(self):

        for path in (
            "iot_core/devices/ck_3083es_8ch.py",
            "iot_core/devices/ck_7082e_8ch.py",
        ):
            text = _text(path)
            self.assertNotIn("def _call_with_fallback", text)
            self.assertIn("from iot_core.modbus.compat import call_with_fallback", text)


if __name__ == "__main__":
    unittest.main()
