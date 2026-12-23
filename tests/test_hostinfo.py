import json
import tempfile
import unittest
from pathlib import Path

import yaml

from iot_core.hostinfo import (
    BOOT_RETRY_S,
    POLL_S,
    collect,
    refresh,
    ssh_connected,
    ssh_established,
    wait_seconds,
)

PI = {
    "model": "Raspberry Pi 4 Model B Rev 1.5",
    "revision": "c03115",
    "os": "Debian GNU/Linux 13 (trixie)",
    "kernel": "6.18.34+rpt-rpi-v8",
    "mem_mb": 3796,
}
APP = {"commit": "8615e8e", "describe": "v1.2.0-15-g8615e8e"}


def _status(**overrides):

    self_node = {
        "Online": True,
        "DNSName": "ejector-lozorno.tail98ab84.ts.net.",
        "TailscaleIPs": ["100.126.38.37", "fd7a:115c:a1e0::8934:2626"],
    }
    self_node.update(overrides)

    return json.dumps({"Self": self_node})


def _run(status=_status(), ip="100.126.38.37\n", fail=False):

    def run(args, timeout=5):

        if fail:
            return None, "Failed to connect to local Tailscale daemon; not running? dial unix tailscaled.sock: no such file"

        if args[-1:] == ["--json"] or (len(args) >= 2 and args[-2:] == ["status", "--json"]):
            return status, ""

        if args[-2:] == ["ip", "-4"]:
            return ip, ""

        return None, "unexpected " + " ".join(args)

    return run


class HostinfoTest(unittest.TestCase):

    def test_tailscale_address_and_dns(self):

        record = collect(Path("."), run=_run(), previous={}, pi=PI, app=APP)
        tailscale = record["tailscale"]

        self.assertEqual(tailscale["ipv4"], "100.126.38.37")
        self.assertEqual(tailscale["dns"], "ejector-lozorno.tail98ab84.ts.net")
        self.assertTrue(tailscale["online"])
        self.assertIsNone(tailscale["error"])

    def test_offline_keeps_last_address(self):

        previous = {
            "tailscale": {
                "ipv4": "100.126.38.37",
                "dns": "ejector-lozorno.tail98ab84.ts.net",
                "online": True,
                "error": None,
            }
        }
        record = collect(Path("."), run=_run(fail=True), previous=previous, pi=PI, app=APP)
        tailscale = record["tailscale"]

        self.assertEqual(tailscale["ipv4"], "100.126.38.37")
        self.assertEqual(tailscale["dns"], "ejector-lozorno.tail98ab84.ts.net")
        self.assertFalse(tailscale["online"])
        self.assertEqual(tailscale["error"], "tailscaled nebeží")

    def test_ip_command_wins_over_status(self):

        record = collect(
            Path("."),
            run=_run(ip="100.126.38.37\n"),
            previous={},
            pi=PI,
            app=APP,
        )

        self.assertEqual(record["tailscale"]["ipv4"], "100.126.38.37")

    def test_config_fingerprint_skips_secrets(self):

        root = Path(tempfile.mkdtemp())
        config = root / "config"
        (config / "devices").mkdir(parents=True)
        (config / "common.yaml").write_text("a: 1\n", encoding="utf-8")
        (config / "secrets.yaml").write_text("password: tajne\n", encoding="utf-8")
        (config / "devices" / "em2rs_556.yaml").write_text("b: 2\n", encoding="utf-8")

        record = collect(root, run=_run(), previous={}, pi=PI, app=APP)
        files = record["config"]["files"]

        self.assertIn("common.yaml", files)
        self.assertIn("devices/em2rs_556.yaml", files)
        self.assertNotIn("secrets.yaml", files)
        self.assertNotIn("tajne", yaml.safe_dump(record))

    def test_refresh_writes_once_until_change(self):

        root = Path(tempfile.mkdtemp())
        (root / "config").mkdir()
        (root / "config" / "common.yaml").write_text("a: 1\n", encoding="utf-8")
        first = refresh(root, run=_run())
        path = root / "var" / "info.yaml"
        written = path.read_text(encoding="utf-8")
        second = refresh(root, run=_run())

        self.assertEqual(first["tailscale"]["ipv4"], "100.126.38.37")
        self.assertEqual(path.read_text(encoding="utf-8"), written)
        self.assertEqual(second["updated_at"], first["updated_at"])

        changed = refresh(root, run=_run(fail=True))
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))

        self.assertFalse(changed["tailscale"]["online"])
        self.assertEqual(loaded["tailscale"]["ipv4"], "100.126.38.37")
        self.assertEqual(loaded["tailscale"]["error"], "tailscaled nebeží")

    def test_wait_retries_until_online(self):

        self.assertEqual(wait_seconds({"tailscale": {"online": False}}, 0, 10), BOOT_RETRY_S)
        self.assertEqual(wait_seconds({"tailscale": {"online": True}}, 0, 10), POLL_S)
        self.assertEqual(wait_seconds({"tailscale": {"online": False}}, 0, 120), POLL_S)

    def test_ssh_session_is_an_established_port_22_line(self):

        self.assertFalse(ssh_established(""))
        self.assertFalse(ssh_established("\n"))
        self.assertTrue(ssh_established("0 0 100.126.38.37:22 100.85.194.57:50000\n"))
        self.assertFalse(ssh_connected(run=lambda args, timeout=1: (None, "ss missing")))
        self.assertTrue(ssh_connected(run=lambda args, timeout=1: ("0 0 10.0.0.1:22 10.0.0.2:9\n", "")))


if __name__ == "__main__":
    unittest.main()


class CpuStatsTest(unittest.TestCase):

    def setUp(self):

        from iot_core import hostinfo

        self.hostinfo = hostinfo
        hostinfo._cpu_last.update({"at": 0.0, "total": 0, "idle": 0, "temp": None, "load": None})

    def test_load_from_two_readings(self):

        first = self.hostinfo.cpu_stats(now=10.0, stat_text="cpu  100 0 100 800 0 0 0 0\n", temp=48.0)
        second = self.hostinfo.cpu_stats(now=12.0, stat_text="cpu  200 0 200 1600 0 0 0 0\n", temp=49.5)

        self.assertIsNone(first["cpu_load_pct"])
        self.assertEqual(second["cpu_load_pct"], 20.0)
        self.assertEqual(second["cpu_temp_c"], 49.5)

    def test_quick_second_read_reuses_result(self):

        self.hostinfo.cpu_stats(now=10.0, stat_text="cpu  100 0 100 800 0 0 0 0\n", temp=48.0)
        again = self.hostinfo.cpu_stats(now=10.2, stat_text="cpu  900 0 900 800 0 0 0 0\n", temp=60.0)

        self.assertEqual(again["cpu_temp_c"], 48.0)

    def test_bad_input_gives_none(self):

        result = self.hostinfo.cpu_stats(now=10.0, stat_text="garbage", temp=None)

        self.assertIsNone(result["cpu_load_pct"])
