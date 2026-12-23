import asyncio
from contextlib import asynccontextmanager

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from pathlib import Path
from datetime import datetime, timedelta
import time

import math

import pymysql

from iot_core.alarms.book import AlarmBook, SqlRepo
from iot_core.billing import costs as openai_costs
from iot_core import hostinfo
from iot_core import thermal_power
from iot_core.core.config import load_config, load_hmi_secrets
from iot_core.ready import start_allowed
from iot_core.service_mode import RUN_SOURCE
from iot_core.devices.em2rs_556 import settle_remaining_s
from iot_core.manual_info import agent as manual_info_agent
from iot_core.setup import actions as setup_actions
from iot_core.setup import agent as setup_agent
from iot_core.setup import services as setup_services
from iot_core.setup import yaml_edit
from iot_core.setup.keys import check as setup_check
from iot_core.setup.keys import read_values as setup_values
from iot_core.hmi.session import (
    SERVICE_COOKIE,
    idle_seconds,
    mobile_user_agent,
    password_matches,
    read_session,
    session_secret,
    sign_session,
)
from iot_core.devices.invt_gd20 import (
    gd20_is_running,
    gd20_run_hours,
    gd20_sample_age_s,
    gd20_stability,
)


# --------------------------------------------------
# INIT
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent


@asynccontextmanager
async def _lifespan(app):

    stop = asyncio.Event()
    task = asyncio.create_task(openai_costs.loop(stop))
    info_task = asyncio.create_task(hostinfo.loop(stop))

    try:
        yield
    finally:
        stop.set()
        task.cancel()
        info_task.cancel()

        try:
            await task
        except asyncio.CancelledError:
            pass

        try:
            await info_task
        except asyncio.CancelledError:
            pass


app = FastAPI(lifespan=_lifespan)

app.mount(
    "/static",
    StaticFiles(directory=str(BASE_DIR / "static")),
    name="static"
)

templates = Jinja2Templates(
    directory=str(BASE_DIR / "templates")
)

_CARD_ALIAS_FALLBACK = {
    "ck_3083es_8ch": "CK-3083ES_8CH",
    "ck_7082e_8ch": "CK-7082E_8CH",
    "invt_gd20": "INVT GD20",
    "em2rs_556": "EM2RS-556",
}


def card_alias(device):

    section = current_cfg().get(device)

    if isinstance(section, dict):
        alias = str(section.get("alias") or "").strip()
        if alias:
            return alias

    return _CARD_ALIAS_FALLBACK.get(device, device)


templates.env.globals["card_alias"] = card_alias


def static_version(path, root=None):

    """Verzia pre ?v= z času zmeny súboru, aby kiosk po úprave nedržal starý JS/CSS."""

    try:
        return str((Path(root or BASE_DIR / "static") / path).stat().st_mtime_ns)
    except OSError:
        return "0"


templates.env.globals["static_version"] = static_version


# --------------------------------------------------
# LOAD CONFIG
# --------------------------------------------------

def current_cfg():
    return load_config()


_cfg = current_cfg()

_hmi_cfg = _cfg.get("hmi", {})
_refresh_ms = _hmi_cfg.get("refresh_ms", 2000)


# --------------------------------------------------
# DB CONNECT
# --------------------------------------------------

# Údaje sa čítajú pri každom spojení, aby rotácia hesla nevyžadovala restart.
def db_connect(cfg=None):

    db_cfg = (current_cfg() if cfg is None else cfg)["database"]

    return pymysql.connect(
        host=db_cfg["host"],
        port=int(db_cfg.get("port", 3307)),
        user=db_cfg["user"],
        password=db_cfg["password"],
        database=db_cfg["name"],
        autocommit=True,
        cursorclass=pymysql.cursors.DictCursor,
    )


# --------------------------------------------------
# CHANNEL UTIL
# --------------------------------------------------

def build_channel_cfg(prefix, cfg=None, ids=False):

    """Nápis na HMI je label. NA alebo prázdny label riadok skryje. ids sú interné name."""

    channels = (current_cfg() if cfg is None else cfg).get("channels", {})

    names = []
    units = []
    internal = []

    for i in range(1, 9):

        ch = channels.get(f"{prefix}{i}", {})
        name = ch.get("name", f"{prefix}{i}")

        internal.append(name)
        names.append(_hmi_label(ch))
        units.append(ch.get("unit", ""))

    if ids:
        return names, units, internal

    return names, units


def pick(row, prefix):

    if not row:
        return [None] * 8

    return [row.get(f"{prefix}{i}") for i in range(1, 9)]


def _hmi_label(channel):

    label = channel.get("label") if isinstance(channel, dict) else None

    if not isinstance(label, str) or _name_is_na(label):
        return "NA"

    return label.strip()


def _name_is_na(value):

    if not isinstance(value, str):
        return False

    text = value.strip().lower()
    return text == "" or text == "na"


def _register_hidden(reg):

    if not isinstance(reg, dict):
        return False

    if _name_is_na(reg.get("alias")):
        return True

    if "engineering_alias" in reg and _name_is_na(reg.get("engineering_alias")):
        return True

    return False


# Riadok karty GD20 a register, ktorého alias ho skrýva.
_GD20_CARD_ROWS = (
    ("setpoint", "monitoring", "pid_setting"),
    ("setpoint_command", "commands", "pid_reference"),
    ("pid_feedback", "monitoring", "pid_feedback"),
    ("ai2", "monitoring", "ai2"),
    ("frequency", "monitoring", "running_frequency"),
    ("frequency_set", "monitoring", "set_frequency"),
    ("current", "monitoring", "output_current"),
    ("voltage", "monitoring", "output_voltage"),
    ("dc_bus", "monitoring", "dc_bus_voltage"),
    ("speed", "monitoring", "motor_speed"),
)


def gd20_row_visible(cfg):

    gd20 = (cfg or {}).get("invt_gd20") or {}
    visible = {}

    for key, section, name in _GD20_CARD_ROWS:
        reg = ((gd20.get(section) or {}).get(name) or {})
        visible[key] = not _register_hidden(reg)

    return visible


# --------------------------------------------------
# SERVICE SESSION
# --------------------------------------------------

def service_idle_min():

    hmi = current_cfg().get("hmi") or {}

    return idle_seconds(hmi.get("service_idle_min", 30)) // 60


def service_active(request):

    secret = session_secret(load_hmi_secrets())

    if secret is None:
        return False

    return read_session(
        secret,
        request.cookies.get(SERVICE_COOKIE, ""),
        time.time(),
    ) is not None


def _apply_service_cookie(response):

    secret = session_secret(load_hmi_secrets())

    if secret is None:
        raise HTTPException(status_code=503, detail="service session is not configured")

    idle = service_idle_min() * 60
    response.set_cookie(
        SERVICE_COOKIE,
        sign_session(secret, int(time.time()) + idle),
        max_age=idle,
        httponly=True,
        samesite="lax",
        path="/",
    )


def _clear_service_cookie(response):

    response.delete_cookie(SERVICE_COOKIE, path="/")


def store_service_session(active):

    conn = None

    try:
        conn = db_connect()
        with conn.cursor() as cur:
            cur.execute(
                """
                REPLACE INTO control_state (parameter, value, source)
                VALUES ('hmi_service', %s, 'hmi')
                """,
                ("1" if active else "0",),
            )
    except Exception as e:
        print("service session:", e)
    finally:
        if conn:
            conn.close()


def _service_page(request):

    if service_active(request):
        return None

    return RedirectResponse(url="/", status_code=302)


def _service_api(request):

    if not service_active(request):
        raise HTTPException(status_code=401, detail="service session required")


def mobile_client(request):

    return mobile_user_agent(request.headers.get("user-agent"))


def _setup_api(request):

    _service_api(request)

    if mobile_client(request):
        raise HTTPException(status_code=403, detail="Setup is not available on a phone.")


templates.env.globals["service_active"] = service_active
templates.env.globals["service_idle_min"] = service_idle_min
templates.env.globals["mobile_client"] = mobile_client


# --------------------------------------------------
# ROUTES
# --------------------------------------------------

@app.get("/", response_class=HTMLResponse)
def monitor_home(request: Request):

    return templates.TemplateResponse(
        request,
        "home.html",
        {
            "refresh_ms": _refresh_ms,
        },
    )


@app.post("/api/hmi/service")
async def hmi_service_login(request: Request):

    try:
        body = await request.json()
    except Exception:
        body = None

    password = body.get("password") if isinstance(body, dict) else None

    if not password_matches(password, load_hmi_secrets()):
        raise HTTPException(status_code=401, detail="wrong password")

    response = JSONResponse({"status": "ok"})
    _apply_service_cookie(response)
    store_service_session(True)
    return response


@app.post("/api/hmi/logout")
def hmi_service_logout(request: Request):

    # Bez platnej cookie sa globálny servisný beh nerieši. Sám vyprší podľa service_idle_min.
    if service_active(request):
        store_service_session(False)
        _end_test_plan()
    response = JSONResponse({"status": "ok"})
    _clear_service_cookie(response)
    return response


@app.post("/api/hmi/activity")
def hmi_service_activity(request: Request):

    _service_api(request)
    store_service_session(True)
    response = JSONResponse({"status": "ok"})
    _apply_service_cookie(response)
    return response


@app.get("/api/hmi/session")
def hmi_service_session(request: Request):

    return {"service": service_active(request)}


@app.get("/ck-3083es", response_class=HTMLResponse)
def ck3083_page(request: Request):

    denied = _service_page(request)

    if denied:
        return denied

    return templates.TemplateResponse(
        request,
        "monitor.html",
        {
            "refresh_ms": _refresh_ms,
            "device": "ck3083",
            "model": card_alias("ck_3083es_8ch"),
        }
    )


@app.get("/ck-7082e", response_class=HTMLResponse)
def ck7082_page(request: Request):

    denied = _service_page(request)

    if denied:
        return denied

    return templates.TemplateResponse(
        request,
        "monitor.html",
        {
            "refresh_ms": _refresh_ms,
            "device": "ck7082",
            "model": card_alias("ck_7082e_8ch"),
        }
    )


# --------------------------------------------------
# TEST PLANS
# --------------------------------------------------

def _control_map(cur, names):

    found = {}

    for name in names:
        cur.execute(
            "SELECT value FROM control_state WHERE parameter = %s",
            (name,),
        )
        row = cur.fetchone()
        found[name] = "" if not row or row.get("value") is None else str(row.get("value")).strip()

    return found


def _capture_test_snapshot(cur):

    from iot_core.test_plans import FREQUENCY, MODE, SOURCE, VALVE_HOLD

    state = _control_map(cur, (SOURCE, "gd20_setpoint_kpa", MODE, FREQUENCY, VALVE_HOLD, "em2rs_mode"))
    cfg = current_cfg()
    valve_id = int((cfg.get("em2rs_556") or {}).get("slave_id", 31))
    drive_id = int((cfg.get("invt_gd20") or {}).get("slave_id", 100))
    full = int((((cfg.get("em2rs_556") or {}).get("valve") or {}).get("full_travel_steps") or 0))
    valve = {}
    drive = {}

    cur.execute(
        """
        SELECT mode, actual_position_steps
        FROM em2rs_556_state
        WHERE device_id = %s
        """,
        (valve_id,),
    )
    valve = cur.fetchone() or {}
    cur.execute(
        """
        SELECT running, frequency_set_hz
        FROM invt_gd20_state
        WHERE device_id = %s
        """,
        (drive_id,),
    )
    drive = cur.fetchone() or {}

    mode = str((valve or {}).get("mode") or state["em2rs_mode"] or "AUTO").strip().upper()
    steps = (valve or {}).get("actual_position_steps")
    percent = ""

    if full > 0 and steps is not None:
        percent = format(round(int(steps) * 100 / full, 1), "g")

    run = ""

    if drive and drive.get("running") is not None:
        run = "1" if int(drive.get("running") or 0) else "0"

    source = state[SOURCE] or "7"
    frequency = state[FREQUENCY]

    if source == "8" and not frequency and drive.get("frequency_set_hz") is not None:
        frequency = format(float(drive.get("frequency_set_hz")), "g")

    return {
        "em2rs_mode": mode if mode in ("MANUAL", "AUTO") else "AUTO",
        "valve_pct": percent,
        "valve_hold": "1" if state[VALVE_HOLD] == "1" else "",
        "gd20_run": run,
        "source": source,
        "frequency_hz": frequency,
        "setpoint_kpa": state["gd20_setpoint_kpa"],
    }


def _end_test_plan():

    from iot_core.test_plans import (
        FREQUENCY,
        MODE,
        PLAN,
        RESTORE,
        SNAPSHOT,
        apply_restore,
        parse_snapshot,
        store,
    )

    conn = None

    try:
        conn = db_connect()
        with conn.cursor() as cur:
            current = _control_map(cur, (PLAN, SNAPSHOT))
            saved = parse_snapshot(current[SNAPSHOT])
            if saved is not None:
                apply_restore(cur, saved)
                return
            if not current[PLAN]:
                return
            store(cur, PLAN, "")
            store(cur, MODE, "")
            store(cur, FREQUENCY, "")
            store(cur, RESTORE, "1")
            store(cur, "gd20_run", "0")
            store(cur, "em2rs_mode", "AUTO")
    except Exception as exc:
        print("test plan end:", exc)
    finally:
        if conn:
            conn.close()


@app.get("/test-plans", response_class=HTMLResponse)
def test_plans_page(request: Request):

    denied = _service_page(request)

    if denied:
        return denied

    return templates.TemplateResponse(
        request,
        "test_plans.html",
        {"refresh_ms": _refresh_ms},
    )


@app.get("/thermal", response_class=HTMLResponse)
def thermal_page(request: Request):

    denied = _service_page(request)

    if denied:
        return denied

    return templates.TemplateResponse(
        request,
        "thermal.html",
        {"refresh_ms": _refresh_ms},
    )


@app.get("/api/test-plans")
def test_plans_status(request: Request):

    _service_api(request)

    from iot_core.test_plans import (
        FREQUENCY,
        MODE,
        PLAN,
        RESTORE,
        SNAPSHOT,
        SET_READY,
        SOURCE,
        VALVE_SET,
        load_plans,
        touch_seen,
    )

    plans = load_plans()
    conn = None

    try:
        conn = db_connect()
        with conn.cursor() as cur:
            state = _control_map(cur, (
                PLAN, MODE, FREQUENCY, RESTORE, SOURCE, SNAPSHOT, VALVE_SET, SET_READY,
                "gd20_setpoint_kpa",
            ))
            if state[SNAPSHOT]:
                touch_seen(cur, time.time())
            gd20_id = int((current_cfg().get("invt_gd20") or {}).get("slave_id", 100))
            cur.execute(
                """
                SELECT online, running, external_stop, frequency_actual_hz, frequency_set_hz, ai2_kpa
                FROM invt_gd20_state
                WHERE device_id = %s
                """,
                (gd20_id,),
            )
            drive = cur.fetchone() or {}
            valve_id = int((current_cfg().get("em2rs_556") or {}).get("slave_id", 31))
            cur.execute(
                """
                SELECT mode, requested_position_pct, actual_position_steps, motion_phase, position_valid
                FROM em2rs_556_state
                WHERE device_id = %s
                """,
                (valve_id,),
            )
            valve = cur.fetchone() or {}
    except Exception as exc:
        raise HTTPException(status_code=500, detail="test plan status was not read") from exc
    finally:
        if conn:
            conn.close()

    full = int(((current_cfg().get("em2rs_556") or {}).get("valve") or {}).get("full_travel_steps") or 0)
    steps = valve.get("actual_position_steps")
    actual_pct = None

    if full > 0 and steps is not None:
        actual_pct = round(int(steps) * 100 / full, 1)

    active = next((plan for plan in plans if plan["id"] == state[PLAN]), None)
    low, high = _gd20_setpoint_limits()
    monitoring = (current_cfg().get("invt_gd20") or {}).get("monitoring") or {}
    pressure_alias = (monitoring.get("ai2") or {}).get("alias") or "p_gen_prim_from_frq"

    return {
        "plans": plans,
        "active": active,
        "mode": state[MODE],
        "frequency_hz": state[FREQUENCY],
        "restore": state[RESTORE] == "1",
        "frequency_source": state[SOURCE],
        "setpoint_kpa": state["gd20_setpoint_kpa"],
        "setpoint_min": low,
        "setpoint_max": high,
        "drive_online": int(drive.get("online") or 0),
        "drive_running": int(drive.get("running") or 0),
        "external_stop": int(drive.get("external_stop") or 0),
        "frequency_actual_hz": drive.get("frequency_actual_hz"),
        "frequency_set_hz": drive.get("frequency_set_hz"),
        "pressure_alias": pressure_alias,
        "pressure_kpa": drive.get("ai2_kpa"),
        "valve_mode": valve.get("mode"),
        "set_ready": state[SET_READY] == "1",
        "valve_set_pct": state[VALVE_SET],
        "valve_target_pct": valve.get("requested_position_pct"),
        "valve_actual_pct": actual_pct,
        "valve_phase": valve.get("motion_phase"),
        "valve_position_valid": int(valve.get("position_valid") or 0),
    }


@app.post("/api/test-plans/confirm")
async def test_plans_confirm(request: Request):

    _service_api(request)

    from iot_core.test_plans import (
        FREQUENCY,
        MODE,
        PLAN,
        RESTORE,
        SEEN,
        SNAPSHOT,
        SET_READY,
        VALVE_HOLD,
        find_plan,
        snapshot_text,
        store,
    )

    body = await request.json()
    plan = find_plan(str((body or {}).get("id") or "").strip())

    if plan is None:
        raise HTTPException(status_code=400, detail="unknown test plan")

    conn = None

    try:
        conn = db_connect()
        with conn.cursor() as cur:
            current = _control_map(cur, (PLAN, SNAPSHOT, FREQUENCY))
            if not current[SNAPSHOT]:
                store(cur, SEEN, str(time.time()))
                store(cur, SNAPSHOT, snapshot_text(_capture_test_snapshot(cur)))
            store(cur, PLAN, plan["id"])
            store(cur, RESTORE, "0")
            store(cur, SET_READY, "")
            if plan.get("kind") == "valve":
                store(cur, "em2rs_mode", "MANUAL")
                store(cur, VALVE_HOLD, "1")
            else:
                store(cur, MODE, "manual")
                if not str(current[FREQUENCY] or "").strip():
                    store(cur, FREQUENCY, "0")
    except HTTPException:
        raise
    except Exception as exc:
        print("test plan confirm:", exc)
        raise HTTPException(status_code=500, detail="test plan was not stored") from exc
    finally:
        if conn:
            conn.close()

    return {"status": "ok", "id": plan["id"]}


@app.post("/api/test-plans/mode")
async def test_plans_mode(request: Request):

    _service_api(request)

    from iot_core.test_plans import FREQUENCY, MODE, PLAN, store

    body = await request.json()
    mode = str((body or {}).get("mode") or "").strip().lower()

    if mode not in ("manual", "automatic"):
        raise HTTPException(status_code=400, detail="mode must be manual or automatic")

    conn = None

    try:
        conn = db_connect()
        with conn.cursor() as cur:
            current = _control_map(cur, (PLAN,))
            if not current[PLAN]:
                raise HTTPException(status_code=409, detail="no test plan is active")
            store(cur, MODE, mode)
            # Manual vždy začína na 0 Hz. Automatic frekvenčný príkaz zahodí.
            store(cur, FREQUENCY, "0" if mode == "manual" else "")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail="test plan mode was not stored") from exc
    finally:
        if conn:
            conn.close()

    return {"status": "ok", "mode": mode}


@app.post("/api/test-plans/frequency")
async def test_plans_frequency(request: Request):

    _service_api(request)

    from iot_core.test_plans import FREQUENCY, MODE, PLAN, SET_READY, clamp_frequency, find_plan, store

    body = await request.json()
    hz = (body or {}).get("hz")

    if isinstance(hz, bool) or not isinstance(hz, (int, float)) or not math.isfinite(float(hz)):
        raise HTTPException(status_code=400, detail="hz must be a number")

    conn = None

    try:
        conn = db_connect()
        with conn.cursor() as cur:
            current = _control_map(cur, (PLAN, MODE))
            plan = find_plan(current[PLAN])
            if plan is None or current[MODE] != "manual":
                raise HTTPException(status_code=409, detail="manual frequency is not active")
            chosen = clamp_frequency(hz, plan["frequency_min_hz"], plan["frequency_max_hz"])
            if chosen is None:
                raise HTTPException(
                    status_code=400,
                    detail=f"hz must be {plan['frequency_min_hz']:g}..{plan['frequency_max_hz']:g}",
                )
            store(cur, FREQUENCY, format(chosen, "f").rstrip("0").rstrip(".") or "0")
            store(cur, SET_READY, "1")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail="frequency was not stored") from exc
    finally:
        if conn:
            conn.close()

    return {"status": "ok", "hz": chosen}


@app.post("/api/test-plans/valve")
async def test_plans_valve(request: Request):

    _service_api(request)

    from iot_core.test_plans import PLAN, SET_READY, VALVE_HOLD, VALVE_SET, is_valve_plan, store

    body = await request.json()
    percent = (body or {}).get("position_pct")

    if isinstance(percent, bool) or not isinstance(percent, (int, float)):
        raise HTTPException(status_code=400, detail="position_pct must be a number")

    percent = float(percent)

    if not math.isfinite(percent) or percent < 0 or percent > 100:
        raise HTTPException(status_code=400, detail="position_pct must be 0..100")

    conn = None

    try:
        conn = db_connect()
        with conn.cursor() as cur:
            current = _control_map(cur, (PLAN,))
            if not is_valve_plan(current[PLAN]):
                raise HTTPException(status_code=409, detail="valve test is not active")
            value = format(percent, "f").rstrip("0").rstrip(".") or "0"
            store(cur, "em2rs_mode", "MANUAL")
            store(cur, VALVE_SET, value)
            store(cur, VALVE_HOLD, "1")
            store(cur, SET_READY, "1")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail="valve position was not stored") from exc
    finally:
        if conn:
            conn.close()

    return {"status": "ok", "position_pct": percent}


@app.post("/api/test-plans/valve/run")
def test_plans_valve_run(request: Request):

    _service_api(request)

    from iot_core.test_plans import PLAN, SET_READY, VALVE_HOLD, VALVE_MOVE, VALVE_SET, is_valve_plan, store

    conn = None

    try:
        conn = db_connect()
        with conn.cursor() as cur:
            current = _control_map(cur, (PLAN, VALVE_SET, SET_READY))
            if not is_valve_plan(current[PLAN]):
                raise HTTPException(status_code=409, detail="valve test is not active")
            percent = current[VALVE_SET]
            if percent == "" or current[SET_READY] != "1":
                raise HTTPException(status_code=409, detail="set the position first")
            store(cur, "em2rs_mode", "MANUAL")
            store(cur, "em2rs_position_pct", percent)
            store(cur, VALVE_MOVE, "run")
            store(cur, VALVE_HOLD, "1")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail="valve run was not stored") from exc
    finally:
        if conn:
            conn.close()

    return {"status": "ok", "position_pct": percent}


@app.post("/api/test-plans/valve/stop")
def test_plans_valve_stop(request: Request):

    _service_api(request)

    from iot_core.test_plans import PLAN, VALVE_MOVE, is_valve_plan, store

    conn = None

    try:
        conn = db_connect()
        with conn.cursor() as cur:
            current = _control_map(cur, (PLAN,))
            if not is_valve_plan(current[PLAN]):
                raise HTTPException(status_code=409, detail="valve test is not active")
            store(cur, VALVE_MOVE, "stop")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail="valve stop was not stored") from exc
    finally:
        if conn:
            conn.close()

    return {"status": "ok"}


@app.post("/api/test-plans/leave")
def test_plans_leave(request: Request):

    _service_api(request)
    _end_test_plan()
    return {"status": "ok"}


@app.post("/api/test-plans/end")
def test_plans_end(request: Request):

    _service_api(request)
    _end_test_plan()
    return {"status": "ok"}


# --------------------------------------------------
# GRAPH PAGE
# --------------------------------------------------

@app.get("/graph", response_class=HTMLResponse)
def graph_page(request: Request):

    t_names, t_units = build_channel_cfg("t")
    p_names, p_units = build_channel_cfg("p")
    cfg = current_cfg()
    monitoring = (cfg.get("invt_gd20") or {}).get("monitoring") or {}
    visible = gd20_row_visible(cfg)
    ai2_label = (monitoring.get("ai2") or {}).get("alias") or "p_gen_prim_from_frq"
    pid_label = (monitoring.get("pid_feedback") or {}).get("engineering_alias") or "pid_feedback_kpa"
    pressure = (cfg.get("invt_gd20") or {}).get("pressure") or {}

    return templates.TemplateResponse(
        request,
        "graph.html",
        {
            "t_names": t_names,
            "t_units": t_units,
            "p_names": p_names,
            "p_units": p_units,
            "ai2_label": ai2_label,
            "pid_label": pid_label,
            "gd20_min_kpa": pressure.get("min_kpa", 0),
            "gd20_max_kpa": pressure.get("max_kpa", 1500),
            "show_gd20_ai2": visible["ai2"],
            "show_gd20_pid": visible["pid_feedback"],
        }
    )


# --------------------------------------------------
# GD20 PAGE
# --------------------------------------------------

@app.get("/gd20", response_class=HTMLResponse)
def gd20_page(request: Request):

    denied = _service_page(request)

    if denied:
        return denied

    setpoint_min, setpoint_max = _gd20_setpoint_limits()

    return templates.TemplateResponse(
        request,
        "gd20.html",
        {
            "refresh_ms": _refresh_ms,
            "setpoint_min": setpoint_min,
            "setpoint_max": setpoint_max,
        }
    )


# --------------------------------------------------
# API MONITOR
# --------------------------------------------------

@app.get("/api/latest")
def api_latest(request: Request):

    cfg = current_cfg()
    db_ok = True
    ready = False
    conn = None
    gd20_row = None
    em2rs_row = None
    em2rs_sample_ts = None

    try:

        conn = db_connect(cfg)

        with conn.cursor() as cur:

            cur.execute("SELECT * FROM temperature ORDER BY id DESC LIMIT 1")
            trow = cur.fetchone() or {}

            cur.execute("SELECT * FROM current_loop ORDER BY id DESC LIMIT 1")
            irow = cur.fetchone() or {}

            cur.execute("SELECT * FROM conversion_table ORDER BY id DESC LIMIT 1")
            prow = cur.fetchone() or {}

            cur.execute("SELECT ts FROM temperature ORDER BY id DESC LIMIT 1")
            r = cur.fetchone()
            t_last = r["ts"] if r else None

            cur.execute("SELECT ts FROM current_loop ORDER BY id DESC LIMIT 1")
            r = cur.fetchone()
            i_last = r["ts"] if r else None

            gd20_id = int((cfg.get("invt_gd20") or {}).get("slave_id", 100))
            cur.execute(
                "SELECT * FROM invt_gd20_state WHERE device_id = %s",
                (gd20_id,),
            )
            gd20_row = cur.fetchone()

            cur.execute(
                "SELECT value FROM control_state WHERE parameter = %s",
                ("gd20_setpoint_kpa",),
            )
            cmd = cur.fetchone()
            gd20_setpoint_command = None if cmd is None else cmd["value"]

            cur.execute(
                "SELECT value FROM control_state WHERE parameter = %s",
                ("gd20_temp_recover",),
            )
            temp_recover = cur.fetchone()
            cur.execute(
                "SELECT value FROM control_state WHERE parameter = %s",
                ("gd20_valve_recover",),
            )
            valve_recover = cur.fetchone()
            gd20_recovering, gd20_recovery_kind = gd20_recovery(
                None if temp_recover is None else temp_recover["value"],
                None if valve_recover is None else valve_recover["value"],
            )

            cur.execute(
                "SELECT value FROM control_state WHERE parameter = %s",
                ("em2rs_p7_setpoint_kpa",),
            )
            em2rs_cmd = cur.fetchone()
            em2rs_setpoint_command = None if em2rs_cmd is None else em2rs_cmd["value"]

            em2rs_id = int((cfg.get("em2rs_556") or {}).get("slave_id", 31))
            cur.execute(
                "SELECT * FROM em2rs_556_state WHERE device_id = %s",
                (em2rs_id,),
            )
            em2rs_row = cur.fetchone()

            cur.execute("SELECT ts FROM em2rs_556 ORDER BY id DESC LIMIT 1")
            sample = cur.fetchone()
            em2rs_sample_ts = sample["ts"] if sample else None

        try:
            ready = start_allowed(conn, cfg)
        except Exception as e:
            print("start check:", e)
            ready = False

    except:

        db_ok = False
        trow = {}
        irow = {}
        prow = {}
        t_last = None
        i_last = None
        gd20_row = None
        gd20_setpoint_command = None
        gd20_recovering = 0
        gd20_recovery_kind = None
        em2rs_setpoint_command = None
        em2rs_row = None
        em2rs_sample_ts = None

    finally:

        if conn:
            conn.close()

    t_names, t_units, t_ids = build_channel_cfg("t", cfg, ids=True)
    i_names, i_units = build_channel_cfg("i", cfg)
    p_names, p_units = build_channel_cfg("p", cfg)

    gd20 = gd20_payload(gd20_row, gd20_setpoint_command, cfg)

    if gd20 is not None:
        gd20["recovering"] = gd20_recovering
        gd20["recovery"] = gd20_recovery_kind

    # Tepelné výkony sa zobrazujú len v service mode, mimo neho sa nevracajú.
    power = None

    if service_active(request):
        power = thermal_power.compute(
            trow,
            prow,
            datetime.now(),
            None if gd20 is None else gd20.get("running"),
            thermal_power.with_live_settings(cfg),
            float((cfg.get("modbus") or {}).get("poll_period_s", 5)),
        )

    return {

        "server_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "refresh_ms": _refresh_ms,
        "db_status": "OK" if db_ok else "ERR",
        "ssh_connected": hostinfo.ssh_connected(),
        "host": hostinfo.cpu_stats(),

        "t": pick(trow, "t"),
        "i": pick(irow, "i"),
        "p": pick(prow, "p"),

        "t_names": t_names,
        "t_ids": t_ids,
        "t_units": t_units,

        "i_names": i_names,
        "i_units": i_units,

        "p_names": p_names,
        "p_units": p_units,

        "t_last_db": t_last.strftime("%Y-%m-%d %H:%M:%S") if t_last else None,
        "ready": ready,
        "i_last_db": i_last.strftime("%Y-%m-%d %H:%M:%S") if i_last else None,

        "gd20": gd20,
        "power": power,
        "em2rs": _em2rs_with_gd20(
            em2rs_payload(em2rs_row, em2rs_sample_ts, em2rs_setpoint_command, cfg),
            gd20_row,
            cfg,
        ),
    }


def _em2rs_with_gd20(payload, gd20_row, cfg=None):

    if payload is None:
        return None

    if cfg is None:
        cfg = current_cfg()

    gd20_cfg = cfg.get("invt_gd20") or {}
    em2rs_cfg = cfg.get("em2rs_556") or {}
    trim = ((em2rs_cfg.get("valve") or {}).get("p7_trim") or {})
    max_age_s = ((gd20_cfg.get("stability") or {}).get("max_age_s", 10))
    updated = None if gd20_row is None else gd20_row.get("updated_ts")
    stable, error = gd20_stability(
        None if gd20_row is None else gd20_row.get("pid_setpoint_kpa"),
        None if gd20_row is None else gd20_row.get("pid_feedback_kpa"),
        trim.get("invt_tolerance_kpa"),
        None if gd20_row is None else gd20_row.get("running"),
        None if gd20_row is None else gd20_row.get("online"),
        gd20_sample_age_s(updated, datetime.now()),
        max_age_s,
    )
    payload["gd20_stable"] = 1 if stable else 0
    payload["gd20_error_kpa"] = error
    payload["gd20_running"] = _gd20_running_flag(gd20_row, gd20_cfg, max_age_s)

    return payload


def _gd20_running_flag(row, gd20_cfg, max_age_s):

    if row is None or not row.get("online"):
        return None

    age = gd20_sample_age_s(row.get("updated_ts"), datetime.now())
    fresh = age is not None and max_age_s is not None and age <= float(max_age_s)

    if not fresh:
        return None

    running_values = (
        ((gd20_cfg.get("monitoring") or {}).get("status_word") or {}).get("running_values")
        or (1, 2)
    )
    known = gd20_is_running(row.get("status_code"), running_values)

    if known is None:
        return None

    return 1 if known else 0


def _num(value):

    if value is None:
        return None

    return float(value)


def gd20_recovery(temp_value, valve_value):

    if str(temp_value or "") == "1":
        return 1, "temperature"

    if str(valve_value or "") in ("break", "start"):
        return 1, "valve"

    return 0, None


def gd20_payload(row, setpoint_command=None, cfg=None):

    if not row:
        return None

    updated = row.get("updated_ts")
    if cfg is None:
        cfg = current_cfg()
    gd20_cfg = cfg.get("invt_gd20") or {}
    monitoring = gd20_cfg.get("monitoring") or {}
    ai2_alias = (monitoring.get("ai2") or {}).get("alias") or "p_gen_prim_from_frq"
    max_age_s = (gd20_cfg.get("stability") or {}).get("max_age_s", 10)
    age = gd20_sample_age_s(updated, datetime.now())
    # Po výpadku _set_offline necháva starý riadok. HMI nesmie ukázať starý RUN/FAULT/S4.
    live = (
        int(row.get("online") or 0) == 1
        and age is not None
        and max_age_s is not None
        and age <= float(max_age_s)
    )

    return {
        "device_id": int(row["device_id"]),
        "online": int(row["online"]),
        "running": None if not live else int(row["running"]),
        "run_hours": gd20_run_hours(row.get("run_seconds")),
        "external_stop": None if (not live or row.get("external_stop") is None) else int(row["external_stop"]),
        "fault_code": None if (not live or row["fault_code"] is None) else int(row["fault_code"]),
        "pid_setpoint_kpa": None if not live else _num(row["pid_setpoint_kpa"]),
        "setpoint_command_kpa": _num(setpoint_command),
        "pid_feedback_kpa": None if not live else _num(row["pid_feedback_kpa"]),
        "ai2_alias": ai2_alias,
        "ai2_kpa": None if not live else _num(row["ai2_kpa"]),
        "visible": gd20_row_visible(cfg),
        "frequency_set_hz": None if not live else _num(row["frequency_set_hz"]),
        "frequency_actual_hz": None if not live else _num(row["frequency_actual_hz"]),
        "output_current_a": None if not live else _num(row["output_current_a"]),
        "output_voltage_v": None if not live else _num(row["output_voltage_v"]),
        "dc_bus_voltage_v": None if not live else _num(row["dc_bus_voltage_v"]),
        "motor_speed_rpm": None if (not live or row["motor_speed_rpm"] is None) else int(row["motor_speed_rpm"]),
        "updated_ts": updated.strftime("%Y-%m-%d %H:%M:%S") if updated else None,
    }


@app.post("/api/gd20/command")
async def gd20_command(request: Request):

    body = await request.json()
    run = body.get("run")

    if not isinstance(run, bool):
        raise HTTPException(status_code=400, detail="run must be boolean")

    service_run = run and body.get("service") is True

    if service_run and not service_active(request):
        raise HTTPException(status_code=401, detail="service session required")

    value = "1" if run else "0"
    source = RUN_SOURCE if service_run else "hmi"
    conn = None

    try:

        conn = db_connect()

        with conn.cursor() as cur:

            if run and body.get("test_plan") is True:
                from iot_core.test_plans import PLAN, SET_READY, is_valve_plan

                current = _control_map(cur, (PLAN, SET_READY))
                if is_valve_plan(current[PLAN]) or not current[PLAN] or current[SET_READY] != "1":
                    raise HTTPException(status_code=409, detail="set the frequency first")

            if run:
                gd20_id = int((current_cfg().get("invt_gd20") or {}).get("slave_id", 100))
                cur.execute(
                    """
                    SELECT online, external_stop
                    FROM invt_gd20_state
                    WHERE device_id = %s
                    """,
                    (gd20_id,),
                )
                state = cur.fetchone()
                # Staré S4 po výpadku meniča nesmie blokovať RUN; berieme len online riadok.
                if state and int(state.get("online") or 0) == 1 and int(state.get("external_stop") or 0) == 1:
                    raise HTTPException(status_code=409, detail="external stop is active")

                if not service_run:
                    if AlarmBook(SqlRepo()).blocks(conn):
                        raise HTTPException(status_code=409, detail="alarm inhibits run")

                    if not start_allowed(conn, current_cfg()):
                        raise HTTPException(status_code=409, detail="temperatures are not ready")
                else:
                    cur.execute(
                        """
                        REPLACE INTO control_state (parameter, value, source)
                        VALUES ('gd20_temp_recover', '0', 'service')
                        """
                    )
                    cur.execute(
                        """
                        REPLACE INTO control_state (parameter, value, source)
                        VALUES ('gd20_valve_recover', '0', 'service')
                        """
                    )

            cur.execute(
                """
                INSERT INTO control (parameter, value, source)
                VALUES (%s, %s, %s)
                """,
                ("gd20_run", value, source),
            )
            cur.execute(
                """
                REPLACE INTO control_state (parameter, value, source)
                VALUES (%s, %s, %s)
                """,
                ("gd20_run", value, source),
            )

    except HTTPException:
        raise

    except Exception as e:

        raise HTTPException(status_code=500, detail="command was not stored") from e

    finally:

        if conn:
            conn.close()

    return {"status": "ok", "run": 1 if run else 0}


def _gd20_setpoint_limits():

    command = (
        (current_cfg().get("invt_gd20") or {})
        .get("commands", {})
        .get("pid_reference")
        or {}
    )

    return (
        float(command.get("engineering_min", 0)),
        float(command.get("engineering_max", 1500)),
    )


@app.post("/api/gd20/setpoint")
async def gd20_setpoint(request: Request):

    _service_api(request)
    body = await request.json()
    setpoint = body.get("setpoint_kpa")

    if isinstance(setpoint, bool) or not isinstance(setpoint, (int, float)):
        raise HTTPException(status_code=400, detail="setpoint_kpa must be a number")

    setpoint = float(setpoint)

    if not math.isfinite(setpoint):
        raise HTTPException(status_code=400, detail="setpoint_kpa must be a number")

    low, high = _gd20_setpoint_limits()

    if setpoint < low or setpoint > high:
        raise HTTPException(
            status_code=400,
            detail=f"setpoint_kpa must be {low:g}..{high:g}",
        )

    value = format(setpoint, "f").rstrip("0").rstrip(".") or "0"
    conn = None

    try:

        conn = db_connect()

        with conn.cursor() as cur:

            cur.execute(
                """
                INSERT INTO control (parameter, value, source)
                VALUES (%s, %s, 'hmi')
                """,
                ("gd20_setpoint_kpa", value),
            )
            cur.execute(
                """
                REPLACE INTO control_state (parameter, value, source)
                VALUES (%s, %s, 'hmi')
                """,
                ("gd20_setpoint_kpa", value),
            )

    except Exception as e:

        raise HTTPException(status_code=500, detail="setpoint was not stored") from e

    finally:

        if conn:
            conn.close()

    return {"status": "ok", "setpoint_kpa": setpoint}


def _p7_setpoint_limits():

    channel = (
        (current_cfg().get("conversion") or {})
        .get("channels", {})
        .get("p7")
        or {}
    )

    return float(channel.get("a", 0)), float(channel.get("b", 220))


def em2rs_payload(row, sample_ts=None, setpoint_command=None, cfg=None):

    if not row:
        return None

    if cfg is None:
        cfg = current_cfg()

    full = int(
        ((cfg.get("em2rs_556") or {}).get("valve") or {}).get("full_travel_steps") or 0
    )
    actual = row.get("actual_position_steps")
    updated = row.get("updated_ts")
    actual_pct = None if actual is None or not full else actual * 100.0 / full

    return {
        "device_id": int(row["device_id"]),
        "online": int(row["online"]),
        "mode": row.get("mode") or "MANUAL",
        "setpoint_command_kpa": _num(setpoint_command),
        "requested_position_pct": _num(row.get("requested_position_pct")),
        "requested_position_steps": None if row.get("requested_position_steps") is None else int(row["requested_position_steps"]),
        "actual_position_steps": None if actual is None else int(actual),
        "actual_position_pct": actual_pct,
        "expected_delta_steps": None if row.get("expected_delta_steps") is None else int(row["expected_delta_steps"]),
        "actual_delta_steps": None if row.get("actual_delta_steps") is None else int(row["actual_delta_steps"]),
        "position_check": row.get("position_check"),
        "running": int(row.get("running") or 0),
        "alarm": int(row.get("alarm") or 0),
        "alarm_text": row.get("alarm_text"),
        "motion_phase": row.get("motion_phase"),
        "trim_settle_remaining_s": (
            settle_remaining_s(row.get("trim_settle_deadline"), time.time())
            if row.get("motion_phase") == "TRIM_SETTLE"
            else None
        ),
        "position_valid": int(row.get("position_valid") or 0),
        "updated_ts": updated.strftime("%Y-%m-%d %H:%M:%S") if updated else None,
        "sample_ts": sample_ts.strftime("%Y-%m-%d %H:%M:%S") if sample_ts else None,
    }


def _store_control(parameter, value):

    conn = None

    try:

        conn = db_connect()

        with conn.cursor() as cur:

            cur.execute(
                """
                INSERT INTO control (parameter, value, source)
                VALUES (%s, %s, 'hmi')
                """,
                (parameter, value),
            )
            cur.execute(
                """
                REPLACE INTO control_state (parameter, value, source)
                VALUES (%s, %s, 'hmi')
                """,
                (parameter, value),
            )

    except Exception as e:

        raise HTTPException(status_code=500, detail="command was not stored") from e

    finally:

        if conn:
            conn.close()


def _em2rs_blocks_motion():

    cfg = current_cfg()
    em2rs_cfg = cfg.get("em2rs_556") or {}
    gd20_cfg = cfg.get("invt_gd20") or {}
    device_id = int(em2rs_cfg.get("slave_id", 31))
    conn = None
    gd20_row = None

    try:

        conn = db_connect()

        with conn.cursor() as cur:

            cur.execute(
                """
                SELECT mode, running, alarm, position_valid, online
                FROM em2rs_556_state
                WHERE device_id = %s
                """,
                (device_id,),
            )
            row = cur.fetchone()
            cur.execute(
                """
                SELECT online, status_code, updated_ts
                FROM invt_gd20_state
                WHERE device_id = %s
                """,
                (int(gd20_cfg.get("slave_id", 100)),),
            )
            gd20_row = cur.fetchone()

    finally:

        if conn:
            conn.close()

    if not row:
        return None

    if not int(row.get("online") or 0):
        return "driver is offline"

    if int(row.get("running") or 0):
        return "driver is running"

    if int(row.get("alarm") or 0):
        return "alarm"

    if str(row.get("mode") or "MANUAL").upper() == "AUTO":
        return "Auto mode"

    # Platná poloha pri stojacom alebo stratenom meniči by master zahodil. Prvý Homing nie.
    max_age_s = (gd20_cfg.get("stability") or {}).get("max_age_s", 10)
    drive_running = _gd20_running_flag(gd20_row, gd20_cfg, max_age_s)

    if int(row.get("position_valid") or 0) and drive_running != 1:
        if drive_running == 0:
            return "drive is stopped"
        return "drive is offline"

    return None


@app.get("/em2rs", response_class=HTMLResponse)
def em2rs_page(request: Request):

    denied = _service_page(request)

    if denied:
        return denied

    setpoint_min, setpoint_max = _p7_setpoint_limits()

    return templates.TemplateResponse(
        request,
        "em2rs.html",
        {
            "refresh_ms": _refresh_ms,
            "setpoint_min": setpoint_min,
            "setpoint_max": setpoint_max,
            "setpoint_min_label": format(setpoint_min, "g"),
            "setpoint_max_label": format(setpoint_max, "g"),
        },
    )


@app.post("/api/em2rs/mode")
async def em2rs_mode(request: Request):

    _service_api(request)
    body = await request.json()
    mode = str(body.get("mode", "")).strip().upper()

    if mode not in ("MANUAL", "AUTO"):
        raise HTTPException(status_code=400, detail="mode must be MANUAL or AUTO")

    _store_control("em2rs_mode", mode)

    return {"status": "ok", "mode": mode}


@app.post("/api/em2rs/setpoint")
async def em2rs_setpoint(request: Request):

    _service_api(request)
    body = await request.json()
    setpoint = body.get("setpoint_kpa")

    if isinstance(setpoint, bool) or not isinstance(setpoint, (int, float)):
        raise HTTPException(status_code=400, detail="setpoint_kpa must be a number")

    setpoint = float(setpoint)

    if not math.isfinite(setpoint):
        raise HTTPException(status_code=400, detail="setpoint_kpa must be a number")

    low, high = _p7_setpoint_limits()

    if setpoint < low or setpoint > high:
        raise HTTPException(
            status_code=400,
            detail=f"setpoint_kpa must be {low:g}..{high:g}",
        )

    value = format(setpoint, "f").rstrip("0").rstrip(".") or "0"
    _store_control("em2rs_p7_setpoint_kpa", value)

    return {"status": "ok", "setpoint_kpa": setpoint}


@app.post("/api/em2rs/homing")
async def em2rs_homing(request: Request):

    _service_api(request)
    reason = _em2rs_blocks_motion()

    if reason:
        raise HTTPException(status_code=409, detail=reason)

    _store_control("em2rs_homing", str(time.time_ns()))

    return {"status": "ok"}


@app.post("/api/em2rs/position")
async def em2rs_position(request: Request):

    _service_api(request)
    body = await request.json()
    percent = body.get("position_pct")

    if isinstance(percent, bool) or not isinstance(percent, (int, float)):
        raise HTTPException(status_code=400, detail="position_pct must be a number")

    percent = float(percent)

    if not math.isfinite(percent) or percent < 0 or percent > 100:
        raise HTTPException(status_code=400, detail="position_pct must be 0..100")

    reason = _em2rs_blocks_motion()

    if reason:
        raise HTTPException(status_code=409, detail=reason)

    value = format(percent, "f").rstrip("0").rstrip(".") or "0"
    _store_control("em2rs_position_pct", value)

    return {"status": "ok", "position_pct": percent}


def _alarm_time(value):

    if value is None:
        return None

    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")

    return str(value)


@app.get("/api/alarms")
def alarms_list():

    conn = None

    try:

        conn = db_connect()
        rows = AlarmBook(SqlRepo()).open_rows(conn)

    except Exception as e:

        raise HTTPException(status_code=500, detail="alarms were not read") from e

    finally:

        if conn:
            conn.close()

    alarms = []

    for row in rows:
        alarms.append({
            "code": row["code"],
            "source": row["source"],
            "device_id": int(row["device_id"]),
            "class": row["class"],
            "message": row["message"],
            "condition_on": int(row["condition_on"]),
            "latched": int(row["latched"]),
            "inhibit_run": int(row["inhibit_run"]),
            "release_policy": row["release_policy"],
            "acked": row.get("ack_ts") is not None,
            "raised_ts": _alarm_time(row.get("raised_ts")),
        })

    return {"alarms": alarms}


@app.post("/api/alarms/ack")
async def alarms_ack(request: Request):

    _service_api(request)
    body = await request.json()
    code = str(body.get("code") or "").strip()
    source = str(body.get("source") or "").strip()
    device_id = body.get("device_id")

    if not code or not source or isinstance(device_id, bool) or not isinstance(device_id, int):
        raise HTTPException(status_code=400, detail="code, source and device_id are required")

    conn = None

    try:

        conn = db_connect()
        found = AlarmBook(SqlRepo()).acknowledge(
            conn, code, source, device_id, datetime.now(), "hmi"
        )

    except Exception as e:

        raise HTTPException(status_code=500, detail="alarm was not acknowledged") from e

    finally:

        if conn:
            conn.close()

    if not found:
        raise HTTPException(status_code=404, detail="alarm is not open")

    return {"status": "ok"}


@app.post("/api/em2rs/alarm-reset")
async def em2rs_alarm_reset(request: Request):

    _service_api(request)
    _store_control("em2rs_alarm_reset", str(time.time_ns()))
    conn = None

    try:

        conn = db_connect()
        device_id = int((current_cfg().get("em2rs_556") or {}).get("slave_id", 31))
        AlarmBook(SqlRepo()).acknowledge(
            conn, "EM2RS_FAULT", "em2rs_556", device_id, datetime.now(), "hmi"
        )

    except Exception as e:

        print("EM2RS alarm ack:", e)

    finally:

        if conn:
            conn.close()

    return {"status": "ok"}


# --------------------------------------------------
# GRAPH SQL
# --------------------------------------------------

SQL_JOIN = """
SELECT
    t.ts,
    t.t1,t.t2,t.t3,t.t4,t.t5,t.t6,t.t7,t.t8,
    p.p1,p.p2,p.p3,p.p4,p.p5,p.p6,p.p7,p.p8,
    g.ai2_kpa,
    g.pid_feedback_kpa
FROM temperature t
LEFT JOIN (
    SELECT c.ts, c.p1, c.p2, c.p3, c.p4, c.p5, c.p6, c.p7, c.p8
    FROM conversion_table c
    INNER JOIN (
        SELECT ts, MAX(id) AS id
        FROM conversion_table
        WHERE ts >= %s
        GROUP BY ts
    ) latest ON latest.id = c.id
) p ON p.ts = t.ts
LEFT JOIN (
    SELECT src.ts, src.ai2_kpa, src.pid_feedback_kpa
    FROM invt_gd20 src
    INNER JOIN (
        SELECT ts, MAX(id) AS id
        FROM invt_gd20
        WHERE device_id = %s AND ts >= %s
        GROUP BY ts
    ) latest_g ON latest_g.id = src.id
) g ON g.ts = t.ts
WHERE t.ts >= %s
ORDER BY t.ts
"""


def _gd20_device_id():

    return int((current_cfg().get("invt_gd20") or {}).get("slave_id", 100))


# --------------------------------------------------
# THERMAL HISTORY (len čítanie, service mode)
# --------------------------------------------------

THERMAL_HISTORY_SQL = """
SELECT
    t.ts,
    t.t1,t.t2,t.t3,t.t4,t.t5,t.t6,t.t7,t.t8,
    p.ts AS p_ts,
    p.p1,p.p2,p.p3,p.p4,p.p5,p.p6,p.p7,p.p8
FROM temperature t
LEFT JOIN (
    SELECT c.ts, c.p1, c.p2, c.p3, c.p4, c.p5, c.p6, c.p7, c.p8
    FROM conversion_table c
    INNER JOIN (
        SELECT ts, MAX(id) AS id
        FROM conversion_table
        WHERE ts >= %s
        GROUP BY ts
    ) latest ON latest.id = c.id
) p ON p.ts = t.ts
WHERE t.ts >= %s
ORDER BY t.ts
"""

THERMAL_DRIVE_SQL = """
SELECT ts, status_code
FROM invt_gd20
WHERE device_id = %s AND ts >= %s
ORDER BY ts
"""

# Krátka medzipamäť: viac otvorených kariet nemá násobiť dotazy na DB.
_THERMAL_HISTORY_TTL_S = 5.0
_THERMAL_HISTORY_LONG_TTL_S = 30.0
# Živá DB drží 24 h (archive_sync.hot_retention_hours), viac sa odtiaľ nečíta.
_THERMAL_HISTORY_MAX_MIN = 24 * 60
_thermal_history_cache = {}


def _thermal_history(minutes):

    cfg = current_cfg()
    gd20_cfg = cfg.get("invt_gd20") or {}
    max_age_s = (gd20_cfg.get("stability") or {}).get("max_age_s", 10)
    running_values = (
        ((gd20_cfg.get("monitoring") or {}).get("status_word") or {}).get("running_values")
        or (1, 2)
    )
    poll_s = float((cfg.get("modbus") or {}).get("poll_period_s", 5))
    start = datetime.now() - timedelta(minutes=minutes)
    # Záznam meniča tesne pred oknom, aby prvé vzorky nemali neznámy stav.
    drive_start = start - timedelta(seconds=float(max_age_s))
    conn = None

    try:

        conn = db_connect(cfg)

        with conn.cursor() as cur:

            cur.execute(THERMAL_HISTORY_SQL, (start, start))
            rows = cur.fetchall()

            cur.execute(THERMAL_DRIVE_SQL, (_gd20_device_id(), drive_start))
            drive_rows = [(r["ts"], r["status_code"]) for r in cur.fetchall()]

    finally:

        if conn:
            conn.close()

    flags = thermal_power.drive_flags(
        [r["ts"] for r in rows],
        drive_rows,
        max_age_s,
        lambda status: gd20_is_running(status, running_values),
    )
    samples = []

    for row, running in zip(rows, flags):

        trow = {"ts": row["ts"], **{f"t{i}": row.get(f"t{i}") for i in range(1, 9)}}
        prow = None

        if row.get("p_ts") is not None:
            prow = {"ts": row["p_ts"], **{f"p{i}": row.get(f"p{i}") for i in range(1, 9)}}

        samples.append((row["ts"], trow, prow, running))

    live_cfg = thermal_power.with_live_settings(cfg)
    payload = thermal_power.series(samples, live_cfg, poll_s)
    payload["window_minutes"] = minutes
    payload["now"] = int(time.time())
    payload["generator_flow_ls"] = thermal_power.settings(live_cfg)["generator_flow_ls"]
    payload["estimate"] = True
    return payload


@app.get("/api/thermal/history")
def api_thermal_history(request: Request, minutes: int = 10):

    _service_api(request)

    if minutes < 1 or minutes > _THERMAL_HISTORY_MAX_MIN:
        raise HTTPException(
            status_code=400,
            detail=f"minutes must be 1..{_THERMAL_HISTORY_MAX_MIN}",
        )

    now = time.monotonic()
    cached = _thermal_history_cache.get(minutes)
    ttl = _THERMAL_HISTORY_LONG_TTL_S if minutes > 60 else _THERMAL_HISTORY_TTL_S

    if cached and now - cached[0] < ttl:
        return cached[1]

    try:
        payload = _thermal_history(minutes)
    except Exception as e:
        print("thermal history:", e)
        raise HTTPException(status_code=503, detail="history unavailable")

    _thermal_history_cache.clear()
    _thermal_history_cache[minutes] = (now, payload)
    return payload


def _history_limit_hours():

    try:
        days = int(current_cfg()["archive_sync"]["archive_retention_days"])
    except (TypeError, ValueError, KeyError):
        days = 90

    return max(24, days * 24)


def _valid_temperature(value):

    if value is None:
        return None

    try:
        number = float(value)
    except (TypeError, ValueError):
        return None

    if abs(number - (-999)) <= 0.01:
        return None

    return number


def _stats_from_rows(rows):

    """Min, max, priemer a počet z každej vzorky. Graf ich potom zriedi."""

    _, _, names = build_channel_cfg("t", ids=True)
    channels = []

    for index, name in enumerate(names, start=1):
        values = []

        for row in rows:
            number = _valid_temperature(row.get(f"t{index}"))

            if number is not None:
                values.append(number)

        count = len(values)
        item = {"column": f"t{index}", "name": name, "n": count}

        if count:
            item["min"] = round(min(values), 1)
            item["max"] = round(max(values), 1)
            item["avg"] = round(sum(values) / count, 1)
            item["n_below_81"] = sum(1 for number in values if number < 81)

        channels.append(item)

    return channels


def _archive_connect():

    db_cfg = current_cfg()["database_archive"]

    return pymysql.connect(
        host=db_cfg["host"],
        port=int(db_cfg.get("port", 3306)),
        user=db_cfg["user"],
        password=db_cfg["password"],
        database=db_cfg["name"],
        autocommit=True,
        connect_timeout=5,
        read_timeout=60,
        cursorclass=pymysql.cursors.DictCursor,
    )


def _archive_temperature_stats(hours):

    """Jedna agregácia archívu pre požadované hodiny a pre 1 h, 24 h a 7 dní."""

    requested = max(1, int(hours))
    windows = (("requested", requested), ("1h", 1), ("24h", 24), ("7d", 168))
    spans = []

    for _, span in windows:
        if span not in spans:
            spans.append(span)

    selects = []

    for span in spans:
        for index in range(1, 9):
            column = f"t{index}"
            valid = (
                f"`{column}` IS NOT NULL AND ABS(`{column}` - (-999)) > 0.01 "
                f"AND ts >= NOW() - INTERVAL {int(span)} HOUR"
            )
            selects.append(f"MIN(CASE WHEN {valid} THEN `{column}` END) AS {column}_s{span}_min")
            selects.append(f"MAX(CASE WHEN {valid} THEN `{column}` END) AS {column}_s{span}_max")
            selects.append(f"AVG(CASE WHEN {valid} THEN `{column}` END) AS {column}_s{span}_avg")
            selects.append(
                f"SUM(CASE WHEN {valid} THEN 1 ELSE 0 END) AS {column}_s{span}_n"
            )
            selects.append(
                f"SUM(CASE WHEN {valid} AND `{column}` < 81 THEN 1 ELSE 0 END) "
                f"AS {column}_s{span}_below"
            )

    sql = (
        "SELECT "
        + ", ".join(selects)
        + " FROM temperature WHERE ts >= NOW() - INTERVAL %s HOUR"
    )
    conn = _archive_connect()

    try:
        with conn.cursor() as cur:
            cur.execute(sql, (max(spans),))
            row = cur.fetchone() or {}
    finally:
        conn.close()

    _, _, names = build_channel_cfg("t", ids=True)

    def pack(span):
        channels = []

        for index, label in enumerate(names, start=1):
            column = f"t{index}"
            count = int(row.get(f"{column}_s{span}_n") or 0)
            item = {"column": column, "name": label, "n": count}

            if count:
                item["min"] = round(float(row[f"{column}_s{span}_min"]), 1)
                item["max"] = round(float(row[f"{column}_s{span}_max"]), 1)
                item["avg"] = round(float(row[f"{column}_s{span}_avg"]), 1)
                item["n_below_81"] = int(row.get(f"{column}_s{span}_below") or 0)

            channels.append(item)

        return {"window_hours": span, "channels": channels}

    return {name: pack(span) for name, span in windows}


def _downsample_rows(rows, limit=500):

    if len(rows) <= limit:
        return rows

    step = len(rows) / limit
    picked = []

    for i in range(limit):

        start_i = int(i * step)
        end_i = max(start_i + 1, int((i + 1) * step))
        chunk = rows[start_i:end_i] or [rows[start_i]]
        chosen = chunk[0]

        for row in chunk:
            if row.get("ai2_kpa") is not None or row.get("pid_feedback_kpa") is not None:
                chosen = row
                break

        picked.append(chosen)

    # Chunk berie prvý riadok v koši. Bez tohto by 24 h končilo o pár minút skôr.
    if picked:
        picked[0] = rows[0]
        picked[-1] = rows[-1]

    return picked


def _graph_payload(rows):

    data = {
        "time": [],
        "t": {f"t{i}": [] for i in range(1, 9)},
        "p": {f"p{i}": [] for i in range(1, 9)},
        "gd20": {
            "ai2_kpa": [],
            "pid_feedback_kpa": [],
        },
    }

    for r in rows:

        ts = r.get("ts")

        data["time"].append(ts.strftime("%H:%M:%S") if ts else None)

        for i in range(1, 9):

            tv = r.get(f"t{i}")
            pv = r.get(f"p{i}")

            data["t"][f"t{i}"].append(None if tv is None else float(tv))
            data["p"][f"p{i}"].append(None if pv is None else float(pv))

        data["gd20"]["ai2_kpa"].append(_num(r.get("ai2_kpa")))
        data["gd20"]["pid_feedback_kpa"].append(_num(r.get("pid_feedback_kpa")))

    return data


# --------------------------------------------------
# GRAPH HISTORY
# --------------------------------------------------

@app.get("/api/history")
def api_history(hours: int = 24):

    """Graf do 24 h. stats je z každej vzorky, nie zo zriedeného grafu.

    stats_1h, stats_24h a stats_7d sú archív. Vzorka -999 sa nepočíta.
    Týždeň nie je /api/live.
    """

    limit = _history_limit_hours()

    if hours < 1 or hours > limit:
        raise HTTPException(status_code=400, detail=f"hours must be 1..{limit}")

    if hours > 24:
        archive = _archive_temperature_stats(hours)
        payload = _graph_payload([])
        payload["series"] = "omitted"
        payload["window_hours"] = hours
        payload["stats"] = archive.get("requested")
        payload["stats_1h"] = archive.get("1h")
        payload["stats_24h"] = archive.get("24h")
        payload["stats_7d"] = archive.get("7d")
        return payload

    start = datetime.now() - timedelta(hours=hours)
    conn = None

    try:

        conn = db_connect()

        with conn.cursor() as cur:

            cur.execute(SQL_JOIN, (start, _gd20_device_id(), start, start))
            rows = cur.fetchall()

        payload = _graph_payload(_downsample_rows(rows))
        payload["window_hours"] = hours
        payload["stats"] = {
            "window_hours": hours,
            "channels": _stats_from_rows(rows),
        }
        return payload

    finally:

        if conn:
            conn.close()


# --------------------------------------------------
# LIVE GRAPH
# --------------------------------------------------

@app.get("/api/live")
def api_live(minutes: int = 10):

    minutes = max(1, min(int(minutes or 10), 180))

    start = datetime.now() - timedelta(minutes=minutes)

    conn = None

    try:

        conn = db_connect()

        with conn.cursor() as cur:

            cur.execute(SQL_JOIN, (start, _gd20_device_id(), start, start))
            rows = cur.fetchall()

        payload = _graph_payload(_downsample_rows(rows))
        payload["window_minutes"] = minutes
        payload["stats"] = {
            "window_minutes": minutes,
            "channels": _stats_from_rows(rows),
        }
        return payload

    finally:

        if conn:
            conn.close()

# --------------------------------------------------
# SETUP
# --------------------------------------------------

def _drive_running():

    cfg = current_cfg()
    gd20_cfg = cfg.get("invt_gd20") or {}
    max_age_s = (gd20_cfg.get("stability") or {}).get("max_age_s", 10)
    conn = None

    try:
        conn = db_connect(cfg)
        with conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM invt_gd20_state WHERE device_id = %s",
                (int(gd20_cfg.get("slave_id", 100)),),
            )
            row = cur.fetchone()
    except Exception as e:
        print("setup drive state:", e)
        return None
    finally:
        if conn:
            conn.close()

    flag = _gd20_running_flag(row, gd20_cfg, max_age_s)
    return None if flag is None else bool(flag)


@app.get("/manual-info", response_class=HTMLResponse)
def manual_info_page(request: Request):

    return templates.TemplateResponse(request, "manual_info.html")


@app.get("/api/manual-info/status")
def manual_info_status(request: Request):

    cfg = current_cfg()
    opts = manual_info_agent.settings(cfg)

    return {
        "agent": bool(opts["enabled"]),
        "usage": manual_info_agent.usage_summary(cfg),
    }


@app.post("/api/manual-info/chat")
def manual_info_chat(request: Request, body: dict = Body(...)):

    history = body.get("history") if isinstance(body.get("history"), list) else []
    cfg = current_cfg()

    try:
        result = manual_info_agent.ask(
            body.get("text"),
            history,
            setup_values(),
            _drive_running(),
            cfg,
        )
    except manual_info_agent.AgentError as e:
        raise HTTPException(status_code=503, detail=str(e)) from None

    result["usage"] = manual_info_agent.usage_summary(cfg)
    return result


@app.get("/setup", response_class=HTMLResponse)
def setup_page(request: Request):

    denied = _service_page(request)

    if denied:
        return denied

    if mobile_client(request):
        return RedirectResponse(url="/", status_code=302)

    return templates.TemplateResponse(request, "setup.html")


@app.get("/api/openai/costs")
def openai_costs_api(request: Request):

    _setup_api(request)
    return openai_costs.view(current_cfg())


@app.get("/api/setup/status")
def setup_status(request: Request):

    _setup_api(request)
    cfg = current_cfg()
    opts = setup_agent.settings(cfg)
    entries = yaml_edit.history(limit=20)

    return {
        "agent": bool(opts["enabled"]),
        "usage": setup_agent.usage_summary(cfg),
        "drive_running": _drive_running(),
        "restart_pending": setup_services.restart_pending(entries, setup_services.started_at()),
        "history": entries,
    }


@app.post("/api/setup/chat")
def setup_chat(request: Request, body: dict = Body(...)):

    _setup_api(request)
    history = body.get("history") if isinstance(body.get("history"), list) else []

    cfg = current_cfg()

    try:
        result = setup_agent.ask(body.get("text"), history, setup_values(), _drive_running(), cfg)
    except setup_agent.AgentError as e:
        raise HTTPException(status_code=503, detail=str(e)) from None

    result["usage"] = setup_agent.usage_summary(cfg)
    return result


@app.post("/api/setup/apply")
def setup_apply(request: Request, body: dict = Body(...)):

    _setup_api(request)
    changes = body.get("changes")

    if not isinstance(changes, list) or not changes or not all(isinstance(c, dict) for c in changes):
        raise HTTPException(status_code=400, detail="The proposal is empty.")

    values = setup_values()

    for change in changes:
        if change.get("key") in values and values[change["key"]] != change.get("old"):
            raise HTTPException(status_code=409, detail="The file changed in the meantime. Repeat the proposal.")

    accepted, errors, confirm = setup_check(changes, values)

    if errors:
        raise HTTPException(status_code=400, detail=" ".join(errors))

    if confirm and body.get("confirmed") is not True:
        raise HTTPException(status_code=400, detail="A value outside the reasonable range needs a second confirmation.")

    try:
        entry = yaml_edit.apply(
            [{"key": k, "old": values[k], "new": v} for k, v in accepted.items()],
            request_text=str(body.get("request") or "")[:setup_agent.MAX_TEXT],
            confirmed=bool(confirm),
        )
    except yaml_edit.Conflict as e:
        raise HTTPException(status_code=409, detail=str(e)) from None
    except yaml_edit.EditError as e:
        raise HTTPException(status_code=500, detail=f"Write failed: {e}") from None

    return {"status": "ok", "entry": entry}


@app.post("/api/setup/revert")
def setup_revert(request: Request, body: dict = Body(...)):

    _setup_api(request)
    entry = next((e for e in yaml_edit.history(limit=50) if e.get("ts") == body.get("ts")), None)

    if entry is None:
        raise HTTPException(status_code=404, detail="The change was not found.")

    if entry.get("action") == setup_actions.RESET:
        if _run_hours_restored(entry["ts"]):
            raise HTTPException(status_code=409, detail="This reset was already undone.")

        seconds = _run_hours_seconds()

        if seconds is None:
            raise HTTPException(status_code=503, detail="The RUN HOURS value could not be read.")

        return {"proposal": setup_actions.restore_proposal(entry, seconds)}

    if entry.get("action"):
        raise HTTPException(status_code=400, detail="This entry cannot be reverted.")

    changes = [{"key": c["key"], "new": c["old"]} for c in entry.get("changes") or []]
    return {"proposal": setup_agent.proposal(changes, setup_values())}


def _drive_device_id():

    return int((current_cfg().get("invt_gd20") or {}).get("slave_id", 100))


def _run_hours_seconds():

    conn = None

    try:
        conn = db_connect()
        return setup_actions.read_seconds(conn, _drive_device_id())
    except Exception as e:
        print("setup run hours read:", e)
        return None
    finally:
        if conn:
            conn.close()


def _run_hours_restored(ts):

    return any(
        e.get("action") == setup_actions.RESTORE and e.get("reverts") == ts
        for e in yaml_edit.history(limit=500)
    )


@app.post("/api/setup/action")
def setup_action(request: Request, body: dict = Body(...)):

    """Vynulovanie RUN HOURS a jeho vrátenie. Len servis, len stojaci menič, vždy potvrdené."""

    _setup_api(request)
    action = body.get("action")

    if action not in setup_actions.ACTIONS:
        raise HTTPException(status_code=400, detail="Unknown action.")

    if body.get("confirmed") is not True:
        raise HTTPException(status_code=400, detail="The action needs a second confirmation.")

    if _drive_running() is not False:
        raise HTTPException(status_code=409, detail="RUN HOURS can be changed only while the drive is stopped.")

    add = 0
    reverts = None

    if action == setup_actions.RESTORE:
        reverts = body.get("ts")
        source = next((e for e in yaml_edit.history(limit=500) if e.get("ts") == reverts), None)

        if source is None or source.get("action") != setup_actions.RESET:
            raise HTTPException(status_code=404, detail="The reset was not found.")

        if _run_hours_restored(reverts):
            raise HTTPException(status_code=409, detail="This reset was already undone.")

        add = int(source.get("old_seconds") or 0)

    device = _drive_device_id()
    conn = None

    try:
        conn = db_connect()
        old, new = setup_actions.change_hot(conn, device, action, add)
    except setup_actions.ActionError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    except Exception as e:
        print("setup run hours write:", e)
        raise HTTPException(status_code=500, detail="The database write failed. Nothing was changed.") from None
    finally:
        if conn:
            conn.close()

    mirrored = setup_actions.mirror_archive(_archive_connect, device, new)
    entry = setup_actions.log_entry(
        action, str(body.get("request") or "")[:setup_agent.MAX_TEXT], device, old, new, mirrored, reverts
    )

    try:
        entry = yaml_edit.append_entry(entry)
    except Exception as e:
        print("setup run hours log:", e)
        raise HTTPException(
            status_code=500,
            detail=f"The counter was changed, but the log failed. The previous value was {setup_actions.hours(old)} h.",
        ) from None

    return {"status": "ok", "entry": entry, "archive": mirrored}


@app.post("/api/setup/restart")
def setup_restart(request: Request):

    _setup_api(request)

    if _drive_running() is not False:
        raise HTTPException(status_code=409, detail="Restart is allowed only while the drive is stopped.")

    try:
        setup_services.restart_all()
    except Exception as e:
        raise HTTPException(status_code=500, detail="Restart failed.") from e

    return {"status": "ok"}
