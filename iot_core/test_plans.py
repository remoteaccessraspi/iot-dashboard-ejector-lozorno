"""Test plans selected on the service card. The master applies them."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PLANS_PATH = ROOT / "config" / "test_plans.yaml"

PLAN = "test_plan"
MODE = "test_plan_mode"
FREQUENCY = "test_frequency_hz"
RESTORE = "test_plan_restore"
SOURCE = "test_frequency_source"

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
        })

    return plans


def find_plan(plan_id, path=None):

    for plan in load_plans(path):
        if plan["id"] == plan_id:
            return plan

    return None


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
