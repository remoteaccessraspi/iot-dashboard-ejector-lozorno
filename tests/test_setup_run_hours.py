import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

import app as dashboard
from iot_core.setup import actions, agent as setup_agent, yaml_edit
from iot_core.setup.keys import read_values

ROOT = Path(__file__).resolve().parents[1]
CFG = {"setup_agent": {"enabled": True}, "invt_gd20": {"slave_id": 100}}


# --------------------------------------------------
# FALOŠNÁ DATABÁZA
# --------------------------------------------------

class Cursor:

    def __init__(self, db):
        self.db = db

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, sql, params=None):
        sql = " ".join(sql.split())
        self.db.log.append((sql, params))

        if self.db.fail_on and self.db.fail_on in sql:
            raise RuntimeError("boom")

        if sql.startswith("SELECT run_seconds"):
            self.row = None if self.db.seconds is None else {"run_seconds": self.db.seconds}
        elif "SET run_seconds = 0" in sql:
            self.db.seconds = 0
        elif "SET run_seconds = run_seconds +" in sql:
            self.db.seconds += params[0]
        elif "SET run_seconds = %s" in sql:
            self.db.seconds = params[0]

    def fetchone(self):
        return getattr(self, "row", None)


class Db:

    def __init__(self, seconds=7200, fail_on=None):
        self.seconds = seconds
        self.fail_on = fail_on
        self.log = []
        self.events = []
        self.closed = False

    def cursor(self, *_):
        return Cursor(self)

    def begin(self):
        self.events.append("begin")

    def commit(self):
        self.events.append("commit")

    def rollback(self):
        self.events.append("rollback")

    def close(self):
        self.closed = True


# --------------------------------------------------
# ROZPOZNANIE VETY
# --------------------------------------------------

class IntentTests(unittest.TestCase):

    def test_commands_are_resets(self):

        for text in (
            "Vynuluj run hours",
            "vynuluj RUN HOURS, vymenili sme čerpadlo",
            "Prosím vynulovať run hours",
            "resetuj run hours",
            "Zaćni počítať run hours od nuly",
            "Vynuluj prevádzkové hodiny",
            "vynuluj počítadlo hodín",
            "Po výmene čerpadla vynuluj hodiny behu",
            "Môžeš vynulovať run hours?",
            "Zresetuj počítadlo hodín",
            "Chcem vynulovať run hours",
            "Potrebujem vynulovať run hours po výmene čerpadla",
            "Nastav run hours na nulu",
            "Nastav run hours na 0",
            "Vynulovať run hours",
        ):
            self.assertEqual(actions.intent(text), "reset", text)

    def test_how_questions_are_not_commands(self):

        for text in (
            "Ako vynulujem run hours?",
            "Dá sa vynulovať run hours?",
            "Môžem vynulovať run hours po výmene čerpadla?",
            "Je možné resetovať run hours?",
            "Treba po vynulovaní run hours reštart?",
            "Zmení sa po resete run hours história alebo grafy?",
            "Vymenili sme čerpadlo, treba vynulovať run hours?",
            "Ovplyvní vynulovanie run hours alarmy alebo štart?",
            "Kde sa uloží stará hodnota run hours po resete?",
            "Dá sa vynulovanie run hours vrátiť späť?",
            "Môžem vynulovať run hours, keď čerpadlo beží?",
        ):
            self.assertEqual(actions.intent(text), "how", text)

    def test_other_sentences_are_left_alone(self):

        for text in (
            "Čo znamená RUN HOURS?",
            "Ukáž run hours",
            "Vynuluj počítadlo alarmov",
            "Nevynulúj run hours",
            "Nenuluj run hours",
            "Nastav start.hold_s na 130",
            "Zresetuj alarm",
            "",
            None,
        ):
            self.assertIsNone(actions.intent(text), text)


# --------------------------------------------------
# AGENT
# --------------------------------------------------

class AgentTests(unittest.TestCase):

    def test_command_with_a_stopped_drive_gives_an_action_proposal(self):

        result = setup_agent.run_hours_answer("Vynuluj run hours", False, CFG, read=lambda cfg: 4500000)

        proposal = result["proposal"]
        self.assertFalse(result["question"])
        self.assertEqual(proposal["changes"], [])
        self.assertEqual(len(proposal["actions"]), 1)
        item = proposal["actions"][0]
        self.assertEqual((item["id"], item["old"], item["new"], item["unit"]), ("run_hours_reset", 1250.0, 0.0, "h"))
        self.assertIn("1250.0 h", proposal["warnings"][0])
        self.assertIn("Revert", proposal["warnings"][0])
        self.assertFalse(proposal["restart"])
        self.assertIn("1250", result["reply"])
        self.assertIn("dvakrát", result["reply"])

    def test_running_or_unknown_drive_gives_no_proposal(self):

        for drive in (True, None):
            result = setup_agent.run_hours_answer("Vynuluj run hours", drive, CFG, read=lambda cfg: 100)

            self.assertIsNone(result["proposal"])
            self.assertIn("stojacom", result["reply"])

    def test_unreadable_value_gives_no_proposal(self):

        def broken(cfg):
            raise RuntimeError("db down")

        for read in (broken, lambda cfg: None):
            result = setup_agent.run_hours_answer("Vynuluj run hours", False, CFG, read=read)

            self.assertIsNone(result["proposal"])
            self.assertIn("nepodarilo", result["reply"])

    def test_how_question_explains_without_a_proposal(self):

        def never(cfg):
            raise AssertionError("must not read the database")

        result = setup_agent.run_hours_answer("Ako vynulujem run hours?", False, CFG, read=never)

        self.assertTrue(result["question"])
        self.assertIsNone(result["proposal"])
        self.assertIn("Vynuluj run hours", result["reply"])
        self.assertIn("Revert", result["reply"])

    def test_questions_get_the_matching_fact_not_the_generic_text(self):

        cases = (
            ("Môžem vynulovať run hours, keď čerpadlo beží?", ("Za behu sa to nedá", "stojacom")),
            ("Dá sa vynulovanie run hours vrátiť späť?", ("Revert", "len raz")),
            ("Kde sa uloží stará hodnota run hours po resete?", ("setup-changes.jsonl", "Recent changes")),
            ("Treba po vynulovaní run hours reštart?", ("Reštart netreba",)),
            ("Ovplyvní vynulovanie run hours alarmy alebo štart?", ("nevyvolá alarm", "len počítadlo")),
            ("Zmení sa po resete run hours história alebo grafy?", ("neukladá do histórie", "run_seconds")),
            ("Vymenili sme čerpadlo, treba vynulovať run hours?", ("nie čerpadla", "Vynuluj run hours")),
            ("Ako vynulujem run hours?", ("Vynuluj run hours", "dvakrát Accept")),
        )

        for text, parts in cases:
            result = setup_agent.run_hours_answer(text, False, CFG, read=lambda cfg: 7200)

            self.assertTrue(result["question"], text)
            self.assertIsNone(result["proposal"], text)

            for part in parts:
                self.assertIn(part, result["reply"], text)

        restart = setup_agent.run_hours_answer("Treba po vynulovaní run hours reštart?", False, CFG)["reply"]
        self.assertNotIn("Za behu", restart)
        self.assertNotIn("nevyvolá alarm", restart)

    def test_a_question_never_reads_the_database_or_proposes(self):

        def never(cfg):
            raise AssertionError("must not read the database")

        for text in ("Treba po vynulovaní run hours reštart?", "Ovplyvní vynulovanie run hours alarmy?"):
            self.assertIsNone(setup_agent.run_hours_answer(text, False, CFG, read=never)["proposal"])

    def test_already_zero_gives_no_proposal(self):

        result = setup_agent.run_hours_answer("Vynuluj run hours", False, CFG, read=lambda cfg: 0)

        self.assertIsNone(result["proposal"])
        self.assertIn("už 0 h", result["reply"])

    def test_setting_a_number_is_refused_not_invented(self):

        for text in ("Nastav run hours na 100", "Zmeň run hours na 250,5", "Pridaj k run hours 20 hodín"):
            self.assertEqual(actions.intent(text), "set", text)

            result = setup_agent.run_hours_answer(text, False, CFG, read=lambda cfg: 7200)

            self.assertIsNone(result["proposal"], text)
            self.assertIn("nedajú nastaviť", result["reply"], text)
            self.assertIn("Vynuluj run hours", result["reply"], text)

        self.assertIsNone(actions.intent("Nastav start.hold_s na 130"))
        self.assertIsNone(actions.intent("Ukáž run hours za 24 hodín"))

    def test_old_value_question_matches_in_every_form(self):

        for text in ("Čo sa stane so starou hodnotou run hours po vynulovaní?", "Kde ostane stará hodnota run hours po resete?"):
            reply = setup_agent.run_hours_answer(text, False, CFG)["reply"]

            self.assertIn("setup-changes.jsonl", reply, text)

    def test_other_sentences_return_none(self):

        self.assertIsNone(setup_agent.run_hours_answer("Čo znamená RUN HOURS?", False, CFG))

    def test_ask_answers_before_the_model_and_costs_no_question(self):

        def no_model(*args, **kwargs):
            raise AssertionError("the model must not be called")

        with tempfile.TemporaryDirectory() as folder, \
                patch.object(setup_agent, "_read_run_seconds", return_value=3600):
            result = setup_agent.ask(
                "Vynuluj run hours, vymenili sme čerpadlo", [], read_values(), False, CFG,
                var_dir=folder, client_factory=no_model,
            )
            self.assertFalse((Path(folder) / "setup-usage.json").exists())

        self.assertEqual(result["proposal"]["actions"][0]["old"], 1.0)

    def test_key_proposals_have_no_actions(self):

        result = setup_agent.proposal([{"key": "start.hold_s", "new": "130"}], read_values())

        self.assertEqual(result["actions"], [])

    def test_the_model_cannot_name_the_action(self):

        enum = setup_agent._schema()["json_schema"]["schema"]["properties"]["changes"]["items"]["properties"]["key"]["enum"]

        self.assertFalse([key for key in enum if "run" in key and "hours" in key])

    def test_manual_describes_the_action(self):

        manual = (ROOT / "docs/agent/pravidla.md").read_text(encoding="utf-8")
        start = manual.index("## RUN HOURS (vynulovanie)")
        section = manual[start:manual.index("## Ventil", start)]

        for part in ("Vynuluj run hours", "stojacom meniči", "dvakrát Accept", "Revert", "Reštart netreba", "nenavrhuj `changes`"):
            self.assertIn(part, section)


# --------------------------------------------------
# DATABÁZA
# --------------------------------------------------

class ChangeHotTests(unittest.TestCase):

    def test_reset_sets_zero_in_a_transaction_and_returns_old_and_new(self):

        db = Db(7200)

        self.assertEqual(actions.change_hot(db, 100, actions.RESET), (7200, 0))
        self.assertEqual(db.seconds, 0)
        self.assertEqual(db.events, ["begin", "commit"])
        self.assertIn("FOR UPDATE", db.log[0][0])

    def test_writes_keep_updated_ts(self):

        db = Db(7200)
        actions.change_hot(db, 100, actions.RESET)
        actions.change_hot(db, 100, actions.RESTORE, 600)

        writes = [sql for sql, _ in db.log if sql.startswith("UPDATE")]

        self.assertEqual(len(writes), 2)

        for sql in writes:
            self.assertIn("updated_ts = updated_ts", sql)
            self.assertIn("WHERE device_id = %s", sql)

    def test_restore_adds_to_the_counter(self):

        db = Db(300)

        self.assertEqual(actions.change_hot(db, 100, actions.RESTORE, 4500000), (300, 4500300))

    def test_missing_row_rolls_back(self):

        db = Db(None)

        with self.assertRaises(actions.ActionError):
            actions.change_hot(db, 100, actions.RESET)

        self.assertEqual(db.events, ["begin", "rollback"])

    def test_database_error_rolls_back_and_raises(self):

        db = Db(7200, fail_on="UPDATE")

        with self.assertRaises(RuntimeError):
            actions.change_hot(db, 100, actions.RESET)

        self.assertEqual(db.seconds, 7200)
        self.assertEqual(db.events, ["begin", "rollback"])

    def test_unknown_action_is_refused_before_the_database(self):

        db = Db()

        with self.assertRaises(actions.ActionError):
            actions.change_hot(db, 100, "drop_everything")

        self.assertEqual(db.log, [])
        self.assertEqual(db.events, [])

    def test_only_the_run_seconds_column_of_one_device_is_touched(self):

        db = Db()
        actions.change_hot(db, 100, actions.RESET)

        for sql, params in db.log:
            self.assertIn("invt_gd20_state", sql)
            self.assertNotRegex(sql.upper(), r"\b(DELETE|DROP|ALTER|INSERT|TRUNCATE)\b")

        for sql, params in db.log:
            self.assertEqual(params[-1], 100)

    def test_mirror_archive(self):

        archive = Db(9999)

        self.assertTrue(actions.mirror_archive(lambda: archive, 100, 0))
        self.assertEqual(archive.seconds, 0)
        self.assertTrue(archive.closed)
        self.assertIn("updated_ts = updated_ts", archive.log[0][0])

    def test_mirror_archive_failures_are_reported_not_raised(self):

        def down():
            raise RuntimeError("no archive")

        self.assertFalse(actions.mirror_archive(down, 100, 0))

        broken = Db(1, fail_on="UPDATE")
        self.assertFalse(actions.mirror_archive(lambda: broken, 100, 0))
        self.assertTrue(broken.closed)


# --------------------------------------------------
# ENDPOINT
# --------------------------------------------------

class Request:
    cookies = {}


class EndpointTests(unittest.TestCase):

    def setUp(self):

        self.tmp = Path(tempfile.mkdtemp())
        self.hot = Db(7200)
        self.archive = Db(7200)
        real_append = self.real_append = yaml_edit.append_entry
        real_history = yaml_edit.history
        self.patches = [
            patch.object(dashboard, "_setup_api"),
            patch.object(dashboard, "_drive_running", return_value=False),
            patch.object(dashboard, "current_cfg", return_value=CFG),
            patch.object(dashboard, "db_connect", side_effect=lambda cfg=None: self.hot),
            patch.object(dashboard, "_archive_connect", side_effect=lambda: self.archive),
            patch.object(yaml_edit, "append_entry", side_effect=lambda e: real_append(e, var_dir=self.tmp)),
            patch.object(yaml_edit, "history", side_effect=lambda limit=20: real_history(limit=limit, var_dir=self.tmp)),
        ]

        for item in self.patches:
            item.start()

    def tearDown(self):

        for item in self.patches:
            item.stop()

    def act(self, **body):

        return dashboard.setup_action(Request(), body)

    def log(self):

        path = self.tmp / "setup-changes.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def status(self, **body):

        with self.assertRaises(HTTPException) as caught:
            self.act(**body)

        return caught.exception.status_code

    def test_phone_is_refused_like_the_rest_of_setup(self):

        text = (ROOT / "app.py").read_text(encoding="utf-8")
        start = text.index("def setup_action(")

        self.assertIn("_setup_api(request)", text[start:start + 400])

    def test_reset_writes_zero_to_both_databases_and_logs(self):

        result = self.act(action=actions.RESET, request="Vynuluj run hours", confirmed=True)

        self.assertEqual(self.hot.seconds, 0)
        self.assertEqual(self.archive.seconds, 0)
        self.assertTrue(result["archive"])
        self.assertTrue(self.hot.closed)

        entry = self.log()[0]
        self.assertEqual(entry["action"], "run_hours_reset")
        self.assertEqual(entry["old_seconds"], 7200)
        self.assertEqual(entry["new_seconds"], 0)
        self.assertEqual(entry["changes"], [{"key": "run_hours", "old": 2.0, "new": 0.0}])
        self.assertEqual(entry["request"], "Vynuluj run hours")
        self.assertFalse(entry["restart"])
        self.assertTrue(entry["archive"])
        self.assertTrue(entry["ts"])

    def test_archive_failure_is_reported_and_still_logged(self):

        self.archive.fail_on = "UPDATE"

        result = self.act(action=actions.RESET, confirmed=True)

        self.assertFalse(result["archive"])
        self.assertEqual(self.hot.seconds, 0)
        self.assertFalse(self.log()[0]["archive"])

    def test_needs_confirmation_and_known_action(self):

        self.assertEqual(self.status(action=actions.RESET), 400)
        self.assertEqual(self.status(action=actions.RESET, confirmed="yes"), 400)
        self.assertEqual(self.status(action="other", confirmed=True), 400)
        self.assertEqual(self.hot.seconds, 7200)
        self.assertEqual(self.log(), [])

    def test_refused_when_the_drive_runs_or_is_unknown(self):

        for state in (True, None):
            with patch.object(dashboard, "_drive_running", return_value=state):
                self.assertEqual(self.status(action=actions.RESET, confirmed=True), 409)

        self.assertEqual(self.hot.seconds, 7200)
        self.assertEqual(self.log(), [])

    def test_database_error_changes_nothing_and_hides_details(self):

        self.hot.fail_on = "UPDATE"

        with self.assertRaises(HTTPException) as caught:
            self.act(action=actions.RESET, confirmed=True)

        self.assertEqual(caught.exception.status_code, 500)
        self.assertNotIn("boom", caught.exception.detail)
        self.assertEqual(self.hot.seconds, 7200)
        self.assertEqual(self.log(), [])

    def test_revert_proposal_adds_the_old_hours_back_once(self):

        self.act(action=actions.RESET, confirmed=True)
        self.hot.seconds = 1800
        reset = self.log()[0]

        proposal = dashboard.setup_revert(Request(), {"ts": reset["ts"]})["proposal"]
        item = proposal["actions"][0]

        self.assertEqual((item["id"], item["old"], item["new"], item["ts"]), (actions.RESTORE, 0.5, 2.5, reset["ts"]))

        result = self.act(action=actions.RESTORE, ts=reset["ts"], confirmed=True)

        self.assertEqual(self.hot.seconds, 9000)
        self.assertEqual(self.archive.seconds, 9000)
        self.assertTrue(result["archive"])

        restore = self.log()[1]
        self.assertEqual(restore["action"], "run_hours_restore")
        self.assertEqual(restore["reverts"], reset["ts"])
        self.assertEqual(restore["changes"], [{"key": "run_hours", "old": 0.5, "new": 2.5}])

        self.assertEqual(self.status(action=actions.RESTORE, ts=reset["ts"], confirmed=True), 409)

        with self.assertRaises(HTTPException) as caught:
            dashboard.setup_revert(Request(), {"ts": reset["ts"]})

        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(self.hot.seconds, 9000)

    def test_restore_needs_an_existing_reset(self):

        self.assertEqual(self.status(action=actions.RESTORE, ts=123.0, confirmed=True), 404)
        self.assertEqual(self.status(action=actions.RESTORE, confirmed=True), 404)
        self.assertEqual(self.hot.seconds, 7200)

    def test_a_restore_entry_cannot_be_reverted(self):

        self.act(action=actions.RESET, confirmed=True)
        self.act(action=actions.RESTORE, ts=self.log()[0]["ts"], confirmed=True)

        with self.assertRaises(HTTPException) as caught:
            dashboard.setup_revert(Request(), {"ts": self.log()[1]["ts"]})

        self.assertEqual(caught.exception.status_code, 400)

    def test_key_change_entries_still_revert_as_before(self):

        entry = self.real_append(
            {"request": "x", "confirmed": False, "changes": [{"key": "start.hold_s", "old": 90, "new": 120}], "restart": True},
            var_dir=self.tmp,
        )

        proposal = dashboard.setup_revert(Request(), {"ts": entry["ts"]})["proposal"]

        self.assertEqual(proposal["changes"][0]["key"], "start.hold_s")
        self.assertEqual(proposal["actions"], [])

    def test_run_hours_status_card_still_reads_run_seconds(self):

        row = {"run_seconds": 0}

        self.assertEqual(dashboard.gd20_run_hours(row["run_seconds"]), 0.0)


class ServiceGuardTests(unittest.TestCase):

    def test_needs_service_session(self):

        from tests.system_questions.base import web

        site = web(service=False)

        try:
            self.assertEqual(site.client.post("/api/setup/action", json={}).status_code, 401)
            self.assertEqual(
                site.client.post("/api/setup/action", json={"action": "run_hours_reset", "confirmed": True}).status_code,
                401,
            )
        finally:
            site.close()


# --------------------------------------------------
# KARTA
# --------------------------------------------------

class CardTests(unittest.TestCase):

    def test_front_end_handles_actions_without_innerhtml(self):

        script = (ROOT / "static/js/setup.js").read_text(encoding="utf-8")

        self.assertIn("proposal.actions", script)
        self.assertIn("/api/setup/action", script)
        self.assertIn("confirmed: true", script)
        self.assertIn("run_hours_restore", script)
        self.assertNotIn("innerHTML", script)

    def test_action_proposal_needs_the_second_accept(self):

        script = (ROOT / "static/js/setup.js").read_text(encoding="utf-8")

        self.assertIn("const needConfirm = Boolean(action) ||", script)
        self.assertIn("let armed = !needConfirm;", script)

    def test_service_pages_list_has_the_new_endpoint(self):

        hmi = (ROOT / "tests/system_questions/hmi.py").read_text(encoding="utf-8")

        self.assertIn("/api/setup/action", hmi)


if __name__ == "__main__":
    unittest.main()
