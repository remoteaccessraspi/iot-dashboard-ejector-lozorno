import re
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from jinja2 import Environment, FileSystemLoader

import app as dashboard
from iot_core import thermal_power
from tests.test_thermal_power import CFG, LOOP, TEMP

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "static" / "js" / "thermal.js").read_text(encoding="utf-8")
CSS = (ROOT / "static" / "css" / "style.css").read_text(encoding="utf-8")
APP = (ROOT / "app.py").read_text(encoding="utf-8")

T0 = datetime(2026, 12, 17, 13, 40, 0)


class Request:
    cookies = {}

    def __init__(self, path="/thermal"):
        self.url = type("Url", (), {"path": path})()

    def url_for(self, name, path=""):
        return "/static/" + path


def env(service=True):

    e = Environment(loader=FileSystemLoader(str(ROOT / "templates")))
    e.globals.update(
        service_active=lambda request: service,
        service_idle_min=lambda: 30,
        static_version=lambda name: "1",
        card_alias=lambda name: name,
        mobile_client=lambda request: False,
    )
    return e


def render_page(service=True):

    return env(service).get_template("thermal.html").render(request=Request(), refresh_ms=2000)


def sample(index, temp=None, loop=True, drive=1):

    ts = T0 + timedelta(seconds=5 * index)
    trow = dict(TEMP)
    trow.update(temp or {})
    trow["ts"] = ts
    prow = None

    if loop:
        prow = dict(LOOP)
        prow["ts"] = ts

    return (ts, trow, prow, drive)


class SeriesTests(unittest.TestCase):

    def test_series_uses_the_same_compute_as_the_live_values(self):

        samples = [sample(0), sample(1)]
        out = thermal_power.series(samples, CFG)
        live = thermal_power.compute(samples[0][1], samples[0][2], samples[0][0], 1, CFG)

        self.assertAlmostEqual(out["cooling"][0], live["cooling"]["kw"], places=2)
        self.assertAlmostEqual(out["condenser"][0], live["condenser"]["kw"], places=2)
        self.assertAlmostEqual(out["generator"][0], live["generator"]["kw"], places=2)
        self.assertAlmostEqual(out["eer"][0], live["eer"]["value"], places=3)
        self.assertAlmostEqual(out["balance_kw"][0], live["energy_balance"]["kw"], places=2)
        self.assertAlmostEqual(out["balance_pct"][0], live["energy_balance"]["pct"], places=1)
        self.assertEqual(len(out["t"]), 2)

    def test_balance_percent_is_of_cooling_plus_generator(self):

        live = thermal_power.compute(TEMP, LOOP, TEMP["ts"], 1, CFG)
        balance = live["energy_balance"]
        base = live["cooling"]["kw"] + live["generator"]["kw"]

        self.assertAlmostEqual(balance["pct"], balance["kw"] / base * 100, places=6)

    def test_invalid_values_are_gaps_not_zeros(self):

        samples = [
            sample(0),
            sample(1, drive=0),
            sample(2, loop=False),
            sample(3, temp={"t1": -999}),
            sample(4, drive=None),
        ]
        out = thermal_power.series(samples, CFG)

        self.assertIsNotNone(out["generator"][0])
        self.assertIsNone(out["generator"][1])
        self.assertIsNone(out["eer"][1])
        self.assertIsNone(out["balance_kw"][1])

        # Chýba conversion_table: nič sa nepočíta.
        for key in ("cooling", "condenser", "generator", "eer", "balance_kw", "balance_pct"):
            self.assertIsNone(out[key][2], key)

        self.assertIsNone(out["cooling"][3])
        self.assertIsNone(out["generator"][4])

    def test_old_samples_are_not_marked_stale(self):

        # Každá vzorka sa hodnotí k svojmu času, nie k "teraz".
        out = thermal_power.series([sample(0)], CFG)

        self.assertIsNotNone(out["cooling"][0])

    def test_long_series_is_bucketed_to_at_most_max_points(self):

        samples = [sample(i) for i in range(1000)]
        out = thermal_power.series(samples, CFG, 5.0, max_points=360)

        self.assertLessEqual(len(out["t"]), 361)
        self.assertEqual(sorted(out["t"]), out["t"])
        self.assertGreater(out["t"][-1], int(samples[-100][0].timestamp()))
        self.assertGreater(out["gap_s"], 15.0)

    def test_short_burst_is_not_lost_in_a_long_series(self):

        # Chod meniča len 3 vzorky z 2000: pri vynechávaní vzoriek by sa mohol stratiť.
        samples = [sample(i, drive=0) for i in range(2000)]

        for i in (1001, 1002, 1003):
            samples[i] = sample(i, drive=1)

        out = thermal_power.series(samples, CFG, 5.0, max_points=360)
        valid = [v for v in out["generator"] if v is not None]

        self.assertEqual(len(valid), 1)
        self.assertGreater(valid[0], 100)

    def test_bucket_averages_only_valid_values(self):

        # Dve platné vzorky (rovnaké hodnoty) a osem neplatných: priemer = platná hodnota.
        samples = [sample(i, drive=0) for i in range(800)]
        samples[400] = sample(400, drive=1)
        samples[401] = sample(401, drive=1)
        live = thermal_power.compute(samples[400][1], samples[400][2], samples[400][0], 1, CFG)
        out = thermal_power.series(samples, CFG, 5.0, max_points=100)
        valid = [v for v in out["generator"] if v is not None]

        self.assertEqual(len(valid), 1)
        self.assertAlmostEqual(valid[0], live["generator"]["kw"], places=2)

    def test_outage_stays_a_gap(self):

        samples = [sample(i) for i in range(400)] + [sample(i) for i in range(1400, 1800)]
        out = thermal_power.series(samples, CFG, 5.0, max_points=100)
        times = out["t"]
        widest = max(b - a for a, b in zip(times, times[1:]))

        self.assertGreater(widest, out["gap_s"])

    def test_gap_threshold_has_a_floor(self):

        self.assertEqual(thermal_power.series([sample(0)], CFG)["gap_s"], 15.0)

    def test_empty_series(self):

        out = thermal_power.series([], CFG)

        self.assertEqual(out["t"], [])
        self.assertEqual(out["cooling"], [])


class DriveFlagTests(unittest.TestCase):

    def running(self, code):

        if code is None:
            return None

        return code in (1, 2)

    def test_latest_record_not_newer_than_the_sample_is_used(self):

        times = [T0 + timedelta(seconds=s) for s in (0, 5, 10)]
        drive = [
            (T0 + timedelta(seconds=-1), 1),
            (T0 + timedelta(seconds=7), 3),
        ]
        flags = thermal_power.drive_flags(times, drive, 10, self.running)

        self.assertEqual(flags, [1, 1, 0])

    def test_old_or_missing_record_is_unknown(self):

        times = [T0, T0 + timedelta(seconds=60)]
        flags = thermal_power.drive_flags(times, [(T0 - timedelta(seconds=2), 1)], 10, self.running)

        self.assertEqual(flags, [1, None])
        self.assertEqual(thermal_power.drive_flags(times, [], 10, self.running), [None, None])

    def test_unknown_status_code_is_unknown(self):

        flags = thermal_power.drive_flags([T0], [(T0, None)], 10, self.running)

        self.assertEqual(flags, [None])


class FakeCursor:

    def __init__(self, rows, drive):
        self.rows = rows
        self.drive = drive
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=None):
        self.calls.append((sql, params))

    def fetchall(self):
        sql = self.calls[-1][0]
        if "FROM temperature" in sql:
            return self.rows

        # Kurzor DB vracia riadky ako dict.
        return [{"ts": ts, "status_code": code} for ts, code in self.drive]


class FakeConn:

    def __init__(self, rows, drive):
        self.cur = FakeCursor(rows, drive)
        self.closed = False

    def cursor(self):
        return self.cur

    def close(self):
        self.closed = True


def db_rows(count=3):

    rows = []

    for i in range(count):
        ts = T0 + timedelta(seconds=5 * i)
        row = dict(TEMP)
        row["ts"] = ts
        row["p_ts"] = ts
        row.update({"p4": LOOP["p4"], "p5": LOOP["p5"]})
        rows.append(row)

    return rows


CONFIG = dict(CFG)
CONFIG["invt_gd20"] = {"slave_id": 100}
CONFIG["modbus"] = {"poll_period_s": 5}
# Prietok generátora sa v produkcii mení cez Setup-Agenta, test od neho nezávisí.
CONFIG["thermal_power"] = {**CFG.get("thermal_power", {}), "generator_flow_ls": 2.6}


class ApiTests(unittest.TestCase):

    def setUp(self):
        dashboard._thermal_history_cache.clear()

    def call(self, minutes=10, service=True, conn=None):

        conn = conn or FakeConn(db_rows(), [(T0 - timedelta(seconds=1), 1)])

        with patch.object(dashboard, "service_active", return_value=service), \
                patch.object(dashboard, "current_cfg", return_value=CONFIG), \
                patch.object(dashboard.thermal_power, "with_live_settings", side_effect=lambda cfg, path=None: cfg), \
                patch.object(dashboard, "db_connect", return_value=conn):
            return dashboard.api_thermal_history(Request(), minutes), conn

    def test_needs_service_mode(self):

        with patch.object(dashboard, "db_connect") as connect:
            with self.assertRaises(Exception) as caught:
                self.call(service=False)

        self.assertEqual(getattr(caught.exception, "status_code", None), 401)
        connect.assert_not_called()

    def test_window_limits(self):

        for minutes in (0, 1441, -5):
            with self.assertRaises(Exception) as caught:
                self.call(minutes)

            self.assertEqual(getattr(caught.exception, "status_code", None), 400)

    def test_payload_shape_and_values(self):

        payload, conn = self.call(10)

        for key in ("t", "cooling", "condenser", "generator", "eer", "balance_kw", "balance_pct"):
            self.assertEqual(len(payload[key]), 3, key)

        self.assertEqual(payload["window_minutes"], 10)
        self.assertEqual(payload["generator_flow_ls"], 2.6)
        self.assertTrue(payload["estimate"])
        self.assertIn("now", payload)
        self.assertIn("gap_s", payload)
        self.assertAlmostEqual(payload["cooling"][0], 4.2 * 1.09844 * (22.9 - 18.8), places=2)
        self.assertTrue(conn.closed)

    def test_only_selects_and_window_bounds(self):

        payload, conn = self.call(30)
        calls = conn.cur.calls

        self.assertEqual(len(calls), 2)

        for sql, params in calls:
            self.assertTrue(sql.strip().upper().startswith("SELECT"))
            self.assertNotRegex(sql.upper(), r"\b(INSERT|UPDATE|DELETE|ALTER|DROP|CREATE)\b")

        first, second = calls
        self.assertEqual(first[0].lower().count("ts >="), 2)
        self.assertEqual(first[1][0], first[1][1])
        # Záznam meniča sa berie tesne pred oknom, aby prvé vzorky neboli "neznáme".
        self.assertLess(second[1][1], first[1][0])

    def test_long_windows_are_allowed_up_to_a_day(self):

        for minutes in (720, 1440):
            payload, _ = self.call(minutes)

            self.assertEqual(payload["window_minutes"], minutes)

    def test_long_window_is_cached_longer(self):

        conn = FakeConn(db_rows(), [])
        self.call(1440, conn=conn)

        with patch.object(dashboard.time, "monotonic", return_value=dashboard._thermal_history_cache[1440][0] + 20):
            self.call(1440, conn=conn)

        self.assertEqual(len(conn.cur.calls), 2)

        dashboard._thermal_history_cache.clear()
        self.call(30, conn=conn)

        with patch.object(dashboard.time, "monotonic", return_value=dashboard._thermal_history_cache[30][0] + 20):
            self.call(30, conn=conn)

        self.assertEqual(len(conn.cur.calls), 6)

    def test_stopped_drive_gives_gaps_in_generator(self):

        conn = FakeConn(db_rows(), [(T0 - timedelta(seconds=1), 3)])
        payload, _ = self.call(10, conn=conn)

        self.assertEqual(payload["generator"], [None, None, None])
        self.assertEqual(payload["eer"], [None, None, None])
        self.assertIsNotNone(payload["cooling"][0])

    def test_short_cache_avoids_repeated_queries(self):

        conn = FakeConn(db_rows(), [])
        self.call(10, conn=conn)
        again, _ = self.call(10, conn=conn)

        self.assertEqual(len(conn.cur.calls), 2)
        self.assertEqual(len(again["t"]), 3)

    def test_database_error_is_a_503_without_details(self):

        with patch.object(dashboard, "service_active", return_value=True), \
                patch.object(dashboard, "current_cfg", return_value=CONFIG), \
                patch.object(dashboard, "db_connect", side_effect=RuntimeError("secret host")):
            with self.assertRaises(Exception) as caught:
                dashboard.api_thermal_history(Request(), 10)

        self.assertEqual(getattr(caught.exception, "status_code", None), 503)
        self.assertNotIn("secret", str(getattr(caught.exception, "detail", "")))


class PageTests(unittest.TestCase):

    def test_route_is_service_only(self):

        self.assertRegex(APP, r'@app\.get\("/thermal", response_class=HTMLResponse\)\s+def thermal_page')
        block = APP[APP.index("def thermal_page"):APP.index('@app.get("/api/test-plans")')]

        self.assertIn("_service_page(request)", block)

    def test_page_structure(self):

        html = render_page()

        for ident in ("tpDrive", "tpNote", "tpBal", "tpBalWhy", "tpFoot", "tpGQ0", "tpGQk", "tpGQg", "tpGEer"):
            self.assertIn('id="%s"' % ident, html, ident)

        self.assertEqual(len(re.findall(r'class="tp-tile hmi-panel"', html)), 4)
        self.assertLess(html.index("Cooling power"), html.index("Condenser power"))
        self.assertLess(html.index("Condenser power"), html.index("Generator power"))
        self.assertLess(html.index("Generator power"), html.index("EER thermal"))
        self.assertIn("Calculated value", html)
        self.assertIn("Estimated &middot; Manual flow", html)
        self.assertIn("Energy balance deviation", html)
        self.assertEqual(html.count('<div class="tx">'), 4)
        self.assertIn('data-min="10"', html)
        self.assertIn('data-min="30"', html)
        self.assertIn('data-min="60"', html)
        self.assertIn('data-min="720"', html)
        self.assertIn('data-min="1440"', html)
        self.assertIn("js/thermal.js", html)

    def test_no_dock_and_active_menu_item_on_the_card(self):

        html = render_page()

        self.assertNotIn("thermalDock", html)
        self.assertNotIn("thermal_dock.js", html)
        self.assertIn('<a href="/thermal" class="active">Thermal</a>', html)

    def test_menu_item_between_em2rs_and_test_plans_only_in_service(self):

        header = env(True).get_template("header.html").render(request=Request("/gd20"))

        self.assertLess(header.index('href="/em2rs"'), header.index('href="/thermal"'))
        self.assertLess(header.index('href="/thermal"'), header.index('href="/test-plans"'))

        user = env(False).get_template("header.html").render(request=Request("/gd20"))

        self.assertNotIn('href="/thermal"', user)


class ScriptTests(unittest.TestCase):

    def test_read_only_and_two_endpoints(self):

        urls = re.findall(r'fetch\(\s*"([^"]+)"', JS)

        self.assertEqual(sorted(urls), ["/api/latest", "/api/thermal/history?minutes="])
        self.assertNotIn("POST", JS)
        self.assertNotIn("innerHTML", JS)
        self.assertNotIn("localStorage", JS)
        self.assertNotIn("method:", JS)

    def test_nothing_is_calculated_from_raw_readings(self):

        for forbidden in ("4.2", "cp_kj", "t_evap", "t_cond", "t_gen", "condenser_flow", "evaporator_flow"):
            self.assertNotIn(forbidden, JS, forbidden)

    def test_polling_pauses_when_hidden(self):

        self.assertIn("document.hidden", JS)
        self.assertIn("visibilitychange", JS)
        self.assertIn("REFRESH_MS", JS)

    def test_windows_and_session_key(self):

        self.assertIn("[10, 30, 60, 720, 1440]", JS)
        self.assertIn("HISTORY_LONG_MS", JS)
        self.assertIn("hmi_thermal_win", JS)

    def test_gaps_break_the_line(self):

        self.assertIn("p.v === null", JS)
        self.assertIn("p.t - last.t > gap", JS)

    def test_lonely_values_are_dots_and_axis_shows_the_window_start(self):

        self.assertIn("run.length === 1", JS)
        self.assertIn("renderAxis", JS)
        self.assertIn(".tp-tile .tx span:first-child", JS)

    def test_unicode_minus_and_pct_from_server(self):

        self.assertIn("\\u2212", JS)
        self.assertIn("balance.pct", JS)

    def test_reasons_cover_the_compute_codes(self):

        for code in ("no data", "stale", "unpaired", "no flow", "dT <= 0", "drive stopped", "drive unknown", "no F_gen", "power too low"):
            self.assertIn('"%s"' % code, JS, code)


class CssTests(unittest.TestCase):

    def test_tile_grid_and_mobile_stack(self):

        self.assertRegex(CSS, r"\.thermal-page \.tp-grid \{\s*display: grid;\s*grid-template-columns: minmax\(0, 1fr\) minmax\(0, 1fr\);")
        self.assertRegex(CSS, r"@media \(max-width: 720px\) \{\s*body\.hmi-theme\.thermal-page \.tp-grid \{\s*grid-template-columns: minmax\(0, 1fr\);")

    def test_off_state_is_grey_and_hides_the_unit(self):

        self.assertIn(".tp-tile.off .tv small", CSS)
        self.assertIn("#6f8796", CSS)


if __name__ == "__main__":
    unittest.main()
