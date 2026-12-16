"""Test plans selected on the service card. The master applies them."""

import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PLANS_PATH = ROOT / "config" / "test_plans.yaml"

PLAN = "test_plan"
MODE = "test_plan_mode"
FREQUENCY = "test_frequency_hz"
RESTORE = "test_plan_restore"
SOURCE = "test_frequency_source"
VALVE_HOLD = "valve_test_hold"
VALVE_SET = "valve_test_set_pct"
SET_READY = "test_plan_set_ready"
VALVE_MOVE = "valve_test_move"
SNAPSHOT = "test_plan_snapshot"
SEEN = "test_plan_seen"
SAVED_SOURCE = "test_plan_saved_source"
VALVE_RESTORE = "test_plan_valve_restore"
HOLD_AFTER = "test_plan_hold_after"
SEEN_MAX_AGE_S = 15

PID_SOURCE = 7
MANUAL_SOURCE = 8
SOURCE_ADDRESS = 0x0006
FREQUENCY_ADDRESS = 0x2001


def load_plans(path=None):

    raw = yaml.safe_load((path or PLANS_PATH).read_text(encoding="utf-8")) or {}
    plans = []

    for item in raw.get("plans") or []:
        if not isinstance(item, dict) or not item.get("id") or not item.get("name"):
            continue
        plans.append({
            "id": str(item["id"]),
            "name": str(item["name"]),
            "frequency_min_hz": float(item.get("frequency_min_hz", 0)),
            "frequency_max_hz": float(item.get("frequency_max_hz", 50)),
            "frequency_step_hz": float(item.get("frequency_step_hz", 0.5)),
            "valve_percent": float(item.get("valve_percent", 50)),
            "alarms": bool(item.get("alarms", False)),
            "kind": str(item.get("kind") or "pump"),
        })

    return plans


def find_plan(plan_id, path=None):

    for plan in load_plans(path):
        if plan["id"] == plan_id:
            return plan

    return None


def is_valve_plan(plan_id, path=None):

    plan = find_plan(plan_id, path)
    return bool(plan and plan.get("kind") == "valve")


def clamp_frequency(hz, low, high):

    hz = float(hz)

    if hz < low or hz > high:
        return None

    return hz


def frequency_word(hz):

    word = int(round(float(hz) * 100))

    if word < 0 or word > 65535:
        return None

    return word


def _value(row):

    if not row:
        return ""

    if isinstance(row, dict):
        return "" if row.get("value") is None else str(row.get("value"))

    return "" if row[0] is None else str(row[0])


def read_rows(db_conn):

    names = {
        "plan": PLAN,
        "mode": MODE,
        "frequency": FREQUENCY,
        "restore": RESTORE,
        "source": SOURCE,
        "saved_source": SAVED_SOURCE,
        "snapshot": SNAPSHOT,
        "seen": SEEN,
    }
    found = {key: "" for key in names}

    with db_conn.cursor() as cur:
        for key, parameter in names.items():
            cur.execute(
                "SELECT value FROM control_state WHERE parameter = %s",
                (parameter,),
            )
            found[key] = _value(cur.fetchone()).strip()

    return found


def _snap_piece(value, limit):

    return str(value if value is not None else "").strip().replace("|", "")[:limit]


def snapshot_text(data):

    """Krátky záznam. Stĺpec control.value má len 64 znakov, JSON sa tam nezmestí."""

    data = data or {}
    mode = str(data.get("em2rs_mode") or "AUTO").strip().upper()

    if mode not in ("MANUAL", "AUTO"):
        mode = "AUTO"

    run = _snap_piece(data.get("gd20_run"), 1)

    if run not in ("0", "1"):
        run = ""

    return "|".join((
        "v1",
        mode,
        _snap_piece(data.get("valve_pct"), 8),
        "1" if str(data.get("valve_hold") or "").strip() == "1" else "",
        run,
        _snap_piece(data.get("source"), 4),
        _snap_piece(data.get("frequency_hz"), 8),
        _snap_piece(data.get("setpoint_kpa"), 8),
    ))


def parse_snapshot(raw):

    text = str(raw or "").strip()

    if not text:
        return None

    if text.startswith("v1|"):
        parts = text.split("|")

        if len(parts) < 8:
            return None

        return {
            "em2rs_mode": parts[1],
            "valve_pct": parts[2],
            "valve_hold": parts[3],
            "gd20_run": parts[4],
            "source": parts[5],
            "frequency_hz": parts[6],
            "setpoint_kpa": parts[7],
        }

    try:
        data = json.loads(text)
    except (TypeError, json.JSONDecodeError):
        return None

    return data if isinstance(data, dict) else None


def seen_is_stale(raw, now, max_age_s=SEEN_MAX_AGE_S):

    try:
        age = float(now) - float(str(raw).strip())
    except (TypeError, ValueError):
        return True

    return age >= float(max_age_s)


def apply_restore(cur, data, source="test-plan"):

    """Zapíše stav spred karty a zatvorí plán. Frekvenciu dokončí master."""

    data = data or {}
    mode = str(data.get("em2rs_mode") or "AUTO").strip().upper()

    if mode not in ("MANUAL", "AUTO"):
        mode = "AUTO"

    percent = str(data.get("valve_pct") or "").strip()
    hold = "1" if str(data.get("valve_hold") or "").strip() == "1" else ""
    run = str(data.get("gd20_run") or "").strip()
    drive_source = str(data.get("source") or "").strip()
    setpoint = str(data.get("setpoint_kpa") or "").strip()
    frequency = str(data.get("frequency_hz") or "").strip()

    store(cur, PLAN, "", source)
    store(cur, SEEN, "", source)
    store(cur, SNAPSHOT, "", source)
    store(cur, "em2rs_mode", mode, source)

    if percent and mode == "MANUAL":
        store(cur, "em2rs_position_pct", percent, source)
        store(cur, VALVE_RESTORE, "1", source)
        store(cur, VALVE_HOLD, "1", source)
        store(cur, HOLD_AFTER, hold, source)
    else:
        store(cur, VALVE_RESTORE, "", source)
        store(cur, VALVE_HOLD, hold, source)
        store(cur, HOLD_AFTER, "", source)

    if drive_source == str(MANUAL_SOURCE):
        store(cur, MODE, "manual", source)
        store(cur, FREQUENCY, frequency, source)
        store(cur, RESTORE, "0", source)
        store(cur, SAVED_SOURCE, str(MANUAL_SOURCE), source)
    else:
        store(cur, MODE, "", source)
        store(cur, FREQUENCY, "", source)
        store(cur, RESTORE, "1", source)
        store(cur, SAVED_SOURCE, str(PID_SOURCE), source)

    if run in ("0", "1"):
        store(cur, "gd20_run", run, source)

    if setpoint:
        store(cur, "gd20_setpoint_kpa", setpoint, source)


def touch_seen(cur, now):

    cur.execute(
        """
        REPLACE INTO control_state (parameter, value, source)
        VALUES (%s, %s, 'hmi')
        """,
        (SEEN, str(now)),
    )


def store(cur, parameter, value, source="hmi"):

    cur.execute(
        """
        INSERT INTO control (parameter, value, source)
        VALUES (%s, %s, %s)
        """,
        (parameter, value, source),
    )
    cur.execute(
        """
        REPLACE INTO control_state (parameter, value, source)
        VALUES (%s, %s, %s)
        """,
        (parameter, value, source),
    )
