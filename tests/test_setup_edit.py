import difflib
import shutil
import tempfile
import unittest
from pathlib import Path

import yaml

from iot_core.setup import keys, yaml_edit
from iot_core.setup.keys import KEYS, check, edges, read_values

ROOT = Path(__file__).resolve().parents[1]

SAMPLE = {
    "int": 77,
    "float": 12.5,
    "bool": False,
    "percent_or_na": "na",
    "emails": ["a@example.com", "b@example.com"],
    "text": "Temp \"A\"",
    "label": "Label A",
}

# Kľúče, ktoré zákazník mení cez Setup. Test nesmie závisieť od ich živej hodnoty.
PINNED = {
    "start.hold_s": 120,
    "start.stop_hold_s": 15,
    "channels.t6.ready_max": 28,
    "channels.t6.ready_max_stable": 30,
    "channels.t6.ready_hyst": 1,
    "valve.closed_stop_percent": 0,
    "drive.acceleration_s": 5.0,
    "drive.deceleration_s": 5.0,
    "card.ck_3083es_8ch": "CK-3083ES_8CH",
    "card.ck_7082e_8ch": "CK-7082E_8CH",
    "card.invt_gd20": "INVT GD20",
    "card.em2rs_556": "EM2RS-556",
    "channels.t1.label": "t_evap_in",
    "channels.t3.label": "t_gen_in",
    "channels.p4.label": "condenser_flow",
}


def _copy_config(target):

    for item in KEYS.values():
        dest = target / item.file
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / item.file, dest)


class SetupEditTest(unittest.TestCase):

    def setUp(self):

        self.tmp = Path(tempfile.mkdtemp())
        _copy_config(self.tmp)

    def tearDown(self):

        shutil.rmtree(self.tmp)

    def test_every_key_exists_in_yaml(self):

        values = read_values(ROOT)

        self.assertEqual(set(values), set(KEYS))

    def test_every_key_is_in_manual_and_not_inactive(self):

        manual = (ROOT / "docs/agent/pravidla.md").read_text(encoding="utf-8")

        for item in KEYS.values():
            self.assertIn(item.path[-1], manual, item.key)
            inactive = [
                line for line in (ROOT / item.file).read_text(encoding="utf-8").splitlines()
                if "NEAKTÍVNE" in line and item.path[-1] in line
            ]
            self.assertEqual(inactive, [], item.key)

    def test_each_key_changes_one_spot_and_keeps_comments(self):

        current = read_values(self.tmp)

        for item in KEYS.values():
            path = self.tmp / item.file
            before = path.read_text(encoding="utf-8")
            value = SAMPLE[item.type]
            if item.type == "bool":
                value = not current[item.key]
            after = yaml_edit.edit_text(before, item.path, value)

            removed = [l for l in difflib.ndiff(before.splitlines(), after.splitlines()) if l.startswith("- ")]
            comments = [l for l in before.splitlines() if l.strip().startswith("#")]

            self.assertTrue(removed, item.key)
            if item.type != "emails":
                self.assertEqual(len(removed), 1, item.key)
            for line in comments:
                self.assertIn(line, after.splitlines(), item.key)

    def test_flow_map_keeps_other_fields(self):

        text = '  t3: { name: "t_gen_in", unit: "°C", ready_min: 80, ready_hyst: 1 }\n'
        doc = "channels:\n" + text

        new = yaml_edit.edit_text(doc, ("channels", "t3", "ready_hyst"), 2.5)

        self.assertEqual(
            yaml.safe_load(new)["channels"]["t3"],
            {"name": "t_gen_in", "unit": "°C", "ready_min": 80, "ready_hyst": 2.5},
        )

    def test_trailing_comment_survives(self):

        doc = "a:\n  b: 3  # pozn\n  c: 4\n"

        self.assertEqual(yaml_edit.edit_text(doc, ("a", "b"), 5), "a:\n  b: 5  # pozn\n  c: 4\n")

    def test_same_name_in_other_block_is_not_touched(self):

        doc = "x:\n  enabled: true\ny:\n  enabled: true\n"

        new = yaml_edit.edit_text(doc, ("y", "enabled"), False)

        self.assertEqual(yaml.safe_load(new), {"x": {"enabled": True}, "y": {"enabled": False}})

    def test_apply_writes_backup_and_log(self):

        old = read_values(self.tmp)["channels.t3.ready_min"]

        entry = yaml_edit.apply(
            [{"key": "channels.t3.ready_min", "old": old, "new": 85}],
            request_text="štart od 86",
            root=self.tmp,
        )

        self.assertEqual(read_values(self.tmp)["channels.t3.ready_min"], 85)
        self.assertTrue(entry["restart"])
        self.assertEqual(len(list((self.tmp / "var/setup-backup").iterdir())), 1)
        self.assertEqual(yaml_edit.history(root=self.tmp)[0]["changes"][0]["new"], 85)

    def test_apply_refuses_when_file_changed(self):

        with self.assertRaises(yaml_edit.Conflict):
            yaml_edit.apply([{"key": "start.hold_s", "old": 1, "new": 60}], root=self.tmp)

        self.assertFalse((self.tmp / "var/setup-changes.jsonl").exists())

    def test_apply_is_all_or_nothing(self):

        values = read_values(self.tmp)

        with self.assertRaises(yaml_edit.Conflict):
            yaml_edit.apply(
                [
                    {"key": "start.hold_s", "old": values["start.hold_s"], "new": 60},
                    {"key": "alarms.loop_low_ma", "old": 99, "new": 3},
                ],
                root=self.tmp,
            )

        self.assertEqual(read_values(self.tmp)["start.hold_s"], values["start.hold_s"])

    def test_emails_do_not_need_restart(self):

        values = read_values(self.tmp)

        entry = yaml_edit.apply(
            [{"key": "recipients", "old": values["recipients"], "new": ["x@example.com"]}],
            root=self.tmp,
        )

        self.assertFalse(entry["restart"])
        self.assertEqual(read_values(self.tmp)["recipients"], ["x@example.com"])


class SetupCheckTest(unittest.TestCase):

    def setUp(self):

        self.values = {**read_values(ROOT), **PINNED}

    def test_unknown_key_is_refused(self):

        accepted, errors, _ = check([{"key": "modbus.baudrate", "new": 19200}], self.values)

        self.assertEqual(accepted, {})
        self.assertTrue(errors)

    def test_ramp_times_follow_the_drive_range_and_step(self):

        accepted, errors, confirm = check(
            [{"key": "drive.acceleration_s", "new": "10,5"}],
            self.values,
        )
        self.assertEqual(errors, [])
        self.assertEqual(accepted, {"drive.acceleration_s": 10.5})
        self.assertEqual(confirm, [])

        accepted, errors, confirm = check(
            [{"key": "drive.deceleration_s", "new": 0.5}],
            self.values,
        )
        self.assertEqual(errors, [])
        self.assertEqual(accepted, {"drive.deceleration_s": 0.5})
        self.assertEqual(confirm, ["drive.deceleration_s"])

        accepted, errors, _ = check([{"key": "drive.acceleration_s", "new": 12}], self.values)
        self.assertEqual(errors, [])
        self.assertIsInstance(accepted["drive.acceleration_s"], float)
        self.assertEqual(yaml_edit.render(accepted["drive.acceleration_s"]), "12.0")

        _, errors, _ = check([{"key": "drive.acceleration_s", "new": 5.05}], self.values)
        self.assertTrue(any("step" in error for error in errors))

        _, errors, _ = check([{"key": "drive.acceleration_s", "new": 3601}], self.values)
        self.assertTrue(errors)

    def test_whole_number_keeps_the_style_of_the_file(self):

        values = {
            **self.values,
            "alarms.loop_high_ma": 21.0,
            "channels.t3.ready_min": 80,
            "drive.acceleration_s": 5,
        }
        cases = (
            ("alarms.loop_high_ma", 22, "22.0"),
            ("channels.t3.ready_min", "81,0", "81"),
            ("drive.acceleration_s", 12.0, "12"),
            ("channels.t3.ready_min", 80.5, "80.5"),
        )

        for key, new, shown in cases:
            with self.subTest(key=key, new=new):
                accepted, errors, _ = check([{"key": key, "new": new}], values)
                self.assertEqual(errors, [])
                self.assertEqual(yaml_edit.render(accepted[key]), shown)

    def test_hard_limit_refuses_and_soft_limit_asks(self):

        _, errors, _ = check([{"key": "alarms.loop_low_ma", "new": 6}], self.values)
        accepted, errors2, confirm = check([{"key": "start.hold_s", "new": 900}], self.values)

        self.assertTrue(errors)
        self.assertEqual(errors2, [])
        self.assertEqual(accepted, {"start.hold_s": 900})
        self.assertEqual(confirm, ["start.hold_s"])

    def test_stop_hold_must_stay_below_hold(self):

        _, errors, _ = check([{"key": "start.stop_hold_s", "new": self.values["start.hold_s"]}], self.values)

        self.assertTrue(any("stop_hold_s" in e for e in errors))

    def test_stable_edge_must_stay_above_ready_max(self):

        _, errors, _ = check([{"key": "channels.t6.ready_max", "new": 35}], self.values)

        self.assertTrue(errors)

    def test_closed_stop_accepts_na(self):

        accepted, errors, _ = check([{"key": "valve.closed_stop_percent", "new": "NA"}], self.values)

        self.assertEqual(errors, [])
        self.assertEqual(accepted, {"valve.closed_stop_percent": "na"})

    def test_bad_email_is_refused(self):

        _, errors, _ = check([{"key": "recipients", "new": ["nie-je-mail"]}], self.values)

        self.assertTrue(errors)

    def test_card_name_is_trimmed_and_checked(self):

        accepted, errors, _ = check([{"key": "card.ck_3083es_8ch", "new": "  Teploty  X "}], self.values)

        self.assertEqual((accepted, errors), ({"card.ck_3083es_8ch": "Teploty X"}, []))

        for bad in ("", "NA", "x" * 25, "A # B", 5):
            accepted, errors, _ = check([{"key": "card.ck_3083es_8ch", "new": bad}], self.values)
            self.assertEqual(accepted, {}, bad)
            self.assertTrue(errors, bad)

    def test_two_cards_cannot_share_a_name(self):

        accepted, errors, _ = check(
            [{"key": "card.ck_3083es_8ch", "new": self.values["card.invt_gd20"].lower()}], self.values
        )

        self.assertEqual(accepted, {})
        self.assertTrue(errors)

    def test_channel_label_changes_only_label(self):

        doc = (ROOT / "config/devices/ck_3083es_8ch.yaml").read_text(encoding="utf-8")
        item = KEYS["channels.t1.label"]

        new = yaml_edit.edit_text(doc, item.path, "t-evap_in")
        t1 = yaml.safe_load(new)["channels"]["t1"]

        self.assertEqual((t1["name"], t1["label"]), ("t_evap_in", "t-evap_in"))

    def test_comma_or_brace_in_a_label_stays_editable(self):

        doc = (ROOT / "config/devices/ck_3083es_8ch.yaml").read_text(encoding="utf-8")

        comma = yaml_edit.edit_text(doc, KEYS["channels.t1.label"].path, "Teplota, vstup")
        restored = yaml_edit.edit_text(comma, KEYS["channels.t1.label"].path, "t_evap_in")
        t1 = yaml.safe_load(restored)["channels"]["t1"]

        self.assertEqual(t1["label"], "t_evap_in")
        self.assertEqual(t1["name"], "t_evap_in")
        self.assertEqual(t1["ready_min"], 18)

        braced = yaml_edit.edit_text(doc, KEYS["channels.t2.label"].path, "Vy{stup}")
        again = yaml_edit.edit_text(braced, KEYS["channels.t2.label"].path, "t_gen_out")
        t2 = yaml.safe_load(again)["channels"]["t2"]

        self.assertEqual((t2["name"], t2["label"]), ("t_gen_out", "t_gen_out"))

    def test_two_t_channels_cannot_share_a_label(self):

        accepted, errors, _ = check(
            [{"key": "channels.t1.label", "new": self.values["channels.t3.label"]}], self.values
        )

        self.assertEqual(accepted, {})
        self.assertTrue(errors)

    def test_any_channel_label_can_become_na_and_name_stays(self):

        accepted, errors, _ = check([{"key": "channels.p6.label", "new": "NA"}], self.values)

        self.assertEqual(errors, [])
        self.assertEqual(accepted, {"channels.p6.label": "NA"})
        self.assertNotIn("channels.p6.name", KEYS)
        self.assertIn("channels.i6.label", KEYS)
        self.assertIn("channels.t8.label", KEYS)
        self.assertIn("channels.p1.label", KEYS)

    def test_hidden_labels_may_repeat_inside_one_group(self):

        accepted, errors, _ = check([
            {"key": "channels.t1.label", "new": "NA"},
            {"key": "channels.t2.label", "new": "na"},
        ], self.values)

        self.assertEqual(errors, [])
        self.assertEqual(accepted["channels.t1.label"], "NA")
        self.assertEqual(accepted["channels.t2.label"], "NA")

    def test_two_i_channels_cannot_share_a_label(self):

        accepted, errors, _ = check([
            {"key": "channels.i4.label", "new": "rovnaky"},
            {"key": "channels.i5.label", "new": "rovnaky"},
        ], self.values)

        self.assertEqual(accepted, {})
        self.assertTrue(errors)

    def test_t_and_p_may_share_a_label(self):

        accepted, errors, _ = check([{"key": "channels.t1.label", "new": "X1"},
                                     {"key": "channels.p4.label", "new": "X1"}], self.values)

        self.assertEqual(errors, [])
        self.assertEqual(len(accepted), 2)

    def test_edges_follow_hysteresis(self):

        values = {**self.values, "channels.t3.ready_min": 80, "channels.t3.ready_hyst": 2}

        self.assertEqual(
            edges(values, ["channels.t3.ready_hyst"]),
            ["Generator t_gen_in: start from 82 °C, stop below 78 °C."],
        )


if __name__ == "__main__":
    unittest.main()
