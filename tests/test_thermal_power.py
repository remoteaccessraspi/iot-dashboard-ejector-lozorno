import re
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from iot_core import thermal_power
from iot_core.thermal_power import channel_column, compute, settings

ROOT = Path(__file__).resolve().parents[1]

NOW = datetime(2026, 12, 17, 13, 42, 2)
TS = datetime(2026, 12, 17, 13, 42, 0)

# Zhodné s config/devices: i4 aj p4 majú meno condenser_flow.
CFG = {
    "channels": {
        "t1": {"name": "t_evap_in"},
        "t2": {"name": "t_gen_out"},
        "t3": {"name": "t_gen_in"},
        "t4": {"name": "t_control"},
        "t5": {"name": "t_cond_out"},
        "t6": {"name": "t_cond_in"},
        "t7": {"name": "t_evap_out"},
        "t8": {"name": "t8"},
        "i4": {"name": "condenser_flow"},
        "i5": {"name": "evaporator_flow"},
        "p4": {"name": "condenser_flow"},
        "p5": {"name": "evaporator_flow"},
    },
    "thermal_power": {"generator_flow_ls": 2.6},
}

# Skutočný riadok z DB, 2026-12-17 13:42:00.
TEMP = {
    "ts": TS, "t1": 22.9, "t2": 71.4, "t3": 82.3, "t4": 18.0,
    "t5": 27.5, "t6": 24.5, "t7": 18.8, "t8": None,
}
LOOP = {"ts": TS, "p4": 5.12813, "p5": 1.09844}


def run(temp=None, loop=None, now=NOW, drive=1, cfg=CFG):

    t = dict(TEMP)
    p = dict(LOOP)
    t.update(temp or {})
    p.update(loop or {})

    return compute(t, p, now, drive, cfg)


class PowerTests(unittest.TestCase):

    def test_values_match_the_reference_formula(self):

        result = run()

        self.assertAlmostEqual(result["cooling"]["kw"], 4.2 * 1.09844 * (22.9 - 18.8), places=6)
        self.assertAlmostEqual(result["condenser"]["kw"], 4.2 * 5.12813 * (27.5 - 24.5), places=6)
        self.assertAlmostEqual(result["generator"]["kw"], 4.2 * 2.6 * (82.3 - 71.4), places=6)
        self.assertAlmostEqual(
            result["eer"]["value"], result["cooling"]["kw"] / result["generator"]["kw"], places=9
        )
        self.assertAlmostEqual(result["cooling"]["kw"], 18.9, places=1)
        self.assertAlmostEqual(result["condenser"]["kw"], 64.6, places=1)
        self.assertAlmostEqual(result["generator"]["kw"], 119.0, places=1)
        self.assertAlmostEqual(result["eer"]["value"], 0.159, places=3)
        self.assertIsNone(result["cooling"]["reason"])
        self.assertTrue(result["estimate"])
        self.assertEqual(result["generator_flow_ls"], 2.6)

    def test_condenser_uses_out_minus_in(self):

        swapped = run(temp={"t5": 24.5, "t6": 27.5})

        self.assertIsNone(swapped["condenser"]["kw"])
        self.assertEqual(swapped["condenser"]["reason"], "dT <= 0")
        self.assertAlmostEqual(swapped["condenser"]["dt_k"], -3.0)

    def test_flow_column_is_p_not_i(self):

        self.assertEqual(channel_column(CFG, "condenser_flow", "p"), "p4")
        self.assertEqual(channel_column(CFG, "condenser_flow", "i"), "i4")
        self.assertEqual(channel_column(CFG, "t_gen_in", "t"), "t3")
        self.assertIsNone(channel_column(CFG, "nothing", "t"))

    def test_mapping_follows_the_internal_name(self):

        cfg = {
            "channels": {
                "t1": {"name": "t_evap_in", "label": "NA"},
                "t7": {"name": "t_evap_out", "label": "x"},
                "p5": {"name": "evaporator_flow"},
            },
            "thermal_power": {"generator_flow_ls": 2.6},
        }

        result = run(cfg=cfg)

        self.assertIsNotNone(result["cooling"]["kw"])
        self.assertIsNone(result["condenser"]["kw"])
        self.assertEqual(result["condenser"]["reason"], "no data")

    def test_noise_at_zero_is_not_flow(self):

        result = run(loop={"p5": 0.00078125, "p4": 0.0})

        self.assertIsNone(result["cooling"]["kw"])
        self.assertEqual(result["cooling"]["reason"], "no flow")
        self.assertIsNone(result["condenser"]["kw"])
        self.assertEqual(result["condenser"]["reason"], "no flow")
        self.assertEqual(result["eer"]["reason"], "no flow")

    def test_flow_threshold_is_exclusive(self):

        self.assertIsNone(run(loop={"p5": 0.05})["cooling"]["kw"])
        self.assertIsNotNone(run(loop={"p5": 0.0501})["cooling"]["kw"])

    def test_stopped_drive_hides_generator_and_eer(self):

        result = run(drive=0)

        self.assertIsNone(result["generator"]["kw"])
        self.assertEqual(result["generator"]["reason"], "drive stopped")
        self.assertEqual(result["eer"]["reason"], "drive stopped")
        self.assertIsNotNone(result["cooling"]["kw"])
        self.assertIsNotNone(result["condenser"]["kw"])

    def test_unknown_drive_hides_generator(self):

        result = run(drive=None)

        self.assertEqual(result["generator"]["reason"], "drive unknown")
        self.assertIsNone(result["eer"]["value"])

    def test_generator_delta_not_positive(self):

        result = run(temp={"t3": 70.0, "t2": 71.0})

        self.assertIsNone(result["generator"]["kw"])
        self.assertEqual(result["generator"]["reason"], "dT <= 0")

    def test_missing_generator_flow(self):

        cfg = dict(CFG, thermal_power={"generator_flow_ls": 0})
        result = run(cfg=cfg)

        self.assertIsNone(result["generator"]["kw"])
        self.assertEqual(result["generator"]["reason"], "no F_gen")
        self.assertIsNone(result["generator_flow_ls"])

    def test_small_generator_power_hides_eer(self):

        result = run(temp={"t3": 71.8, "t2": 71.4})

        self.assertAlmostEqual(result["generator"]["kw"], 4.2 * 2.6 * 0.4, places=6)
        self.assertEqual(result["eer"]["reason"], "power too low")
        self.assertIsNone(result["eer"]["value"])

    def test_missing_temperature_is_not_zero(self):

        for value in (None, -999.0, float("nan"), "x"):
            result = run(temp={"t7": value})
            self.assertIsNone(result["cooling"]["kw"])
            self.assertEqual(result["cooling"]["reason"], "no data")
            self.assertIsNone(result["eer"]["value"])

    def test_energy_balance_is_qk_minus_q0_minus_qgen(self):

        result = run()
        expected = (
            4.2 * 5.12813 * (27.5 - 24.5)
            - 4.2 * 1.09844 * (22.9 - 18.8)
            - 4.2 * 2.6 * (82.3 - 71.4)
        )

        self.assertAlmostEqual(result["energy_balance"]["kw"], expected, places=6)
        self.assertAlmostEqual(
            result["energy_balance"]["kw"],
            result["condenser"]["kw"] - result["cooling"]["kw"] - result["generator"]["kw"],
            places=9,
        )
        self.assertLess(result["energy_balance"]["kw"], 0)
        self.assertIsNone(result["energy_balance"]["reason"])

    def test_energy_balance_needs_all_three_powers(self):

        cases = (
            (run(drive=0), "drive stopped"),
            (run(drive=None), "drive unknown"),
            (run(loop={"p5": 0.0}), "no flow"),
            (run(loop={"p4": None}), "no data"),
            (run(temp={"t3": 70.0, "t2": 71.0}), "dT <= 0"),
            (run(now=TS + timedelta(seconds=60)), "stale"),
            (run(loop={"ts": TS - timedelta(seconds=6)}), "unpaired"),
        )

        for result, reason in cases:
            self.assertIsNone(result["energy_balance"]["kw"])
            self.assertEqual(result["energy_balance"]["reason"], reason)

    def test_energy_balance_empty_rows(self):

        result = compute(None, None, NOW, 1, CFG)

        self.assertIsNone(result["energy_balance"]["kw"])
        self.assertEqual(result["energy_balance"]["reason"], "no data")

    def test_energy_balance_ignores_small_generator_power(self):

        # EER je pri malom Qgen skrytý, bilancia je stále platná.
        result = run(temp={"t3": 71.8, "t2": 71.4})

        self.assertIsNone(result["eer"]["value"])
        self.assertIsNotNone(result["energy_balance"]["kw"])

    def test_missing_flow_is_no_data(self):

        result = run(loop={"p4": None})

        self.assertIsNone(result["condenser"]["kw"])
        self.assertEqual(result["condenser"]["reason"], "no data")

    def test_stale_sample(self):

        result = run(now=TS + timedelta(seconds=11))

        for key in ("cooling", "condenser", "generator"):
            self.assertIsNone(result[key]["kw"])
            self.assertEqual(result[key]["reason"], "stale")
        self.assertEqual(result["eer"]["reason"], "stale")

        self.assertIsNotNone(run(now=TS + timedelta(seconds=10))["cooling"]["kw"])

    def test_one_stale_table_is_stale(self):

        result = run(loop={"ts": TS - timedelta(seconds=30)})

        self.assertEqual(result["cooling"]["reason"], "stale")

    def test_alignment_tolerance_is_one_poll_period(self):

        ok = run(loop={"ts": TS - timedelta(seconds=5)})
        bad = run(loop={"ts": TS - timedelta(seconds=6)})

        self.assertIsNotNone(ok["cooling"]["kw"])
        self.assertEqual(bad["cooling"]["reason"], "unpaired")

    def test_empty_rows(self):

        for temp, loop in (({}, LOOP), (TEMP, {}), (None, None)):
            result = compute(temp, loop, NOW, 1, CFG)
            self.assertIsNone(result["cooling"]["kw"])
            self.assertEqual(result["cooling"]["reason"], "no data")
            self.assertEqual(result["eer"]["reason"], "no data")

    def test_missing_timestamp_is_stale(self):

        result = run(temp={"ts": None})

        self.assertEqual(result["cooling"]["reason"], "stale")

    def test_settings_defaults_and_overrides(self):

        self.assertEqual(settings({})["generator_flow_ls"], 2.6)
        self.assertEqual(settings({})["cp_kj_kg_k"], 4.2)
        self.assertEqual(settings({"thermal_power": None})["min_flow_ls"], 0.05)

        custom = settings({"thermal_power": {"generator_flow_ls": "3.1", "max_age_s": 20}})

        self.assertEqual(custom["generator_flow_ls"], 3.1)
        self.assertEqual(custom["max_age_s"], 20.0)

        broken = settings({"thermal_power": {"generator_flow_ls": "abc", "cp_kj_kg_k": None}})

        self.assertEqual(broken["generator_flow_ls"], 2.6)
        self.assertEqual(broken["cp_kj_kg_k"], 4.2)

    def test_flow_override_changes_generator_power(self):

        cfg = dict(CFG, thermal_power={"generator_flow_ls": 1.0})

        self.assertAlmostEqual(
            run(cfg=cfg)["generator"]["kw"], 4.2 * 1.0 * (82.3 - 71.4), places=6
        )

    def test_does_not_modify_inputs(self):

        t = dict(TEMP)
        p = dict(LOOP)
        compute(t, p, NOW, 1, CFG)

        self.assertEqual(t, TEMP)
        self.assertEqual(p, LOOP)


class WiringTests(unittest.TestCase):

    def test_config_documents_the_keys(self):

        text = (ROOT / "config" / "common.yaml").read_text(encoding="utf-8")

        self.assertIn("thermal_power:", text)

        for key in thermal_power.DEFAULTS:
            self.assertIn(key + ":", text)

    def test_template_has_every_id_the_script_uses(self):

        html = (ROOT / "templates" / "home.html").read_text(encoding="utf-8")
        script = (ROOT / "static" / "js" / "home.js").read_text(encoding="utf-8")

        self.assertIn("homeRenderPower(data.power)", script)

        for name in ("Cooling", "Condenser", "Generator", "Eer"):
            self.assertIn(f'id="power{name}Value"', html)
            self.assertIn(f'id="power{name}Sub"', html)
            self.assertIn(f'id="power{name}"', html)

        self.assertIn('id="powerNote"', html)
        self.assertIn("energy_balance", script)
        self.assertIn('id="powerBalanceInfo"', html)
        self.assertNotIn("powerBalanceValue", html)

    def test_panel_and_api_are_service_mode_only(self):

        html = (ROOT / "templates" / "home.html").read_text(encoding="utf-8")
        app = (ROOT / "app.py").read_text(encoding="utf-8")

        start = html.index("{% if service_active(request) %}\n    <div class=\"home-power\"")
        end = html.index("{% endif %}", start)

        self.assertIn('id="homePower"', html[start:end])
        self.assertEqual(html.count('id="homePower"'), 1)
        self.assertIn("def api_latest(request: Request):", app)
        self.assertRegex(
            app, r"power = None\n\n\s+if service_active\(request\):\n\s+power = thermal_power\.compute\("
        )

    def test_api_exposes_power(self):

        text = (ROOT / "app.py").read_text(encoding="utf-8")

        self.assertTrue(re.search(r'"power":\s*power', text))
        self.assertIn("thermal_power.compute(", text)

    def test_no_database_writes(self):

        text = (ROOT / "iot_core" / "thermal_power.py").read_text(encoding="utf-8")

        for word in ("INSERT", "UPDATE", "CREATE TABLE", "execute("):
            self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()
