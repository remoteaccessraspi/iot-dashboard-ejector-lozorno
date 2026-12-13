import importlib.util
import unittest
from pathlib import Path

_path = Path(__file__).resolve().parents[1] / "scripts" / "hmi_port80_redirect.py"
_spec = importlib.util.spec_from_file_location("hmi_port80_redirect", _path)
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)
redirect_location = _module.redirect_location


class RedirectLocationTests(unittest.TestCase):

    def test_same_host_moves_to_port_8000(self):

        self.assertEqual(
            redirect_location("100.126.38.37", "/gd20"),
            "http://100.126.38.37:8000/gd20",
        )

    def test_query_stays_on_the_same_host(self):

        self.assertEqual(
            redirect_location("192.168.0.23:80", "/?x=1"),
            "http://192.168.0.23:8000/?x=1",
        )

    def test_a_strange_host_does_not_leave_the_pi(self):

        self.assertEqual(
            redirect_location("evil.example/oops", "/"),
            "http://127.0.0.1:8000/",
        )


if __name__ == "__main__":
    unittest.main()
