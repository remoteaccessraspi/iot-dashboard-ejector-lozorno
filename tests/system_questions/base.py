"""Spoločný základ pre otázky o vlastnostiach systému.

Každá otázka má odpoveď po slovensky a kontrolu, ktorá tú istú vlastnosť
overí proti YAML, kódu alebo spustenému kódu. Odpoveď sa teda nehodnotí
odhadom: ak sa kód zmení, kontrola spadne.
"""

from datetime import datetime, timedelta
from pathlib import Path

from iot_core.core.config import load_settings

ROOT = Path(__file__).resolve().parents[2]
CFG = load_settings()
NOW = datetime(2026, 12, 1, 12, 0, 0)

QUESTIONS = []


def q(area, question, answer, source, check):

    QUESTIONS.append({
        "id": len(QUESTIONS) + 1,
        "area": area,
        "question": question,
        "answer": answer,
        "source": source,
        "check": check,
    })


def text(path):

    return (ROOT / path).read_text(encoding="utf-8")


def has(path, *parts):

    body = text(path)
    return all(part in body for part in parts)


def lacks(path, *parts):

    body = text(path)
    return all(part not in body for part in parts)


# --------------------------------------------------
# ALARM BOOK Z REÁLNEJ KONFIGURÁCIE
# --------------------------------------------------

def new_book(cfg=None):

    """Kniha alarmov nastavená z YAML ako v masteri, ale nad pamäťou, bez DB a bez mailu."""

    from iot_core.runners.modbus_master import alarm_book
    from tests.test_alarm_book import MemoryRepo

    book = alarm_book(cfg or CFG)
    repo = MemoryRepo()
    book.repo = repo
    book.sent = []
    book.notifier = book.sent.append
    book.start_check = lambda: True
    return book, repo


def drive(repo, ts, **extra):

    row = {
        "device_id": 100,
        "online": 1,
        "running": 1,
        "status_code": 1,
        "fault_code": 0,
        "external_stop": 0,
        "ai2_kpa": 810.0,
        "frequency_actual_hz": 40.0,
        "updated_ts": ts,
        "pid_setpoint_kpa": None,
        "pid_feedback_kpa": None,
    }
    row.update(extra)
    repo.gd20 = row


def stopped(repo, ts, **extra):

    row = {"running": 0, "status_code": 3, "frequency_actual_hz": 0.0}
    row.update(extra)
    drive(repo, ts, **row)


def temps(repo, ts, gen=85.0, cond=20.0, evap=25.0):

    repo.temperature = {
        "ts": ts, "t1": evap, "t2": None, "t3": gen, "t4": None,
        "t5": None, "t6": cond, "t7": None, "t8": None,
    }


def at(seconds):

    return NOW + timedelta(seconds=seconds)


def state(repo, code, source, device_id):

    return repo.get_state(None, code, source, device_id)


# --------------------------------------------------
# FALOŠNÁ ZBERNICA A DATABÁZA
# --------------------------------------------------

class FakeReply:

    def __init__(self, registers):

        self.registers = registers

    def isError(self):

        return False


class FakeClient:

    def __init__(self, registers):

        self.registers = registers
        self.calls = []

    def read_holding_registers(self, **kwargs):

        self.calls.append(kwargs)
        return FakeReply(list(self.registers))


class FakeCursor:

    def __init__(self, log):

        self.log = log
        self.lastrowid = 7

    def __enter__(self):

        return self

    def __exit__(self, *_args):

        return False

    def execute(self, sql, params=None):

        self.log.append((" ".join(sql.split()), params))


class FakeDb:

    def __init__(self):

        self.log = []

    def cursor(self, *_args):

        return FakeCursor(self.log)

    def rollback(self):

        return None


# --------------------------------------------------
# WEB
# --------------------------------------------------

class Web:

    """Aplikácia bez DB a bez zápisu servisného príznaku. Heslo servisu je v teste prázdne."""

    def __init__(self):

        from unittest.mock import patch
        import app as dashboard
        from tests.test_hmi_service import _AppClient

        self.dashboard = dashboard
        self.hmi = {"service_password": "", "session_secret": "test-secret"}
        self.original = dashboard.load_hmi_secrets
        dashboard.load_hmi_secrets = lambda: self.hmi
        self.patches = [
            patch.object(dashboard, "store_service_session"),
            patch.object(dashboard, "_end_test_plan"),
        ]
        for item in self.patches:
            item.start()
        self.client = _AppClient(dashboard.app)

    def login(self):

        response = self.client.post("/api/hmi/service", json={"password": ""})
        assert response.status_code == 200
        return self

    def close(self):

        for item in self.patches:
            item.stop()
        self.dashboard.load_hmi_secrets = self.original


def web(service=False, agent=None):

    site = Web()

    if service:
        site.login()

    if agent:
        site.client.user_agent = agent

    return site
