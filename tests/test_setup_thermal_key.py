import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from iot_core import thermal_power
from iot_core.setup import agent as setup_agent
from iot_core.setup import yaml_edit
from iot_core.setup.keys import COMMON, KEYS, check, read_values

ROOT = Path(__file__).resolve().parents[1]
KEY = "thermal.generator_flow_ls"
APP = (ROOT / "app.py").read_text(encoding="utf-8")


def values(flow=2.6):

    current = read_values(ROOT)
    current[KEY] = flow
    return current


class KeyTests(unittest.TestCase):

    def test_key_definition(self):

        item = KEYS[KEY]

        self.assertEqual(item.file, COMMON)
        self.assertEqual(item.path, ("thermal_power", "generator_flow_ls"))
        self.assertEqual(item.type, "float")
        self.assertEqual(item.soft, (1, 4))
        self.assertEqual(item.hard, (0.1, 10))

    def test_applies_without_restart_unlike_the_other_config_keys(self):

        self.assertFalse(KEYS[KEY].restart)
        self.assertTrue(KEYS["start.hold_s"].restart)
        self.assertTrue(KEYS["alarms.loop_max_age_s"].restart)
        self.assertFalse(KEYS["recipients"].restart)

    def test_agent_can_propose_it(self):

        enum = setup_agent._schema()["json_schema"]["schema"]["properties"]["changes"]["items"]["properties"]["key"]["enum"]

        self.assertIn(KEY, enum)

        state = setup_agent._state_message(values(), None)

        self.assertIn("thermal.generator_flow_ls = 2.6", state)

    def test_manual_describes_it(self):

        manual = (ROOT / "docs/agent/pravidla.md").read_text(encoding="utf-8")

        self.assertIn("thermal.generator_flow_ls", manual)
        self.assertIn("kg/s", manual)
        self.assertIn("bez reštartu", manual)

    def test_manual_explains_what_a_flow_change_does_to_history(self):

        manual = (ROOT / "docs/agent/pravidla.md").read_text(encoding="utf-8")
        start = manual.index("## Tepelné výkony")
        section = manual[start:manual.index("## Ventil", start)]

        for part in (
            "Qgen, EER a energy balance",        # čo sa mení
            "Nezmenia sa Q0 a Qk",               # čo sa nemení
            "do databázy neukladajú",            # prečo sa prepočíta celá história
            "aj za úsek spred zmeny",
            "odpovedz nie",                      # história ostane pôvodná: nie
            "graf histórie ho nepoužíva",        # stará hodnota Fgen nie je v histórii
            "var/setup-changes.jsonl",
            "Revert",
            "`question` true a `changes` prázdne",
        ):
            self.assertIn(part, section)

        self.assertNotIn("vráti späť", section)


class CheckTests(unittest.TestCase):

    def test_accepts_the_requested_value(self):

        for raw in ("2.05", "2,05", 2.05):
            accepted, errors, confirm = check([{"key": KEY, "new": raw}], values())

            self.assertEqual(errors, [], raw)
            self.assertEqual(accepted, {KEY: 2.05}, raw)
            self.assertEqual(confirm, [], raw)

    def test_hard_range_is_enforced(self):

        for raw in ("0.05", "0", "-1", "11", "abc"):
            accepted, errors, _ = check([{"key": KEY, "new": raw}], values())

            self.assertEqual(accepted, {}, raw)
            self.assertTrue(errors, raw)

    def test_outside_soft_range_needs_confirmation(self):

        for raw in ("0.5", "5"):
            accepted, errors, confirm = check([{"key": KEY, "new": raw}], values())

            self.assertEqual(errors, [], raw)
            self.assertEqual(confirm, [KEY], raw)
            self.assertIn(KEY, accepted)

    def test_same_value_is_not_a_change(self):

        accepted, errors, _ = check([{"key": KEY, "new": "2.6"}], values(2.6))

        self.assertEqual(accepted, {})
        self.assertTrue(errors)

    def test_proposal_says_no_restart(self):

        result = setup_agent.proposal([{"key": KEY, "new": "2.05"}], values())

        self.assertFalse(result["restart"])
        self.assertEqual(result["changes"][0]["old"], 2.6)
        self.assertEqual(result["changes"][0]["new"], 2.05)

    def test_proposal_warns_that_history_changes(self):

        result = setup_agent.proposal([{"key": KEY, "new": "2.05"}], values())

        self.assertEqual(len(result["warnings"]), 1)

        for part in ("History changes too", "Qgen, EER and energy balance", "whole history",
                     "also before the change", "old curve is not kept", "Revert"):
            self.assertIn(part, result["warnings"][0])

    def test_warning_is_also_shown_outside_soft_range_and_on_revert(self):

        far = setup_agent.proposal([{"key": KEY, "new": "5"}], values())
        back = setup_agent.proposal([{"key": KEY, "new": "2.6"}], values(2.05))

        self.assertEqual(far["changes"][0]["confirm"], True)
        self.assertEqual(len(far["warnings"]), 1)
        self.assertEqual(len(back["warnings"]), 1)

    def test_no_warning_without_a_change_or_for_other_keys(self):

        same = setup_agent.proposal([{"key": KEY, "new": "2.6"}], values(2.6))
        other = setup_agent.proposal([{"key": "start.hold_s", "new": "130"}], values())

        self.assertEqual(same["changes"], [])
        self.assertEqual(same["warnings"], [])
        self.assertEqual(other["warnings"], [])

    def test_card_renders_the_warning(self):

        script = (ROOT / "static/js/setup.js").read_text(encoding="utf-8")
        css = (ROOT / "static/css/style.css").read_text(encoding="utf-8")

        self.assertIn("proposal.warnings", script)
        self.assertIn('"setup-warn"', script)
        self.assertNotIn("innerHTML", script)
        self.assertIn(".setup-warn", css)


class WriteTests(unittest.TestCase):

    def setUp(self):

        self.tmp = Path(tempfile.mkdtemp())
        target = self.tmp / COMMON
        target.parent.mkdir(parents=True)
        shutil.copy(ROOT / COMMON, target)
        # read_values číta všetky súbory kľúčov.
        for item in KEYS.values():
            dest = self.tmp / item.file
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists():
                shutil.copy(ROOT / item.file, dest)

    def tearDown(self):

        shutil.rmtree(self.tmp)

    def test_apply_changes_one_line_keeps_comments_and_logs_no_restart(self):

        path = self.tmp / COMMON
        before = path.read_text(encoding="utf-8")
        current = read_values(self.tmp)
        entry = yaml_edit.apply(
            [{"key": KEY, "old": current[KEY], "new": 2.35}],
            request_text="test",
            root=self.tmp,
            var_dir=self.tmp / "var",
        )
        after = path.read_text(encoding="utf-8")
        changed = [
            (a, b) for a, b in zip(before.splitlines(), after.splitlines()) if a != b
        ]

        self.assertEqual(len(changed), 1)
        self.assertIn("generator_flow_ls", changed[0][1])
        self.assertIn("2.35", changed[0][1])
        self.assertEqual(len(before.splitlines()), len(after.splitlines()))
        self.assertFalse(entry["restart"])
        self.assertEqual(read_values(self.tmp)[KEY], 2.35)


class LiveSettingsTests(unittest.TestCase):

    def setUp(self):

        self.tmp = Path(tempfile.mkdtemp())
        self.path = self.tmp / "common.yaml"
        thermal_power._live.update(sig=None, section=None)

    def tearDown(self):

        shutil.rmtree(self.tmp)

    def write(self, text, bump):

        self.path.write_text(text, encoding="utf-8")
        stamp = time.time() + bump
        os.utime(self.path, (stamp, stamp))

    def test_changed_file_is_picked_up_without_restart(self):

        cfg = {"thermal_power": {"generator_flow_ls": 2.6, "cp_kj_kg_k": 4.2}}

        self.write("thermal_power:\n  generator_flow_ls: 2.6\n", 0)
        first = thermal_power.settings(thermal_power.with_live_settings(cfg, self.path))

        self.write("thermal_power:\n  generator_flow_ls: 2.05\n", 5)
        second = thermal_power.settings(thermal_power.with_live_settings(cfg, self.path))

        self.assertEqual(first["generator_flow_ls"], 2.6)
        self.assertEqual(second["generator_flow_ls"], 2.05)
        # Ostatné hodnoty ostávajú z pamäte.
        self.assertEqual(second["cp_kj_kg_k"], 4.2)
        # Pôvodný cfg sa nemení.
        self.assertEqual(cfg["thermal_power"]["generator_flow_ls"], 2.6)

    def test_unreadable_or_broken_file_falls_back_to_memory(self):

        cfg = {"thermal_power": {"generator_flow_ls": 2.6}}

        self.assertIs(thermal_power.with_live_settings(cfg, self.tmp / "missing.yaml"), cfg)

        self.write("thermal_power: [unclosed\n", 10)

        self.assertIs(thermal_power.with_live_settings(cfg, self.path), cfg)

        self.write("other: 1\n", 20)

        self.assertIs(thermal_power.with_live_settings(cfg, self.path), cfg)

    def test_unchanged_file_is_not_parsed_again(self):

        self.write("thermal_power:\n  generator_flow_ls: 3.0\n", 0)
        thermal_power.live_section(self.path)
        marker = object()
        thermal_power._live["section"] = marker

        self.assertIs(thermal_power.live_section(self.path), marker)

    def test_dashboard_uses_live_settings_for_values_and_history(self):

        self.assertEqual(APP.count("thermal_power.with_live_settings(cfg)"), 2)


if __name__ == "__main__":
    unittest.main()
