import unittest
from pathlib import Path

from iot_core.test_plans import (
    clamp_frequency,
    find_plan,
    frequency_word,
    load_plans,
    parse_snapshot,
    seen_is_stale,
    snapshot_text,
)


class TestPlans(unittest.TestCase):

    def test_plans_are_pump_test_and_valve_test(self):

        plans = load_plans()
        self.assertEqual([item["id"] for item in plans], ["pump_test", "valve_test"])
        plan = find_plan("pump_test")
        self.assertEqual(plan["name"], "Pump test")
        self.assertEqual(plan["kind"], "pump")
        self.assertEqual(plan["frequency_min_hz"], 0)
        self.assertEqual(plan["frequency_max_hz"], 50)
        self.assertEqual(plan["frequency_step_hz"], 0.5)
        self.assertEqual(plan["valve_percent"], 50)
        self.assertFalse(plan["alarms"])
        valve = find_plan("valve_test")
        self.assertEqual(valve["name"], "Valve test")
        self.assertEqual(valve["kind"], "valve")
        self.assertFalse(valve["alarms"])

    def test_frequency_stays_inside_the_plan(self):

        self.assertEqual(clamp_frequency(12.5, 0, 50), 12.5)
        self.assertIsNone(clamp_frequency(50.5, 0, 50))
        self.assertIsNone(clamp_frequency(-0.1, 0, 50))
        self.assertEqual(frequency_word(12.5), 1250)

    def test_snapshot_fits_in_the_control_value(self):

        raw = snapshot_text({
            "em2rs_mode": "MANUAL",
            "valve_pct": "100.0",
            "valve_hold": "1",
            "gd20_run": "0",
            "source": "8",
            "frequency_hz": "50",
            "setpoint_kpa": "1500",
        })

        self.assertLessEqual(len(raw), 64)
        saved = parse_snapshot(raw)
        self.assertEqual(saved["em2rs_mode"], "MANUAL")
        self.assertEqual(saved["valve_pct"], "100.0")
        self.assertEqual(saved["valve_hold"], "1")
        self.assertEqual(saved["gd20_run"], "0")
        self.assertEqual(saved["source"], "8")
        self.assertEqual(saved["frequency_hz"], "50")
        self.assertEqual(saved["setpoint_kpa"], "1500")
        self.assertEqual(parse_snapshot('{"em2rs_mode":"AUTO","source":"7"}')["source"], "7")

    def test_a_quiet_card_is_stale_and_a_fresh_poll_is_not(self):

        now = 1_000.0
        self.assertTrue(seen_is_stale("", now))
        self.assertTrue(seen_is_stale(str(now - 15), now))
        self.assertFalse(seen_is_stale(str(now - 2), now))

    def test_plan_file_is_the_configured_list(self):

        path = Path(__file__).resolve().parents[1] / "config" / "test_plans.yaml"
        self.assertTrue(path.is_file())


if __name__ == "__main__":
    unittest.main()
