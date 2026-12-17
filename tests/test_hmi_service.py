import asyncio
import json
import os
import re
import tempfile
import time
import unittest
import warnings
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import app as dashboard
from iot_core import ready as dashboard_ready
from iot_core.core.config import (
    SECRETS_PATH,
    load_config,
    load_hmi_secrets,
    load_openai_secrets,
)
from iot_core.hmi.session import (
    idle_seconds,
    mobile_user_agent,
    password_matches,
    read_session,
    session_secret,
    sign_session,
)
from iot_core.service_mode import service_is_fresh
from iot_core.setup.keys import KEYS, read_values


class _Jar(dict):

    def set(self, key, value):

        self[key] = value


class _Response:

    def __init__(self, status, headers, body):

        self.status_code = status
        self.headers = headers
        self.content = body
        self.text = body.decode()

    def json(self):

        return json.loads(self.content)


class _AppClient:

    def __init__(self, application):

        self.application = application
        self.cookies = _Jar()
        self.user_agent = ""

    def close(self):

        return None

    def get(self, path, follow_redirects=False):

        return self._call("GET", path)

    def post(self, path, json=None):

        return self._call("POST", path, json)

    def _call(self, method, path, payload=None):

        body = b"" if payload is None else json.dumps(payload).encode()
        sent = False

        async def receive():

            nonlocal sent

            if sent:
                return {"type": "http.disconnect"}

            sent = True
            return {"type": "http.request", "body": body, "more_body": False}

        messages = []

        async def send(message):

            messages.append(message)

        headers = []
        cookie = "; ".join(f"{key}={value}" for key, value in self.cookies.items())

        if cookie:
            headers.append((b"cookie", cookie.encode()))

        if self.user_agent:
            headers.append((b"user-agent", self.user_agent.encode()))

        if payload is not None:
            headers.append((b"content-type", b"application/json"))

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": path,
            "raw_path": path.encode(),
            "query_string": b"",
            "headers": headers,
            "client": ("127.0.0.1", 1234),
            "server": ("test", 80),
            "root_path": "",
            "app": self.application,
        }

        asyncio.run(self.application(scope, receive, send))

        status = 500
        response_headers = {}
        chunks = []

        for message in messages:
            if message["type"] == "http.response.start":
                status = message["status"]
                for key, value in message.get("headers", []):
                    response_headers[key.decode().lower()] = value.decode()
            elif message["type"] == "http.response.body":
                chunks.append(message.get("body", b""))

        set_cookie = response_headers.get("set-cookie")

        if set_cookie:
            self._store_cookie(set_cookie)

        return _Response(status, response_headers, b"".join(chunks))

    def _store_cookie(self, header):

        parts = [part.strip() for part in header.split(";")]
        name, value = parts[0].split("=", 1)
        max_age = None

        for part in parts[1:]:
            if part.lower().startswith("max-age="):
                max_age = int(part.split("=", 1)[1])

        if max_age == 0 or value == "":
            self.cookies.pop(name, None)
            return

        self.cookies[name] = value


class SessionTests(unittest.TestCase):

    def test_idle_seconds_rejects_missing_and_non_positive(self):

        self.assertEqual(idle_seconds(30), 1800)
        self.assertEqual(idle_seconds("30"), 1800)
        self.assertEqual(idle_seconds(None), 1800)
        self.assertEqual(idle_seconds(0), 1800)
        self.assertEqual(idle_seconds(-4), 1800)
        self.assertEqual(idle_seconds("nope"), 1800)

    def test_phone_user_agent_is_mobile_and_kiosk_is_not(self):

        phone = (
            "Mozilla/5.0 (Linux; Android 14; Pixel 8) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Mobile Safari/537.36"
        )
        iphone = (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 "
            "Mobile/15E148 Safari/604.1"
        )
        kiosk = (
            "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        )
        tablet = (
            "Mozilla/5.0 (Linux; Android 14; SM-X200) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )

        self.assertTrue(mobile_user_agent(phone))
        self.assertTrue(mobile_user_agent(iphone))
        self.assertFalse(mobile_user_agent(kiosk))
        self.assertFalse(mobile_user_agent(tablet))
        self.assertFalse(mobile_user_agent(""))
        self.assertFalse(mobile_user_agent(None))

    def test_empty_password_matches_only_an_empty_field(self):

        hmi = {"service_password": ""}

        self.assertTrue(password_matches("", hmi))
        self.assertFalse(password_matches(" ", hmi))
        self.assertFalse(password_matches(None, hmi))
        self.assertFalse(password_matches("", {}) )
        self.assertFalse(password_matches("", {"service_password": None}))

    def test_configured_password_is_exact(self):

        hmi = {"service_password": "tajne"}

        self.assertTrue(password_matches("tajne", hmi))
        self.assertFalse(password_matches("", hmi))
        self.assertFalse(password_matches("tajne ", hmi))

    def test_signed_cookie_expires(self):

        now = time.time()
        token = sign_session("secret", int(now) + 30)

        self.assertEqual(read_session("secret", token, now), int(now) + 30)
        self.assertIsNone(read_session("other", token, now))
        self.assertIsNone(read_session("secret", token + "x", now))
        self.assertIsNone(read_session("secret", token, int(now) + 30))
        self.assertIsNone(read_session("secret", "nope", now))
        self.assertIsNone(read_session("", token, now))

        with self.assertRaises(ValueError):
            sign_session("", int(now) + 30)

    def test_session_secret_must_be_text(self):

        self.assertEqual(session_secret({"session_secret": "abc"}), "abc")
        self.assertIsNone(session_secret({"session_secret": ""}))
        self.assertIsNone(session_secret({}))
        self.assertIsNone(session_secret(None))


class HmiSecretTests(unittest.TestCase):

    def test_password_is_not_part_of_settings(self):

        hmi = load_config().get("hmi") or {}

        self.assertIsInstance(hmi.get("service_idle_min"), int)
        self.assertNotIn("service_password", hmi)
        self.assertNotIn("session_secret", hmi)

    def test_hmi_section_is_read_from_secrets(self):

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "secrets.yaml"
            path.write_text(
                "database:\n  user: db\n  password: hidden\n"
                "hmi:\n  service_password: \"\"\n  session_secret: abc\n",
                encoding="utf-8",
            )

            with patch("iot_core.core.config.SECRETS_PATH", path):
                hmi = load_hmi_secrets()

        self.assertEqual(hmi.get("service_password"), "")
        self.assertEqual(hmi.get("session_secret"), "abc")
        self.assertNotEqual(path, SECRETS_PATH)

    def test_missing_secrets_file_returns_empty(self):

        missing = Path("/tmp/does-not-exist-hmi-secrets.yaml")

        with patch("iot_core.core.config.SECRETS_PATH", missing):
            self.assertEqual(load_hmi_secrets(), {})

    def test_openai_key_is_read_from_secrets(self):

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "secrets.yaml"
            path.write_text(
                "openai:\n  api_key: sk-test\n",
                encoding="utf-8",
            )

            with patch("iot_core.core.config.SECRETS_PATH", path):
                openai = load_openai_secrets()

        self.assertEqual(openai.get("api_key"), "sk-test")

    def test_missing_openai_section_returns_empty(self):

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "secrets.yaml"
            path.write_text("hmi:\n  service_password: \"\"\n", encoding="utf-8")

            with patch("iot_core.core.config.SECRETS_PATH", path):
                self.assertEqual(load_openai_secrets(), {})


class HmiRouteTests(unittest.TestCase):

    def setUp(self):

        self.hmi = {"service_password": "", "session_secret": "test-secret"}
        self.original = dashboard.load_hmi_secrets
        dashboard.load_hmi_secrets = lambda: self.hmi
        self.service_flag = patch.object(dashboard, "store_service_session")
        self.store = self.service_flag.start()
        self.plan_end = patch.object(dashboard, "_end_test_plan")
        self.end_plan = self.plan_end.start()
        self.client = _AppClient(dashboard.app)

    def tearDown(self):

        self.plan_end.stop()
        self.service_flag.stop()
        dashboard.load_hmi_secrets = self.original
        self.client.close()

    def test_home_hides_service_cards_and_graph_stays_open(self):

        home = self.client.get("/")
        graph = self.client.get("/graph")
        manual = self.client.get("/manual-info")

        self.assertEqual(home.status_code, 200)
        self.assertIn("t_evap_in", home.text)
        self.assertIn("t_evap_out", home.text)
        self.assertIn('id="homeDrive"', home.text)
        self.assertIn(">RUN</button>", home.text)
        self.assertNotIn('id="homeStop"', home.text)
        self.assertIn('id="serviceOpen"', home.text)
        self.assertIn(">Graph</a>", home.text)
        self.assertIn(">Assistant</a>", home.text)
        self.assertIn('href="/manual-info"', home.text)
        self.assertNotIn(">Setup-Agent</a>", home.text)
        self.assertNotIn(">Manual-Info</a>", home.text)
        self.assertNotIn('href="/gd20"', home.text)
        self.assertNotIn('href="/em2rs"', home.text)
        self.assertIn('data-show-ack="0"', home.text)

        self.assertEqual(graph.status_code, 200)
        self.assertNotIn('class="title"', graph.text)
        self.assertIn('id="warnBar"', graph.text)
        self.assertLess(graph.text.index('id="chart"'), graph.text.index('id="warnBar"'))
        self.assertIn(">Graph</a>", graph.text)
        self.assertIn(">Assistant</a>", graph.text)
        self.assertNotIn('href="/gd20"', graph.text)
        self.assertIn('data-show-ack="0"', graph.text)

        self.assertEqual(manual.status_code, 200)
        self.assertIn(">Assistant</a>", manual.text)
        self.assertIn(">Assistant</div>", manual.text)
        self.assertIn("Advisory only", manual.text)
        self.assertIn('id="manualInfoForm"', manual.text)
        self.assertNotIn('id="manualInfoCosts"', manual.text)
        self.assertNotIn('href="/setup/apply"', manual.text)
        self.assertNotIn("Accept", manual.text)

        status = self.client.get("/api/manual-info/status")
        self.assertEqual(status.status_code, 200)
        self.assertNotIn("costs", status.json())
        self.assertNotIn("project_id", status.text)
        self.assertNotIn("today_usd", status.text)
        self.assertNotIn("admin_key", status.text)
        self.assertNotIn("api_key", status.text)
        self.assertIn("usage", status.json())

    def test_service_pages_redirect_until_login(self):

        for path in ("/ck-3083es", "/ck-7082e", "/gd20", "/em2rs"):
            response = self.client.get(path, follow_redirects=False)
            self.assertEqual(response.status_code, 302, path)
            self.assertEqual(response.headers["location"], "/", path)

        blocked = (
            ("/api/alarms/ack", {"code": "X", "source": "s", "device_id": 1}),
            ("/api/gd20/setpoint", {"setpoint_kpa": 1}),
            ("/api/em2rs/mode", {"mode": "MANUAL"}),
            ("/api/em2rs/setpoint", {"setpoint_kpa": 1}),
            ("/api/em2rs/position", {"position_pct": 1}),
        )

        for path, body in blocked:
            response = self.client.post(path, json=body)
            self.assertEqual(response.status_code, 401, path)

        self.assertEqual(self.client.post("/api/em2rs/homing").status_code, 401)
        self.assertEqual(self.client.post("/api/em2rs/alarm-reset").status_code, 401)
        self.assertEqual(
            self.client.post("/api/gd20/command", json={}).status_code,
            400,
        )

    def test_empty_password_opens_service_and_logout_closes_it(self):

        denied = self.client.post("/api/hmi/service", json={"password": "nie"})
        self.assertEqual(denied.status_code, 401)

        opened = self.client.post("/api/hmi/service", json={"password": ""})
        self.assertEqual(opened.status_code, 200)
        idle = idle_seconds(load_config()["hmi"]["service_idle_min"])
        self.assertIn(f"Max-Age={idle}", opened.headers["set-cookie"])

        home = self.client.get("/")
        self.assertIn('href="/gd20"', home.text)
        self.assertIn('href="/setup"', home.text)
        self.assertIn(">Setup-Agent</a>", home.text)
        self.assertNotIn(">Assistant</a>", home.text)
        self.assertNotIn(">Manual-Info</a>", home.text)
        self.assertIn("Close service", home.text)
        self.assertIn(">RUN</button>", home.text)
        self.assertIn("home-actions-service", home.text)
        self.assertIn(f"home.js?v={dashboard.static_version('js/home.js')}", home.text)
        self.assertNotIn('id="serviceOpen"', home.text)
        self.assertIn('data-show-ack="1"', home.text)
        gd20 = self.client.get("/gd20", follow_redirects=False)
        self.assertEqual(gd20.status_code, 200)
        self.assertIn(">RUN in service mode</button>", gd20.text)
        self.store.assert_any_call(True)
        self.assertIn('data-show-ack="1"', self.client.get("/graph").text)

        session = self.client.get("/api/hmi/session")
        self.assertEqual(session.json(), {"service": True})
        self.assertIsNone(session.headers.get("set-cookie"))

        self.assertEqual(self.client.post("/api/hmi/logout").status_code, 200)
        self.store.assert_any_call(False)
        self.end_plan.assert_called_once_with()

    def test_logout_without_a_session_keeps_the_service_flag(self):

        self.store.reset_mock()

        response = self.client.post("/api/hmi/logout")

        self.assertEqual(response.status_code, 200)
        self.store.assert_not_called()
        self.end_plan.assert_not_called()

        expired = sign_session("test-secret", int(time.time()) - 1)
        self.client.cookies.set("hmi_service", expired)
        self.assertEqual(self.client.post("/api/hmi/logout").status_code, 200)
        self.store.assert_not_called()
        self.assertEqual(self.client.get("/api/hmi/session").json(), {"service": False})
        self.assertEqual(
            self.client.get("/gd20", follow_redirects=False).status_code,
            302,
        )

    def test_phone_hides_setup_and_keeps_the_other_service_cards(self):

        self.client.user_agent = (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 "
            "Mobile/15E148 Safari/604.1"
        )
        opened = self.client.post("/api/hmi/service", json={"password": ""})
        self.assertEqual(opened.status_code, 200)

        home = self.client.get("/")
        self.assertIn('href="/gd20"', home.text)
        self.assertIn('href="/em2rs"', home.text)
        self.assertNotIn('href="/manual-info"', home.text)
        self.assertNotIn(">Assistant</a>", home.text)
        self.assertNotIn('href="/setup"', home.text)
        self.assertNotIn(">Setup-Agent</a>", home.text)

        setup = self.client.get("/setup", follow_redirects=False)
        self.assertEqual(setup.status_code, 302)
        self.assertEqual(setup.headers["location"], "/")
        self.assertEqual(self.client.get("/api/setup/status").status_code, 403)
        self.assertEqual(self.client.post("/api/setup/chat", json={"text": "x"}).status_code, 403)
        self.assertEqual(
            self.client.get("/manual-info", follow_redirects=False).status_code,
            200,
        )
        self.assertEqual(self.client.get("/api/manual-info/status").status_code, 200)
        self.assertEqual(
            self.client.get("/gd20", follow_redirects=False).status_code,
            200,
        )

    def test_kiosk_browser_keeps_setup(self):

        self.client.user_agent = (
            "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        )
        opened = self.client.post("/api/hmi/service", json={"password": ""})
        self.assertEqual(opened.status_code, 200)

        home = self.client.get("/")
        self.assertIn('href="/setup"', home.text)
        setup = self.client.get("/setup", follow_redirects=False)
        self.assertEqual(setup.status_code, 200)
        self.assertIn(">Setup-Agent</a>", setup.text)
        self.assertIn(">Setup-Agent</div>", setup.text)
        self.assertNotIn(">Assistant</a>", setup.text)

    def test_activity_refreshes_the_cookie_without_a_password(self):

        short = sign_session("test-secret", int(time.time()) + 30)
        self.client.cookies.set("hmi_service", short)

        response = self.client.post("/api/hmi/activity")

        self.assertEqual(response.status_code, 200)
        expiry = read_session(
            "test-secret",
            self.client.cookies.get("hmi_service"),
            time.time(),
        )
        self.assertGreater(expiry, int(time.time()) + 60)
        self.store.assert_called_with(True)

    def test_expired_cookie_is_not_service(self):

        expired = sign_session("test-secret", int(time.time()) - 1)
        self.client.cookies.set("hmi_service", expired)

        self.assertEqual(self.client.get("/api/hmi/session").json(), {"service": False})
        self.assertEqual(self.client.post("/api/hmi/activity").status_code, 401)
        self.store.assert_not_called()
        self.assertEqual(
            self.client.get("/em2rs", follow_redirects=False).status_code,
            302,
        )

    def test_missing_secret_or_password_does_not_open_service(self):

        self.hmi.pop("session_secret")
        self.assertEqual(
            self.client.post("/api/hmi/service", json={"password": ""}).status_code,
            503,
        )

        self.hmi["session_secret"] = "test-secret"
        self.hmi.pop("service_password")
        self.assertEqual(
            self.client.post("/api/hmi/service", json={"password": ""}).status_code,
            401,
        )

    def _command(self, body, external_stop=0, ready=False, blocked=True, signed=True):

        conn = _CommandConn(external_stop)

        if signed:
            self.client.cookies.set(
                "hmi_service",
                sign_session("test-secret", int(time.time()) + 60),
            )

        with patch.object(dashboard, "db_connect", return_value=conn), \
             patch.object(dashboard, "start_allowed", return_value=ready), \
             patch.object(dashboard.AlarmBook, "blocks", return_value=blocked):
            response = self.client.post("/api/gd20/command", json=body)

        return response, conn

    def test_service_run_skips_temperature_and_alarm_rules(self):

        response, conn = self._command(
            {"run": True, "service": True},
            ready=False,
            blocked=True,
        )

        self.assertEqual(response.status_code, 200)
        stored = [params for _sql, params in conn.calls if params and params[0] == "gd20_run"]
        self.assertEqual(
            stored,
            [("gd20_run", "1", "service"), ("gd20_run", "1", "service")],
        )
        self.assertTrue(any("gd20_temp_recover" in sql for sql, _params in conn.calls))

    def test_main_run_keeps_the_temperature_rule_during_service(self):

        response, conn = self._command({"run": True}, ready=False, blocked=False)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["detail"], "temperatures are not ready")
        self.assertFalse(any(params and params[0] == "gd20_run" for _sql, params in conn.calls))

    def test_stopped_drive_blocks_a_move_but_not_the_first_homing(self):

        self.client.cookies.set(
            "hmi_service",
            sign_session("test-secret", int(time.time()) + 60),
        )
        now = datetime.now()
        stopped = {"online": 1, "updated_ts": now, "status_code": 0}
        running = {"online": 1, "updated_ts": now, "status_code": 1}
        valid = {"mode": "MANUAL", "running": 0, "alarm": 0, "position_valid": 1, "online": 1}
        missing = {"mode": "MANUAL", "running": 0, "alarm": 0, "position_valid": 0, "online": 1}

        def post(path, body, em2rs, gd20):

            conn = _MotionConn(em2rs, gd20)
            with patch.object(dashboard, "db_connect", return_value=conn):
                return self.client.post(path, json=body), conn

        homing, conn = post("/api/em2rs/homing", {}, valid, stopped)
        self.assertEqual(homing.status_code, 409)
        self.assertEqual(homing.json()["detail"], "drive is stopped")
        self.assertFalse(any(params and params[0] == "em2rs_homing" for _sql, params in conn.calls))

        position, _conn = post("/api/em2rs/position", {"position_pct": 40}, valid, stopped)
        self.assertEqual(position.status_code, 409)
        self.assertEqual(position.json()["detail"], "drive is stopped")

        first, conn = post("/api/em2rs/homing", {}, missing, stopped)
        self.assertEqual(first.status_code, 200)
        self.assertTrue(any(params and params[0] == "em2rs_homing" for _sql, params in conn.calls))

        while_running, _conn = post("/api/em2rs/homing", {}, valid, running)
        self.assertEqual(while_running.status_code, 200)

    def test_lost_or_offline_drive_blocks_a_move_with_valid_position(self):

        self.client.cookies.set(
            "hmi_service",
            sign_session("test-secret", int(time.time()) + 60),
        )
        now = datetime.now()
        lost = {"online": 0, "updated_ts": now, "status_code": 1}
        valid = {"mode": "MANUAL", "running": 0, "alarm": 0, "position_valid": 1, "online": 1}
        missing = {"mode": "MANUAL", "running": 0, "alarm": 0, "position_valid": 0, "online": 1}

        def post(path, body, em2rs, gd20):

            conn = _MotionConn(em2rs, gd20)
            with patch.object(dashboard, "db_connect", return_value=conn):
                return self.client.post(path, json=body), conn

        position, conn = post("/api/em2rs/position", {"position_pct": 40}, valid, lost)
        self.assertEqual(position.status_code, 409)
        self.assertEqual(position.json()["detail"], "drive is offline")
        self.assertFalse(any(params and params[0] == "em2rs_position_pct" for _sql, params in conn.calls))

        homing, conn = post("/api/em2rs/homing", {}, valid, lost)
        self.assertEqual(homing.status_code, 409)
        self.assertEqual(homing.json()["detail"], "drive is offline")
        self.assertFalse(any(params and params[0] == "em2rs_homing" for _sql, params in conn.calls))

        first, conn = post("/api/em2rs/homing", {}, missing, lost)
        self.assertEqual(first.status_code, 200)
        self.assertTrue(any(params and params[0] == "em2rs_homing" for _sql, params in conn.calls))

    def test_offline_valve_blocks_motion(self):

        self.client.cookies.set(
            "hmi_service",
            sign_session("test-secret", int(time.time()) + 60),
        )
        now = datetime.now()
        offline = {"mode": "MANUAL", "running": 0, "alarm": 0, "position_valid": 1, "online": 0}
        running = {"online": 1, "updated_ts": now, "status_code": 1}
        conn = _MotionConn(offline, running)

        with patch.object(dashboard, "db_connect", return_value=conn):
            position = self.client.post("/api/em2rs/position", json={"position_pct": 40})

        self.assertEqual(position.status_code, 409)
        self.assertEqual(position.json()["detail"], "driver is offline")
        self.assertFalse(any(params and params[0] == "em2rs_position_pct" for _sql, params in conn.calls))

    def test_service_run_requires_the_service_session(self):

        response, _conn = self._command({"run": True, "service": True}, signed=False)

        self.assertEqual(response.status_code, 401)

    def test_service_run_stays_blocked_by_the_external_switch(self):

        response, conn = self._command({"run": True, "service": True}, external_stop=1)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["detail"], "external stop is active")
        self.assertFalse(any(params and params[0] == "gd20_run" for _sql, params in conn.calls))


class Gd20RecoveryTests(unittest.TestCase):

    def test_recovery_flag_follows_the_control_state(self):

        self.assertEqual(dashboard.gd20_recovery("1", "0"), (1, "temperature"))
        self.assertEqual(dashboard.gd20_recovery("0", "break"), (1, "valve"))
        self.assertEqual(dashboard.gd20_recovery("0", "start"), (1, "valve"))
        self.assertEqual(dashboard.gd20_recovery("0", "0"), (0, None))
        self.assertEqual(dashboard.gd20_recovery(None, None), (0, None))

    def test_home_shows_armed_recovery_and_keeps_stop(self):

        text = (Path(dashboard.BASE_DIR) / "static/js/home.js").read_text(encoding="utf-8")

        self.assertIn("recovering", text)
        self.assertIn("AUTO START", text)
        self.assertIn("Press STOP to cancel", text)
        self.assertIn("Automatic start is waiting", text)
        self.assertNotIn("Automatic start is armed", text)
        self.assertIn("homeRecovering", text)

    def test_unknown_gd20_run_is_not_drawn_as_stop(self):

        # API vracia running/fault_code null pri offline alebo starej vzorke.
        # null nesmie vyzerať ako STOP / NO FAULT a Main musí poslať STOP.
        home = (Path(dashboard.BASE_DIR) / "static/js/home.js").read_text(encoding="utf-8")
        main = (Path(dashboard.BASE_DIR) / "static/js/main.js").read_text(encoding="utf-8")

        self.assertIn("UNKNOWN", home)
        self.assertIn("running !== false", home)
        self.assertIn("gd20.running === null", home)
        self.assertIn("Drive state is unknown", home)
        self.assertNotIn(
            "const run = gd20.running === 1\n"
            "    ? '<span class=\"pill ok\">RUN</span>'\n"
            "    : '<span class=\"pill idle\">STOP</span>';",
            home,
        )
        self.assertIn("UNKNOWN", main)
        self.assertIn("gd20.running===null", main)


class Gd20PayloadTests(unittest.TestCase):

    def test_offline_or_stale_row_does_not_keep_the_old_run(self):

        now = datetime.now().replace(microsecond=0)
        row = {
            "device_id": 100,
            "online": 0,
            "running": 1,
            "run_seconds": 3600,
            "external_stop": 1,
            "fault_code": 14,
            "pid_setpoint_kpa": 800.0,
            "pid_feedback_kpa": 800.0,
            "ai2_kpa": 810.0,
            "frequency_set_hz": 40.0,
            "frequency_actual_hz": 40.0,
            "output_current_a": 1.0,
            "output_voltage_v": 230.0,
            "dc_bus_voltage_v": 320.0,
            "motor_speed_rpm": 1400,
            "updated_ts": now,
        }
        cfg = {
            "invt_gd20": {
                "stability": {"max_age_s": 10},
                "monitoring": {"ai2": {"alias": "p_gen_prim_from_frq"}},
            }
        }

        offline = dashboard.gd20_payload(row, cfg=cfg)

        self.assertEqual(offline["online"], 0)
        self.assertIsNone(offline["running"])
        self.assertIsNone(offline["external_stop"])
        self.assertIsNone(offline["fault_code"])
        self.assertIsNone(offline["frequency_actual_hz"])

        stale = dict(row)
        stale["online"] = 1
        stale["updated_ts"] = now - timedelta(seconds=60)
        aged = dashboard.gd20_payload(stale, cfg=cfg)

        self.assertEqual(aged["online"], 1)
        self.assertIsNone(aged["running"])
        self.assertIsNone(aged["external_stop"])

        live = dict(row)
        live["online"] = 1
        fresh = dashboard.gd20_payload(live, cfg=cfg)

        self.assertEqual(fresh["running"], 1)
        self.assertEqual(fresh["external_stop"], 1)
        self.assertEqual(fresh["fault_code"], 14)


class Em2rsMotionTests(unittest.TestCase):

    def test_homing_button_stays_on_until_the_position_is_valid(self):

        text = (Path(dashboard.BASE_DIR) / "static/js/main.js").read_text(encoding="utf-8")
        body = text.split("function applyEm2rsButtons", 1)[1].split("async function sendEm2rs", 1)[0]
        assigned = re.search(r"homing\.disabled\s*=\s*(\w+)", body)

        self.assertIn("position_valid", body)
        self.assertIsNotNone(assigned)
        self.assertNotEqual(assigned.group(1), "blocked")

    def test_buttons_block_when_the_valve_or_drive_is_offline(self):

        text = (Path(dashboard.BASE_DIR) / "static/js/main.js").read_text(encoding="utf-8")
        body = text.split("function applyEm2rsButtons", 1)[1].split("async function sendEm2rs", 1)[0]

        self.assertIn("online!==1", body)
        self.assertIn("gd20_running!==1", body)


class TemplateCallTests(unittest.TestCase):

    def test_pages_pass_the_request_before_the_template_name(self):

        client = _AppClient(dashboard.app)

        try:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always", DeprecationWarning)
                home = client.get("/")
                manual = client.get("/manual-info")
        finally:
            client.close()

        self.assertEqual(home.status_code, 200)
        self.assertIn('id="homeDrive"', home.text)
        self.assertEqual(manual.status_code, 200)
        self.assertIn('id="manualInfoForm"', manual.text)
        notes = [str(item.message) for item in caught]
        self.assertFalse(any("not the first parameter" in note for note in notes))


class _GraphCursor:

    def __init__(self):

        self.sql = ""
        self.params = ()

    def __enter__(self):

        return self

    def __exit__(self, exc_type, exc, tb):

        return False

    def execute(self, sql, params=None):

        self.sql = sql
        self.params = params

    def fetchall(self):

        return []


class _GraphConn:

    def __init__(self):

        self.cursor_obj = _GraphCursor()

    def cursor(self):

        return self.cursor_obj

    def close(self):

        return None


class GraphQueryTests(unittest.TestCase):

    def test_graph_queries_stay_inside_the_window(self):

        conn = _GraphConn()

        with patch.object(dashboard, "db_connect", return_value=conn):
            dashboard.api_history(6)
            history = (conn.cursor_obj.sql, conn.cursor_obj.params)
            dashboard.api_live(10)
            live = (conn.cursor_obj.sql, conn.cursor_obj.params)

        for sql, params in (history, live):
            self.assertEqual(sql.lower().count("ts >="), 3)
            self.assertEqual(len(params), 4)
            self.assertEqual(params[0], params[2])
            self.assertEqual(params[2], params[3])

    def test_history_rejects_a_window_past_one_day(self):

        with patch.object(dashboard, "db_connect") as connect:
            with self.assertRaises(Exception) as caught:
                dashboard.api_history(99999)

        self.assertEqual(getattr(caught.exception, "status_code", None), 400)
        connect.assert_not_called()

    def test_stats_keep_the_sample_the_graph_drops(self):

        rows = []

        for index in range(2000):
            rows.append({"t3": -999 if index == 10 else 16.0, "t1": 10.0})

        rows[21]["t3"] = 15.7
        rows[22]["t3"] = 16.4
        stats = {item["column"]: item for item in dashboard._stats_from_rows(rows)}
        drawn = dashboard._downsample_rows(rows)

        self.assertEqual(stats["t3"]["n"], 1999)
        self.assertEqual(stats["t3"]["min"], 15.7)
        self.assertEqual(stats["t3"]["max"], 16.4)
        self.assertEqual(stats["t3"]["n_below_81"], 1999)
        self.assertNotIn(15.7, [row["t3"] for row in drawn])

    def test_week_history_does_not_load_the_graph(self):

        archive = {
            "requested": {"window_hours": 168, "channels": []},
            "1h": {"window_hours": 1, "channels": []},
            "24h": {"window_hours": 24, "channels": []},
            "7d": {"window_hours": 168, "channels": []},
        }

        with patch.object(dashboard, "_archive_temperature_stats", return_value=archive):
            with patch.object(dashboard, "db_connect") as connect:
                payload = dashboard.api_history(168)

        connect.assert_not_called()
        self.assertEqual(payload["series"], "omitted")
        self.assertEqual(payload["stats_7d"]["window_hours"], 168)
        self.assertEqual(payload["time"], [])


class GraphScaleTests(unittest.TestCase):

    def test_flow_channels_declare_their_span(self):

        client = _AppClient(dashboard.app)

        try:
            page = client.get("/graph")
        finally:
            client.close()

        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.text.count("l/s (0-12.5)"), 4)
        self.assertIn('value="p4"', page.text)
        self.assertIn('data-unit="l/s (0-12.5)"', page.text)

    def test_pressure_axis_title_follows_the_channel(self):

        text = (Path(dashboard.BASE_DIR) / "static/js/graph.js").read_text(encoding="utf-8")
        draw = text.split("afterDraw", 1)[1].split("function renderChart", 1)[0]

        self.assertNotIn('fillText("kPa"', draw)
        self.assertIn("pressAxisTitle()", draw)
        self.assertIn('drawTitle(chart.scales.yFlow, "l/s")', draw)

    def test_flow_uses_its_own_axis(self):

        text = (Path(dashboard.BASE_DIR) / "static/js/graph.js").read_text(encoding="utf-8")

        self.assertIn('includes("l/s")', text)
        self.assertIn('return "yFlow"', text)
        self.assertIn("yAxisID: axisId", text)


class GraphWindowTests(unittest.TestCase):

    def test_graph_keeps_the_start_of_the_server_window(self):

        text = (Path(dashboard.BASE_DIR) / "static/js/graph.js").read_text(encoding="utf-8")
        limit = int(re.search(r"const MAX_POINTS = (\d+)", text).group(1))
        body = text.split("function limitData", 1)[1].split("function autoScale", 1)[0]
        axis = text.split("x: {", 1)[1].split("yPress:", 1)[0]
        pins = text.split("function pinTimeTicks", 1)[1].split("function renderChart", 1)[0]

        self.assertGreaterEqual(limit, 500)
        self.assertNotIn(".slice(-", body)
        self.assertIn("arr[arr.length - 1]", body)
        self.assertIn("afterBuildTicks: pinTimeTicks", axis)
        self.assertIn("autoSkip: false", axis)
        self.assertNotIn("maxTicksLimit", axis)
        self.assertIn("(limit - 1)", pins)

    def test_downsample_keeps_the_ends_of_a_day(self):

        rows = [
            {"ts": i, "ai2_kpa": None, "pid_feedback_kpa": 1 if i == 4900 else None}
            for i in range(5000)
        ]

        picked = dashboard._downsample_rows(rows, limit=500)

        self.assertEqual(len(picked), 500)
        self.assertEqual(picked[0]["ts"], 0)
        self.assertEqual(picked[-1]["ts"], 4999)


class StaticVersionTests(unittest.TestCase):

    def test_templates_use_the_derived_version(self):

        for path in (Path(dashboard.BASE_DIR) / "templates").glob("*.html"):
            text = path.read_text(encoding="utf-8")
            with self.subTest(template=path.name):
                self.assertNotRegex(text, r"\?v=[A-Za-z0-9_-]")

    def test_version_follows_the_file(self):

        with tempfile.TemporaryDirectory() as tmp:
            asset = Path(tmp) / "a.js"
            asset.write_text("1", encoding="utf-8")
            first = dashboard.static_version("a.js", root=tmp)
            stamp = asset.stat().st_mtime_ns + 1_000_000_000
            os.utime(asset, ns=(stamp, stamp))

            self.assertNotEqual(dashboard.static_version("a.js", root=tmp), first)
            self.assertEqual(dashboard.static_version("missing.js", root=tmp), "0")


class _CommandCursor:

    def __init__(self, conn):

        self.conn = conn
        self.sql = ""

    def __enter__(self):

        return self

    def __exit__(self, exc_type, exc, tb):

        return False

    def execute(self, sql, params=None):

        self.sql = sql
        self.conn.calls.append((sql, params))

    def fetchone(self):

        if "external_stop" in self.sql:
            return {"online": 1, "external_stop": self.conn.external_stop}

        return None


class _CommandConn:

    def __init__(self, external_stop=0):

        self.calls = []
        self.external_stop = external_stop

    def cursor(self):

        return _CommandCursor(self)

    def close(self):

        return None


class _MotionCursor(_CommandCursor):

    def fetchone(self):

        if "em2rs_556_state" in self.sql:
            return self.conn.em2rs

        if "invt_gd20_state" in self.sql:
            return self.conn.gd20

        return None


class _MotionConn(_CommandConn):

    def __init__(self, em2rs, gd20):

        super().__init__()
        self.em2rs = em2rs
        self.gd20 = gd20

    def cursor(self):

        return _MotionCursor(self)


class _PlanCursor:

    def __init__(self, conn):

        self.conn = conn
        self.sql = ""
        self.params = None

    def __enter__(self):

        return self

    def __exit__(self, exc_type, exc, tb):

        return False

    def execute(self, sql, params=None):

        self.sql = sql
        self.params = params
        self.conn.calls.append((sql, params))
        if params and "control_state" in sql and not sql.lstrip().upper().startswith("SELECT"):
            self.conn.values[params[0]] = params[1]

    def fetchone(self):

        if (
            self.params
            and "control_state" in self.sql
            and self.sql.lstrip().upper().startswith("SELECT")
        ):
            return {"value": self.conn.values.get(self.params[0], "")}

        return None


class _PlanConn:

    def __init__(self, values):

        self.values = dict(values)
        self.calls = []

    def cursor(self):

        return _PlanCursor(self)

    def close(self):

        return None


class TestPlanApiTests(unittest.TestCase):

    def setUp(self):

        self.original = dashboard.load_hmi_secrets
        dashboard.load_hmi_secrets = lambda: {"service_password": "", "session_secret": "test-secret"}
        self.client = _AppClient(dashboard.app)
        self.client.cookies.set(
            "hmi_service",
            sign_session("test-secret", int(time.time()) + 60),
        )

    def tearDown(self):

        dashboard.load_hmi_secrets = self.original
        self.client.close()

    def _post(self, path, body, values):

        conn = _PlanConn(values)
        with patch.object(dashboard, "db_connect", return_value=conn):
            return self.client.post(path, json=body), conn

    def test_valve_test_confirm_does_not_write_a_percent(self):

        response, conn = self._post("/api/test-plans/confirm", {"id": "valve_test"}, {})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(conn.values["test_plan"], "valve_test")
        self.assertEqual(conn.values["em2rs_mode"], "MANUAL")
        self.assertEqual(conn.values["valve_test_hold"], "1")
        self.assertNotIn("em2rs_position_pct", conn.values)

    def test_pump_test_does_not_move_the_valve(self):

        response, conn = self._post("/api/test-plans/confirm", {"id": "pump_test"}, {
            "test_plan_snapshot": "{}",
            "em2rs_mode": "MANUAL",
            "em2rs_position_pct": "30",
            "test_frequency_hz": "30",
            "valve_test_hold": "1",
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(conn.values["test_plan"], "pump_test")
        self.assertEqual(conn.values["em2rs_position_pct"], "30")
        self.assertEqual(conn.values["em2rs_mode"], "MANUAL")
        self.assertEqual(conn.values["test_frequency_hz"], "30")
        self.assertEqual(conn.values["test_plan_mode"], "manual")
        self.assertEqual(conn.values["valve_test_hold"], "1")

    def test_pump_confirm_starts_in_manual_at_zero_hz(self):

        response, conn = self._post("/api/test-plans/confirm", {"id": "pump_test"}, {
            "test_plan_snapshot": "{}",
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(conn.values["test_plan_mode"], "manual")
        self.assertEqual(conn.values["test_frequency_hz"], "0")
        self.assertNotIn("em2rs_position_pct", conn.values)

    def test_switching_back_to_the_valve_test_keeps_the_frequency(self):

        response, conn = self._post("/api/test-plans/confirm", {"id": "valve_test"}, {
            "test_plan": "pump_test",
            "test_plan_snapshot": "{}",
            "test_frequency_hz": "30",
            "em2rs_position_pct": "30",
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(conn.values["test_plan"], "valve_test")
        self.assertEqual(conn.values["test_frequency_hz"], "30")
        self.assertEqual(conn.values["em2rs_position_pct"], "30")
        self.assertEqual(conn.values["em2rs_mode"], "MANUAL")

    def test_valve_position_is_stored_while_the_pump_is_stopped(self):

        response, conn = self._post(
            "/api/test-plans/valve",
            {"position_pct": 40},
            {"test_plan": "valve_test"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(conn.values["valve_test_set_pct"], "40")
        self.assertNotIn("em2rs_position_pct", conn.values)
        self.assertEqual(conn.values["em2rs_mode"], "MANUAL")
        self.assertEqual(conn.values["valve_test_hold"], "1")
        self.assertEqual(conn.values["test_plan_set_ready"], "1")

    def test_valve_run_uses_the_stored_position(self):

        response, conn = self._post(
            "/api/test-plans/valve/run",
            {},
            {"test_plan": "valve_test", "valve_test_set_pct": "40", "test_plan_set_ready": "1"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(conn.values["em2rs_position_pct"], "40")
        self.assertEqual(conn.values["valve_test_move"], "run")

    def test_valve_run_without_a_position_is_refused(self):

        response, conn = self._post(
            "/api/test-plans/valve/run",
            {},
            {"test_plan": "valve_test"},
        )

        self.assertEqual(response.status_code, 409)
        self.assertNotIn("em2rs_position_pct", conn.values)

    def test_valve_run_without_set_is_refused(self):

        response, conn = self._post(
            "/api/test-plans/valve/run",
            {},
            {"test_plan": "valve_test", "valve_test_set_pct": "40"},
        )

        self.assertEqual(response.status_code, 409)
        self.assertNotIn("em2rs_position_pct", conn.values)

    def test_frequency_set_arms_run(self):

        response, conn = self._post(
            "/api/test-plans/frequency",
            {"hz": 12.5},
            {"test_plan": "pump_test", "test_plan_mode": "manual"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(conn.values["test_frequency_hz"], "12.5")
        self.assertEqual(conn.values["test_plan_set_ready"], "1")

    def test_pump_run_without_set_is_refused(self):

        response, conn = self._post(
            "/api/gd20/command",
            {"run": True, "service": True, "test_plan": True},
            {"test_plan": "pump_test", "test_frequency_hz": "0"},
        )

        self.assertEqual(response.status_code, 409)
        self.assertNotIn("gd20_run", conn.values)

    def test_confirm_clears_the_set_for_run(self):

        response, conn = self._post("/api/test-plans/confirm", {"id": "pump_test"}, {
            "test_plan_snapshot": "{}",
            "test_plan_set_ready": "1",
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(conn.values["test_plan_set_ready"], "")

    def test_valve_stop_is_stored(self):

        response, conn = self._post(
            "/api/test-plans/valve/stop",
            {},
            {"test_plan": "valve_test"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(conn.values["valve_test_move"], "stop")

    def test_valve_position_is_refused_for_pump_test(self):

        response, conn = self._post(
            "/api/test-plans/valve",
            {"position_pct": 40},
            {"test_plan": "pump_test"},
        )

        self.assertEqual(response.status_code, 409)
        self.assertNotIn("em2rs_position_pct", conn.values)

    def test_ending_the_card_restores_the_snapshot(self):

        snapshot = (
            '{"em2rs_mode":"AUTO","source":"7","gd20_run":"0",'
            '"valve_hold":"","valve_pct":"40","setpoint_kpa":"180"}'
        )
        response, conn = self._post(
            "/api/test-plans/end",
            {},
            {
                "test_plan": "pump_test",
                "test_plan_snapshot": snapshot,
                "em2rs_mode": "MANUAL",
                "em2rs_position_pct": "30",
                "valve_test_hold": "1",
                "test_frequency_hz": "30",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(conn.values["test_plan"], "")
        self.assertEqual(conn.values["test_plan_snapshot"], "")
        self.assertEqual(conn.values["em2rs_mode"], "AUTO")
        self.assertEqual(conn.values["valve_test_hold"], "")
        self.assertEqual(conn.values["test_frequency_hz"], "")
        self.assertEqual(conn.values["gd20_run"], "0")
        self.assertEqual(conn.values["gd20_setpoint_kpa"], "180")
        self.assertEqual(conn.values["em2rs_position_pct"], "30")

    def test_leaving_the_card_restores_the_snapshot(self):

        snapshot = '{"em2rs_mode":"MANUAL","source":"7","valve_pct":"12","valve_hold":"1"}'
        response, conn = self._post(
            "/api/test-plans/leave",
            {},
            {
                "test_plan": "valve_test",
                "test_plan_snapshot": snapshot,
                "em2rs_mode": "MANUAL",
                "valve_test_hold": "1",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(conn.values["test_plan"], "")
        self.assertEqual(conn.values["em2rs_mode"], "MANUAL")
        self.assertEqual(conn.values["em2rs_position_pct"], "12")
        self.assertEqual(conn.values["test_plan_valve_restore"], "1")

    def test_the_card_shows_temperature_pressure_and_flow_columns(self):

        page = (Path(dashboard.BASE_DIR) / "templates" / "test_plans.html").read_text(encoding="utf-8")
        script = (Path(dashboard.BASE_DIR) / "static" / "js" / "test_plans.js").read_text(encoding="utf-8")
        style = (Path(dashboard.BASE_DIR) / "static" / "css" / "style.css").read_text(encoding="utf-8")

        for title, element in (("Temperatures", "planTemps"), ("Pressures", "planPressures"), ("Flows", "planFlows")):
            self.assertIn(f"<h2>{title}</h2>", page)
            self.assertIn(f'id="{element}"', page)

        self.assertIn('fetch("/api/latest"', script)
        self.assertIn("renderSensors(data)", script)
        self.assertIn('pressure ? pressures : flows', script)
        self.assertIn("gd20.ai2_alias", script)
        self.assertNotIn(" mA", script)
        self.assertNotIn("data.i", script)
        self.assertIn("grid-template-columns: repeat(3, minmax(0, 1fr))", style)

    def test_the_card_offers_the_valve_position(self):

        page = (Path(dashboard.BASE_DIR) / "templates" / "test_plans.html").read_text(encoding="utf-8")
        script = (Path(dashboard.BASE_DIR) / "static" / "js" / "test_plans.js").read_text(encoding="utf-8")

        self.assertIn("Valve test", page)
        self.assertIn('id="valveBox"', page)
        self.assertIn("/api/test-plans/valve", script)
        self.assertIn("/api/test-plans/valve/run", script)
        self.assertIn("runBtn.disabled = !state.set_ready", script)
        self.assertIn("test_plan: true", script)
        self.assertIn("/api/test-plans/valve/stop", script)
        self.assertIn("row(pressureName, pressureText)", script)
        self.assertNotIn('id="planPressure"', page)
        self.assertIn("readings.hidden = !plan", script)
        self.assertIn('row("Valve Actual Position"', script)
        self.assertIn('row("State"', script)
        self.assertIn(".actions[hidden]", (Path(dashboard.BASE_DIR) / "static" / "css" / "style.css").read_text(encoding="utf-8"))
        self.assertIn('row("Frequency source"', script)
        self.assertNotIn('row("Valve phase"', script)
        self.assertIn("restores the state from when the card was opened", script)
        self.assertNotIn("pagehide", script)


class ServiceFreshTests(unittest.TestCase):

    def test_session_stays_fresh_for_the_idle_window(self):

        now = datetime(2026, 10, 23, 17, 0, 0)

        self.assertTrue(service_is_fresh("1", now, now, 1800))
        self.assertTrue(service_is_fresh("1", now - timedelta(minutes=30), now, 1800))
        self.assertFalse(
            service_is_fresh("1", now - timedelta(minutes=30, seconds=1), now, 1800)
        )
        self.assertFalse(service_is_fresh("0", now, now, 1800))
        self.assertFalse(service_is_fresh("1", None, now, 1800))


class OperationReadyTests(unittest.TestCase):

    def setUp(self):

        self.now = datetime(2026, 10, 22, 20, 0, 0)
        self.channels = {
            "t3": {"name": "t_gen_in", "ready_min": 75},
            "t6": {"name": "t_cond_in", "ready_max": 28},
        }

    def values(self, gen=80.0, cond=20.0):

        return [None, None, gen, None, None, cond, None, None]

    def series(self, seconds, gen=80.0, cond=20.0, step=5):

        samples = []
        gone = 0

        while gone <= seconds:
            samples.append((
                self.now - timedelta(seconds=seconds - gone),
                self.values(gen, cond),
            ))
            gone += step

        return samples

    def ready(self, samples, hold_s=120):

        return dashboard_ready.operation_ready(
            self.channels,
            samples,
            self.now,
            hold_s=hold_s,
        )

    def test_limits_are_a_generator_minimum_and_a_condenser_ceiling(self):

        self.assertTrue(self.ready(self.series(120), hold_s=120))
        self.assertTrue(self.ready([(self.now, self.values(75, 27.9))], hold_s=0))
        self.assertFalse(self.ready([(self.now, self.values(74.9, 20))], hold_s=0))
        self.assertFalse(self.ready([(self.now, self.values(80, 28))], hold_s=0))
        wide = {
            "t3": {"name": "t_gen_in", "ready_min": 75, "ready_hyst": 2},
            "t6": {"name": "t_cond_in", "ready_max": 28},
        }
        self.assertFalse(dashboard_ready.generator_below_stop(wide, self.values(73, 20)))
        self.assertTrue(dashboard_ready.generator_below_stop(wide, self.values(72.9, 20)))
        self.assertTrue(dashboard_ready.generator_cold(wide, self.values(74, 20)))
        self.assertFalse(dashboard_ready.channel_in_limit(wide["t3"], 76.9))
        self.assertTrue(dashboard_ready.channel_in_limit(wide["t3"], 77))
        self.assertFalse(dashboard_ready.operation_ready(
            wide, [(self.now, self.values(76.9, 20))], self.now, hold_s=0,
        ))
        self.assertTrue(dashboard_ready.operation_ready(
            wide, [(self.now, self.values(77, 20))], self.now, hold_s=0,
        ))
        ceiling = {
            "t3": {"name": "t_gen_in", "ready_min": 75},
            "t6": {
                "name": "t_cond_in",
                "ready_max": 28,
                "ready_hyst": 1,
                "ready_max_stable": 30,
            },
        }
        self.assertFalse(dashboard_ready.condenser_high(ceiling, self.values(80, 29)))
        self.assertTrue(dashboard_ready.condenser_high(ceiling, self.values(80, 29.1)))
        self.assertFalse(dashboard_ready.condenser_high(
            ceiling, self.values(80, 31), stable=True,
        ))
        self.assertTrue(dashboard_ready.condenser_high(
            ceiling, self.values(80, 31.1), stable=True,
        ))
        self.assertFalse(dashboard_ready.condenser_below_start(ceiling, self.values(80, 27)))
        self.assertTrue(dashboard_ready.condenser_below_start(ceiling, self.values(80, 26.9)))
        self.assertFalse(dashboard_ready.channel_in_limit(ceiling["t6"], 27))
        self.assertTrue(dashboard_ready.channel_in_limit(ceiling["t6"], 26.9))
        self.assertFalse(dashboard_ready.operation_ready(
            ceiling, [(self.now, self.values(80, 27))], self.now, hold_s=0,
        ))
        self.assertTrue(dashboard_ready.operation_ready(
            ceiling, [(self.now, self.values(80, 26.9))], self.now, hold_s=0,
        ))

    def test_missing_or_stale_sample_is_not_ready(self):

        self.assertFalse(self.ready([(self.now, self.values(None, 20))], hold_s=0))
        self.assertFalse(self.ready(
            [(self.now - timedelta(seconds=10.1), self.values())],
            hold_s=0,
        ))
        self.assertTrue(self.ready(
            [(self.now - timedelta(seconds=10), self.values())],
            hold_s=0,
        ))
        self.assertFalse(dashboard_ready.operation_ready(self.channels, [], self.now, hold_s=0))

    def test_both_limits_must_hold_for_the_whole_window(self):

        self.assertFalse(self.ready(self.series(60)))
        held = self.series(120)
        self.assertTrue(self.ready(held))
        held[12] = (held[12][0], self.values(70, 20))
        self.assertFalse(self.ready(held))

    def test_a_gap_in_the_samples_breaks_the_hold(self):

        early = self.series(120)
        late_start = self.now - timedelta(seconds=40)
        late = []
        gone = 0
        while gone <= 40:
            late.append((late_start + timedelta(seconds=gone), self.values()))
            gone += 5
        self.assertFalse(self.ready(early[:8] + late))

    def test_configured_start_limits(self):

        cfg = load_config()
        live = read_values()

        # Hodnoty mení zákazník cez Setup-Agent. Test stráži tvar a rozsah, nie snímku.
        for key in (
            "channels.t3.ready_min",
            "channels.t3.ready_hyst",
            "channels.t6.ready_max",
            "channels.t6.ready_max_stable",
            "channels.t6.ready_hyst",
            "channels.t1.ready_min",
            "channels.t1.ready_hyst",
            "start.hold_s",
            "start.stop_hold_s",
            "alarms.ready_max_age_s",
            "alarms.ready_max_gap_s",
            "alarms.cavitation_max_age_s",
            "alarms.cavitation_arm_lookback_s",
        ):
            low, high = KEYS[key].hard
            with self.subTest(key=key):
                self.assertLessEqual(low, live[key])
                self.assertLessEqual(live[key], high)

        self.assertNotIn("ready_max", cfg["channels"]["t3"])
        self.assertNotIn("ready_min", cfg["channels"]["t6"])
        self.assertNotIn("ready_max", cfg["channels"]["t1"])
        self.assertGreater(live["channels.t6.ready_max_stable"], live["channels.t6.ready_max"])
        self.assertLess(live["start.stop_hold_s"], live["start.hold_s"])
        evap = {"t1": {"name": "t_evap_in", "ready_min": 18, "ready_hyst": 1}}
        cold = [16.9, None, 80, None, None, 20, None, None]
        edge = [17.0, None, 80, None, None, 20, None, None]
        top = [19.0, None, 80, None, None, 20, None, None]
        warm = [19.1, None, 80, None, None, 20, None, None]
        self.assertEqual(dashboard_ready.evaporator_band(evap, cold)[1], "low")
        self.assertEqual(dashboard_ready.evaporator_band(evap, edge)[1], "hold")
        self.assertEqual(dashboard_ready.evaporator_band(evap, top)[1], "hold")
        self.assertEqual(dashboard_ready.evaporator_band(evap, warm)[1], "ok")
        self.assertIsNone(dashboard_ready.evaporator_band(evap, [None, None, 80, None, None, 20, None, None])[1])
        self.assertEqual(dashboard_ready.ready_max_age_s(cfg), live["alarms.ready_max_age_s"])
        self.assertEqual(dashboard_ready.ready_max_gap_s(cfg), live["alarms.ready_max_gap_s"])
        self.assertEqual(dashboard_ready.ready_max_age_s({"alarms": {"ready_max_age_s": 20}}), 20)


if __name__ == "__main__":
    unittest.main()


class ChannelLabelTests(unittest.TestCase):

    def test_label_is_shown_and_name_kept_for_lookup(self):

        cfg = {"channels": {
            "t1": {"name": "t_evap_in", "label": "t-evap_in", "unit": "°C"},
            "t2": {"name": "t_gen_out", "unit": "°C"},
            "t3": {"name": "t_gen_in", "label": "NA", "unit": "°C"},
            "t8": {"name": "NA", "label": "x", "unit": "°C"},
        }}

        names, units, ids = dashboard.build_channel_cfg("t", cfg, ids=True)

        self.assertEqual(names[:3], ["t-evap_in", "NA", "NA"])
        self.assertEqual(ids[:3], ["t_evap_in", "t_gen_out", "t_gen_in"])
        self.assertEqual(names[7], "x")
        self.assertEqual(ids[7], "NA")
