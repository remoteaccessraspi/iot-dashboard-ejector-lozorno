import tempfile
import unittest
from pathlib import Path

from iot_core.setup import code_lookup
from iot_core.setup.keys import ROOT


class CodeLookupTests(unittest.TestCase):

    def setUp(self):

        self.root = Path(tempfile.mkdtemp())
        folder = self.root / "iot_core"
        folder.mkdir()
        (folder / "sample.py").write_text(
            "\n".join([
                "def condenser_high():",
                "    password = 'hunter2'",
                "    return 0x0010",
            ]),
            encoding="utf-8",
        )
        secret = self.root / "config"
        secret.mkdir()
        (secret / "secrets.yaml").write_text("openai:\n  api_key: sk-test\n", encoding="utf-8")
        devices = secret / "devices"
        devices.mkdir()
        (devices / "bus.yaml").write_text("slave_id: 31\naddress: 2\nname: t_cond_in\n", encoding="utf-8")

    def test_search_and_read_hide_secrets_and_register_addresses(self):

        found = code_lookup.search("condenser_high", self.root)
        text = code_lookup.read_file("iot_core/sample.py", 1, self.root)

        self.assertIn("iot_core/sample.py:1:", found)
        self.assertNotIn("sk-test", found)
        self.assertIn("password=[vynechané]", text)
        self.assertIn("register", text)
        self.assertNotIn("hunter2", text)
        self.assertNotIn("0x0010", text)

    def test_secrets_and_paths_outside_the_tree_are_refused(self):

        self.assertEqual(code_lookup.read_file("config/secrets.yaml", 1, self.root), "Tento súbor sa čítať nesmie.")
        self.assertEqual(code_lookup.read_file("../secrets.yaml", 1, self.root), "Tento súbor sa čítať nesmie.")
        self.assertEqual(code_lookup.read_file("/etc/passwd", 1, self.root), "Tento súbor sa čítať nesmie.")

    def test_read_hides_modbus_identity(self):

        text = code_lookup.read_file("config/devices/bus.yaml", 1, self.root)

        self.assertIn("slave_id: [vynechané]", text)
        self.assertIn("address: [vynechané]", text)
        self.assertIn("t_cond_in", text)
        self.assertNotIn("31", text)
        self.assertNotIn(": 2", text)

    def test_live_tree_can_find_the_condenser_stop(self):

        text = code_lookup.search("def condenser_high", ROOT)

        self.assertIn("iot_core/ready.py", text)

    def test_a_card_label_outranks_a_longer_name(self):

        text = code_lookup.search("INVT", ROOT)
        first = text.splitlines()[0]

        self.assertTrue(first.startswith("static/js/main.js:"))
        self.assertIn('["INVT"', first)
        self.assertNotIn("invt_gd20", first)
        line = int(first.split(":")[1])
        window = code_lookup.read_file("static/js/main.js", line, ROOT)
        self.assertIn("stable", window)
        self.assertIn("no", window)


if __name__ == "__main__":
    unittest.main()
