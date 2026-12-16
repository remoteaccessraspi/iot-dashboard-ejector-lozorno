import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from app import gd20_row_visible
from iot_core.core.config import load_config
from iot_core.devices.invt_gd20 import (
    InvtGd20Device,
    _modbus_write_detail,
    external_stop_active,
    gd20_is_running,
    gd20_run_account,
    gd20_run_hours,
    gd20_setup_items,
    gd20_stability,
    kpa_to_pid_raw,
)


def _gd20_cfg():

    cfg = load_config()["invt_gd20"]
    # Rampy mení zákazník cez Setup-Agent. Testy zápisu počítajú so slovom 50 (5 s).
    cfg["parameters"]["acceleration_time"]["required_value"] = 5.0
    cfg["parameters"]["deceleration_time"]["required_value"] = 5.0
    return cfg


class Gd20RunHoursTest(unittest.TestCase):

    def test_both_on_adds_the_gap_and_a_long_gap_is_capped(self):

        start = datetime(2026, 10, 22, 20, 0, 0)

        added, account = gd20_run_account(1, start, 1, start + timedelta(seconds=5))
        self.assertTrue(account)
        self.assertEqual(added, 5)

        added, account = gd20_run_account(1, start, 1, start + timedelta(seconds=40))
        self.assertTrue(account)
        self.assertEqual(added, 10)

    def test_stop_or_unknown_status_does_not_add_time(self):

        start = datetime(2026, 10, 22, 20, 0, 0)
        now = start + timedelta(seconds=5)

        added, account = gd20_run_account(1, start, 0, now)
        self.assertEqual((added, account), (0, True))

        added, account = gd20_run_account(1, start, None, now)
        self.assertEqual((added, account), (0, False))

        added, account = gd20_run_account(None, None, 1, now)
        self.assertEqual((added, account), (0, True))

        added, account = gd20_run_account(1, now, 1, start)
        self.assertEqual((added, account), (0, True))

    def test_hours_use_one_decimal(self):

        self.assertEqual(gd20_run_hours(0), 0.0)
        self.assertEqual(gd20_run_hours(360), 0.1)
        self.assertEqual(gd20_run_hours(3600), 1.0)
        self.assertIsNone(gd20_run_hours(None))


class Gd20StabilityTest(unittest.TestCase):

    def test_band_includes_the_boundary_and_rejects_the_next_step(self):

        stable, error = gd20_stability(811.5, 814.5, 3, 1, 1, 1, 10)
        self.assertTrue(stable)
        self.assertAlmostEqual(error, 3)

        stable, error = gd20_stability(811.5, 807.0, 3, 1, 1, 1, 10)
        self.assertFalse(stable)
        self.assertAlmostEqual(error, -4.5)

    def test_stopped_or_stale_sample_is_not_stable(self):

        self.assertFalse(gd20_stability(811.5, 811.5, 3, 0, 1, 1, 10)[0])
        self.assertFalse(gd20_stability(811.5, 811.5, 3, 1, 0, 1, 10)[0])
        self.assertFalse(gd20_stability(811.5, 811.5, 3, 1, 1, 11, 10)[0])
        self.assertFalse(gd20_stability(None, 811.5, 3, 1, 1, 1, 10)[0])

    def test_status_word_decides_running(self):

        self.assertTrue(gd20_is_running(1))
        self.assertTrue(gd20_is_running(2))
        self.assertFalse(gd20_is_running(3))
        self.assertFalse(gd20_is_running(4))
        self.assertFalse(gd20_is_running(5))
        self.assertIsNone(gd20_is_running(None))


class _Response:

    def __init__(self, registers=None):

        self.registers = registers or []

    def isError(self):

        return False


class _SetupBus:

    def __init__(self, words):

        self.words = dict(words)
        self.writes = []
        self.reads = []

    def read_holding_registers(self, address, count, device_id):

        self.reads.append(address)

        if address not in self.words:
            return None

        return _Response([self.words[address]])

    def write_register(self, address, value, device_id):

        self.writes.append((address, value, device_id))
        self.words[address] = value
        return _Response()


class _Client:

    def __init__(self):

        self.writes = []

    def write_register(self, address, value, device_id):

        self.writes.append((address, value, device_id))
        return _Response()


class _Cursor:

    def __init__(self, row):

        self.row = row

    def __enter__(self):

        return self

    def __exit__(self, exc_type, exc, tb):

        return False

    def execute(self, sql, params=None):

        return None

    def fetchone(self):

        return self.row


class _Conn:

    def __init__(self, row):

        self.row = row

    def cursor(self):

        return _Cursor(self.row)


class Gd20ExternalStopTest(unittest.TestCase):

    def setUp(self):

        cfg = _gd20_cfg()
        self.stop = cfg["external_stop"]
        self.device = InvtGd20Device(slave_id=100, device_cfg=cfg)
        self.device._command_seen = True
        self.device._command_key = None

    def test_open_s4_is_active_after_polarity(self):

        self.assertTrue(external_stop_active(1 << 3, self.stop))
        self.assertFalse(external_stop_active(0, self.stop))
        self.assertIsNone(external_stop_active(None, self.stop))
        self.assertIsNone(external_stop_active(1 << 3, {"enabled": False, "bit": 3}))

    def test_run_during_external_stop_is_not_sent_after_the_switch_closes(self):

        client = _Client()
        ts = datetime(2026, 10, 14, 11, 0, 0)
        conn = _Conn(("1", ts))

        self.device._apply_pending_command(client, conn, external_stop=True)
        self.device._apply_pending_command(client, conn, external_stop=False)

        self.assertEqual(client.writes, [])

    def test_run_is_written_when_the_switch_is_closed(self):

        client = _Client()
        conn = _Conn(("1", datetime(2026, 10, 14, 11, 1, 0)))

        with patch("iot_core.devices.invt_gd20.start_allowed", return_value=True):
            self.device._apply_pending_command(client, conn, external_stop=False)

        self.assertEqual(client.writes, [(0x2000, 0x0001, 100)])

    def test_service_run_skips_the_alarm_and_temperature_gates(self):

        client = _Client()
        conn = _Conn(("1", datetime(2026, 10, 14, 11, 3, 0), "service"))

        with patch.object(self.device, "_service_session_open", return_value=True), \
             patch("iot_core.devices.invt_gd20.start_allowed", return_value=False):
            self.device._apply_pending_command(
                client,
                conn,
                external_stop=False,
                run_blocked=True,
            )

        self.assertEqual(client.writes, [(0x2000, 0x0001, 100)])

    def test_ended_service_session_uses_the_temperature_gate(self):

        client = _Client()
        conn = _Conn(("1", datetime(2026, 10, 14, 11, 4, 0), "service"))

        with patch.object(self.device, "_service_session_open", return_value=False), \
             patch("iot_core.devices.invt_gd20.start_allowed", return_value=False):
            self.device._apply_pending_command(client, conn, external_stop=False)

        self.assertEqual(client.writes, [])

    def test_service_run_stays_blocked_while_the_switch_is_open(self):

        client = _Client()
        conn = _Conn(("1", datetime(2026, 10, 14, 11, 5, 0), "service"))

        with patch.object(self.device, "_service_session_open", return_value=True):
            self.device._apply_pending_command(client, conn, external_stop=True)

        self.assertEqual(client.writes, [])

    def test_stop_is_written_while_the_switch_is_open(self):

        client = _Client()
        conn = _Conn(("0", datetime(2026, 10, 14, 11, 2, 0)))

        self.device._apply_pending_command(client, conn, external_stop=True)

        self.assertEqual(client.writes, [(0x2000, 0x0005, 100)])

    def test_stop_in_the_same_second_as_run_is_written(self):

        client = _Client()
        second = datetime(2026, 10, 14, 11, 8, 0)

        with patch("iot_core.devices.invt_gd20.start_allowed", return_value=True):
            self.device._apply_pending_command(client, _Conn(("1", second, "hmi")), external_stop=False)
            self.device._apply_pending_command(client, _Conn(("0", second, "hmi")), external_stop=False)

        self.assertEqual(client.writes, [(0x2000, 0x0001, 100), (0x2000, 0x0005, 100)])

    def fresh_device(self):

        return InvtGd20Device(slave_id=100, device_cfg=_gd20_cfg())

    def test_stop_waiting_at_master_start_is_written(self):

        device = self.fresh_device()
        client = _Client()
        conn = _Conn(("0", datetime(2026, 10, 14, 11, 6, 0), "hmi"))

        device._apply_pending_command(client, conn, external_stop=False)
        device._apply_pending_command(client, conn, external_stop=False)

        self.assertEqual(client.writes, [(0x2000, 0x0005, 100)])

    def test_run_waiting_at_master_start_is_not_replayed(self):

        device = self.fresh_device()
        client = _Client()
        conn = _Conn(("1", datetime(2026, 10, 14, 11, 7, 0), "hmi"))

        with patch("iot_core.devices.invt_gd20.start_allowed", return_value=True):
            device._apply_pending_command(client, conn, external_stop=False)
            device._apply_pending_command(client, conn, external_stop=False)

        self.assertEqual(client.writes, [])


class _SqlCursor:

    def __init__(self, log):

        self.log = log

    def __enter__(self):

        return self

    def __exit__(self, exc_type, exc, tb):

        return False

    def execute(self, sql, params=None):

        self.log.append((" ".join(sql.split()), params))


class _SqlConn:

    def __init__(self):

        self.log = []

    def cursor(self):

        return _SqlCursor(self.log)


def _sample(**overrides):

    values = {
        "pid_setpoint_kpa": 800.0,
        "pid_feedback_kpa": 790.0,
        "frequency_set_hz": 42.0,
        "frequency_actual_hz": 42.0,
        "output_current_a": 3.1,
        "output_voltage_v": 380.0,
        "dc_bus_voltage_v": 540.0,
        "motor_speed_rpm": 1400,
        "ai2_kpa": 800.0,
        "ai2_read_ok": True,
        "fault_code": 0,
        "fault_read_ok": True,
        "external_stop": False,
        "di_read_ok": True,
        "status_code": 3,
        "running": False,
        "status_read_ok": False,
    }
    values.update(overrides)
    return values


class Gd20PartialReadTest(unittest.TestCase):

    def setUp(self):

        self.device = InvtGd20Device(slave_id=100, device_cfg=_gd20_cfg())

    def test_missing_status_word_counts_as_offline(self):

        conn = _SqlConn()

        with patch.object(self.device, "_read_scaled", return_value=_sample(status_code=None, running=None)), \
             patch.object(self.device, "_apply_pending_command") as command, \
             patch.object(self.device, "_upsert_state") as upsert:
            result = self.device.execute(object(), conn, datetime(2026, 12, 4, 12, 0, 0))

        self.assertFalse(result)
        upsert.assert_not_called()
        command.assert_not_called()
        self.assertTrue(any("SET online = 0" in sql for sql, _ in conn.log))
        self.assertTrue(any("running = 0" in sql for sql, _ in conn.log))
        self.assertTrue(any("updated_ts = updated_ts" in sql for sql, _ in conn.log))

    def test_missing_ai2_is_written_empty(self):

        conn = _SqlConn()

        self.device._upsert_state(conn, _sample(ai2_kpa=None, ai2_read_ok=False))

        sql, params = conn.log[-1]
        columns = sql.split("(", 1)[1].split(")", 1)[0].split(", ")
        self.assertIn("ai2_kpa", columns)
        self.assertIsNone(params[columns.index("ai2_kpa")])

    def test_missing_fault_and_external_stop_are_written_empty(self):

        conn = _SqlConn()

        self.device._upsert_state(conn, _sample(
            fault_code=37,
            fault_read_ok=False,
            external_stop=True,
            di_read_ok=False,
        ))

        sql, params = conn.log[-1]
        columns = sql.split("(", 1)[1].split(")", 1)[0].split(", ")
        self.assertIn("fault_code", columns)
        self.assertIsNone(params[columns.index("fault_code")])
        self.assertIn("external_stop", columns)
        self.assertIsNone(params[columns.index("external_stop")])

        self.device._upsert_state(conn, _sample(
            fault_code=37,
            fault_read_ok=True,
            external_stop=True,
            di_read_ok=True,
        ))

        sql, params = conn.log[-1]
        columns = sql.split("(", 1)[1].split(")", 1)[0].split(", ")
        self.assertEqual(params[columns.index("fault_code")], 37)
        self.assertEqual(params[columns.index("external_stop")], 1)


class Gd20SetupTest(unittest.TestCase):

    def setUp(self):

        self.cfg = _gd20_cfg()
        self.device = InvtGd20Device(slave_id=100, device_cfg=self.cfg)

    def test_settings_list_the_boot_parameters(self):

        items = gd20_setup_items(self.cfg)

        self.assertEqual(
            [(item["parameter"], item["expected"], item["stop_only"]) for item in items],
            [
                ("P01.21", 0, False),
                ("P05.10", 8, False),
                ("P00.11", 50, False),
                ("P00.12", 50, False),
                ("P00.01", 2, True),
                ("P05.04", 6, True),
            ],
        )

    def test_setup_writes_only_words_that_differ_and_polarity_before_s4(self):

        bus = _SetupBus({
            0x2100: 3,
            0x0115: 1,
            0x050A: 0,
            0x000B: 100,
            0x000C: 50,
            0x0001: 2,
            0x0504: 0,
            0x0006: 0,
        })

        results = self.device.apply_setup(bus, frame_delay_s=0)

        self.assertEqual(
            bus.writes,
            [(0x0115, 0, 100), (0x050A, 8, 100), (0x000B, 50, 100), (0x0504, 6, 100)],
        )
        self.assertEqual(
            [item["action"] for item in results],
            ["WROTE", "WROTE", "WROTE", "SKIP", "SKIP", "WROTE"],
        )
        self.assertTrue(self.device._setup_done)
        self.assertNotIn(0x0006, [address for address, _value, _slave in bus.writes])

    def test_setup_skips_a_matching_drive(self):

        bus = _SetupBus({
            0x2100: 3,
            0x0115: 0,
            0x050A: 8,
            0x000B: 50,
            0x000C: 50,
            0x0001: 2,
            0x0504: 6,
        })

        results = self.device.apply_setup(bus, frame_delay_s=0)

        self.assertEqual(bus.writes, [])
        self.assertTrue(all(item["action"] == "SKIP" for item in results))
        self.assertTrue(self.device._setup_done)
        reads = len(bus.reads)
        self.assertEqual(self.device.apply_setup(bus, frame_delay_s=0), [])
        self.assertEqual(len(bus.reads), reads)

    def test_stop_only_parameters_wait_until_the_drive_stops(self):

        bus = _SetupBus({
            0x2100: 1,
            0x0115: 0,
            0x050A: 0,
            0x000B: 0,
            0x000C: 50,
            0x0001: 0,
            0x0504: 0,
        })

        running = self.device.apply_setup(bus, frame_delay_s=0, running=1)

        self.assertEqual(bus.writes, [(0x050A, 8, 100), (0x000B, 50, 100)])
        self.assertEqual(
            [item["action"] for item in running],
            ["SKIP", "WROTE", "WROTE", "SKIP", "DEFER", "DEFER"],
        )
        self.assertFalse(self.device._setup_done)

        bus.words[0x2100] = 3
        stopped = self.device.apply_setup(bus, frame_delay_s=0, running=0)

        self.assertEqual(
            bus.writes,
            [(0x050A, 8, 100), (0x000B, 50, 100), (0x0001, 2, 100), (0x0504, 6, 100)],
        )
        self.assertEqual(
            [item["action"] for item in stopped],
            ["SKIP", "SKIP", "SKIP", "SKIP", "WROTE", "WROTE"],
        )
        self.assertTrue(self.device._setup_done)


class Gd20SetpointSyncTest(unittest.TestCase):

    def setUp(self):

        cfg = _gd20_cfg()
        self.command = cfg["commands"]["pid_reference"]
        self.device = InvtGd20Device(slave_id=100, device_cfg=cfg)
        self.ts = datetime(2026, 10, 10, 10, 0, 0)

    def test_mismatch_is_written_on_the_first_cycle(self):

        client = _Client()
        written = self.device._apply_pending_setpoint(
            client,
            _Conn(("811", self.ts)),
            0,
        )

        raw = kpa_to_pid_raw(811, self.command)
        self.assertEqual(client.writes, [(0x2002, raw, 100)])
        self.assertEqual(written, 811.5)

    def test_quantized_readback_is_not_rewritten(self):

        client = _Client()
        written = self.device._apply_pending_setpoint(
            client,
            _Conn(("811", self.ts)),
            811.5,
        )

        self.assertEqual(client.writes, [])
        self.assertIsNone(written)

    def test_mismatch_is_retried_until_the_drive_matches(self):

        client = _Client()
        conn = _Conn(("811", self.ts))

        self.device._apply_pending_setpoint(client, conn, 0)
        self.device._apply_pending_setpoint(client, conn, 0)

        self.assertEqual(len(client.writes), 2)

    def test_stopped_drive_gets_the_setpoint_once(self):

        client = _Client()
        conn = _Conn(("811", self.ts))

        first = self.device._apply_pending_setpoint(client, conn, 0, running=0)
        second = self.device._apply_pending_setpoint(client, conn, 0, running=0)

        raw = kpa_to_pid_raw(811, self.command)
        self.assertEqual(client.writes, [(0x2002, raw, 100)])
        self.assertEqual(first, 811.5)
        self.assertEqual(second, 811.5)

    def test_new_hmi_value_is_written_while_stopped(self):

        client = _Client()

        self.device._apply_pending_setpoint(client, _Conn(("811", self.ts)), 0, running=0)
        later = self.ts + timedelta(minutes=1)
        self.device._apply_pending_setpoint(client, _Conn(("750", later)), 0, running=0)

        self.assertEqual(
            [value for _address, value, _slave in client.writes],
            [kpa_to_pid_raw(811, self.command), kpa_to_pid_raw(750, self.command)],
        )

    def test_same_second_setpoint_change_is_written_while_stopped(self):

        # updated_ts má len sekundy. Druhá hodnota v tej istej sekunde
        # nesmie ostať len v HMI, kým menič drží prvú.
        client = _Client()

        self.device._apply_pending_setpoint(client, _Conn(("800", self.ts)), 0, running=0)
        self.device._apply_pending_setpoint(client, _Conn(("900", self.ts)), 0, running=0)

        self.assertEqual(
            [value for _address, value, _slave in client.writes],
            [kpa_to_pid_raw(800, self.command), kpa_to_pid_raw(900, self.command)],
        )

    def test_lost_link_rewrites_the_stopped_setpoint(self):

        client = _Client()
        conn = _Conn(("811", self.ts))

        self.device._apply_pending_setpoint(client, conn, 0, running=0)
        self.device._set_offline(conn)
        self.device._apply_pending_setpoint(client, conn, 0, running=0)

        self.assertEqual(len(client.writes), 2)

    def test_running_mismatch_is_still_retried_after_a_stopped_write(self):

        client = _Client()
        conn = _Conn(("811", self.ts))

        self.device._apply_pending_setpoint(client, conn, 0, running=0)
        self.device._apply_pending_setpoint(client, conn, 0, running=1)
        self.device._apply_pending_setpoint(client, conn, 0, running=1)

        self.assertEqual(len(client.writes), 3)

    def test_missing_command_is_left_alone(self):

        client = _Client()
        written = self.device._apply_pending_setpoint(client, _Conn(None), 0)

        self.assertEqual(client.writes, [])
        self.assertIsNone(written)


class Gd20AliasVisibilityTest(unittest.TestCase):

    def test_na_alias_hides_the_card_row(self):

        cfg = {
            "invt_gd20": {
                "monitoring": {
                    "output_current": {"alias": "NA"},
                    "pid_setting": {
                        "alias": "pid_setpoint_percent",
                        "engineering_alias": "NA",
                    },
                },
                "commands": {
                    "pid_reference": {"alias": "pid_reference_command"},
                },
            }
        }

        visible = gd20_row_visible(cfg)

        self.assertFalse(visible["current"])
        self.assertFalse(visible["setpoint"])
        self.assertTrue(visible["setpoint_command"])
        self.assertTrue(visible["frequency"])


class _ModbusError:

    def __init__(self, exception_code, function_code):

        self.exception_code = exception_code
        self.function_code = function_code


class Gd20TestPlanSourceOrderTest(unittest.TestCase):

    def setUp(self):

        self.device = InvtGd20Device(slave_id=100, device_cfg=_gd20_cfg())
        self.rows = {
            "plan": "pump_test",
            "mode": "manual",
            "frequency": "0",
            "restore": "0",
            "saved_source": "",
        }

    def test_write_failure_keeps_the_exception_code(self):

        self.assertEqual(
            _modbus_write_detail(_ModbusError(3, 134)),
            "exception_code=3 function_code=134",
        )
        self.assertEqual(_modbus_write_detail(None), "")

    def _apply(self, running, frequency_results, source_ok=True):

        calls = []
        pending = iter(frequency_results)

        def write_frequency(client, hz):

            calls.append(("frequency", hz))
            return next(pending)

        def write_source(client, source):

            calls.append(("source", source))
            return source_ok

        with patch.object(self.device, "_test_plan_rows", return_value=self.rows), \
             patch.object(self.device, "_write_test_frequency", side_effect=write_frequency), \
             patch.object(self.device, "_write_frequency_source", side_effect=write_source):
            self.device._apply_test_plan(object(), _Conn(None), running)

        return calls

    def test_stopped_drive_switches_source_and_retries_frequency(self):

        calls = self._apply(0, [False, True])

        self.assertEqual(
            calls,
            [("frequency", "0"), ("source", 8), ("frequency", "0"), ("source", 8)],
        )

    def test_running_drive_keeps_the_source_when_frequency_is_rejected(self):

        calls = self._apply(1, [False])

        self.assertEqual(calls, [("frequency", "0")])

    def test_accepted_frequency_is_written_before_the_source(self):

        self.assertEqual(self._apply(0, [True]), [("frequency", "0"), ("source", 8)])
        self.assertEqual(self._apply(1, [True]), [("frequency", "0"), ("source", 8)])

    def test_stopped_drive_does_not_retry_frequency_when_the_source_stays(self):

        calls = self._apply(0, [False], source_ok=False)

        self.assertEqual(calls, [("frequency", "0"), ("source", 8)])


if __name__ == "__main__":
    unittest.main()
