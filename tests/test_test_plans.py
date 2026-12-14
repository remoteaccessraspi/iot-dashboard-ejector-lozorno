import unittest
from pathlib import Path

from iot_core.test_plans import clamp_frequency, find_plan, frequency_word, load_plans


class TestPlans(unittest.TestCase):

    def test_pump_test_is_the_only_plan(self):

        plans = load_plans()
        self.assertEqual([item["id"] for item in plans], ["pump_test"])
        plan = find_plan("pump_test")
        self.assertEqual(plan["name"], "Pump test")
        self.assertEqual(plan["frequency_min_hz"], 0)
        self.assertEqual(plan["frequency_max_hz"], 50)
        self.assertEqual(plan["frequency_step_hz"], 0.5)
        self.assertEqual(plan["valve_percent"], 50)
        self.assertFalse(plan["alarms"])

    def test_frequency_stays_inside_the_plan(self):

        self.assertEqual(clamp_frequency(12.5, 0, 50), 12.5)
        self.assertIsNone(clamp_frequency(50.5, 0, 50))
        self.assertIsNone(clamp_frequency(-0.1, 0, 50))
        self.assertEqual(frequency_word(12.5), 1250)

    def test_plan_file_is_the_configured_list(self):

        path = Path(__file__).resolve().parents[1] / "config" / "test_plans.yaml"
        self.assertTrue(path.is_file())


if __name__ == "__main__":
    unittest.main()
