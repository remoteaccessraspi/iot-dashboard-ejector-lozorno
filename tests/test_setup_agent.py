import json
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from iot_core.setup import agent, services
from iot_core.setup.manuals import excerpts
from iot_core.setup.keys import EM2RS, GD20, read_values
from iot_core.setup.yaml_edit import edit_text
from iot_core.setup.program import code_sheet, program_sheet, runtime_sheet
from iot_core.setup.system_doc import PATH as SYSTEM_DOC, _chapters, excerpts as system_excerpts

ROOT = Path(__file__).resolve().parents[1]

# Kľúče, ktoré zákazník mení cez Setup. Test nesmie závisieť od ich živej hodnoty.
PINNED = {
    "start.hold_s": 120,
    "start.stop_hold_s": 15,
    "channels.t3.ready_min": 80,
    "channels.t3.ready_hyst": 1,
    "recipients": ["service@example.com"],
}
RAMP = {
    "invt_gd20.parameters.acceleration_time.required_value": 5.0,
    "invt_gd20.parameters.deceleration_time.required_value": 5.0,
}


class _Client:

    def __init__(self, answer):

        self.answer = answer
        self.sent = None
        self.chat = SimpleNamespace(completions=self)

    def create(self, **kwargs):

        self.sent = kwargs
        content = self.answer if isinstance(self.answer, str) else json.dumps(self.answer)
        message = SimpleNamespace(content=content)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


class SetupAgentTest(unittest.TestCase):

    def setUp(self):

        self.var = Path(tempfile.mkdtemp())
        self.values = {**read_values(ROOT), **PINNED}
        self.secrets = patch.object(agent, "load_openai_secrets", return_value={"api_key": "test"})
        self.secrets.start()

    def tearDown(self):

        self.secrets.stop()
        shutil.rmtree(self.var)

    def _ask(self, answer, text="zmena", cfg=None):

        client = _Client(answer)
        result = agent.ask(text, [], self.values, False, cfg or {}, var_dir=self.var,
                           client_factory=lambda key, timeout: client)
        return result, client

    def test_proposal_is_checked_by_python(self):

        result, client = self._ask({
            "reply": "Navrhujem.",
            "understood": "hysteréza generátora 2",
            "question": False,
            "changes": [{"key": "channels.t3.ready_hyst", "new": "2"}],
        })

        change = result["proposal"]["changes"][0]
        self.assertEqual((change["key"], change["new"], change["confirm"]), ("channels.t3.ready_hyst", 2, False))
        self.assertTrue(result["proposal"]["restart"])
        self.assertIn("start from 82", result["proposal"]["edges"][0])
        self.assertIn("Manuál agenta Setup", client.sent["messages"][0]["content"])
        self.assertIn("channels.t3.ready_min = 80", client.sent["messages"][1]["content"])

    def test_bad_value_from_model_becomes_error(self):

        result, _ = self._ask({
            "reply": "ok",
            "understood": "",
            "question": False,
            "changes": [{"key": "start.stop_hold_s", "new": "500"}],
        })

        self.assertEqual(result["proposal"]["changes"], [])
        self.assertTrue(result["proposal"]["errors"])

    def test_question_drops_changes(self):

        result, _ = self._ask({
            "reply": "Myslíte stred alebo hranu?",
            "understood": "",
            "question": True,
            "changes": [{"key": "channels.t3.ready_min", "new": "85"}],
        })

        self.assertIsNone(result["proposal"])

    def test_emails_are_split(self):

        result, _ = self._ask({
            "reply": "ok",
            "understood": "",
            "question": False,
            "changes": [{"key": "recipients", "new": "a@example.com, b@example.com"}],
        })

        self.assertEqual(result["proposal"]["changes"][0]["new"], ["a@example.com", "b@example.com"])
        self.assertFalse(result["proposal"]["restart"])

    def test_broken_json_is_reported(self):

        with self.assertRaises(agent.AgentError):
            self._ask("nie je json")

    def test_missing_key_is_reported(self):

        with patch.object(agent, "load_openai_secrets", return_value={}):
            with self.assertRaises(agent.AgentError):
                self._ask({"reply": "x", "understood": "", "question": True, "changes": []})

    def test_daily_limit(self):

        answer = {"reply": "x", "understood": "", "question": True, "changes": []}
        cfg = {"setup_agent": {"daily_limit": 1}}
        self._ask(answer, cfg=cfg)

        with self.assertRaises(agent.AgentError):
            self._ask(answer, cfg=cfg)

    def test_usage_counts_questions(self):

        self._ask({"reply": "x", "understood": "", "question": True, "changes": []})
        summary = agent.usage_summary({}, var_dir=self.var)

        self.assertEqual(summary, {"questions_today": 1, "daily_limit": 100})

    def test_old_usage_file_keeps_question_count(self):

        today = time.strftime("%Y-%m-%d")
        (self.var / "setup-usage.json").write_text(json.dumps({
            "date": today,
            "count": 4,
            "today_tokens": 100,
            "month_usd": 0.5,
        }))

        summary = agent.usage_summary({}, var_dir=self.var)

        self.assertEqual(summary["questions_today"], 4)

    def test_long_text_is_refused_before_call(self):

        with self.assertRaises(agent.AgentError):
            self._ask({}, text="x" * 1001)

    def test_pid_question_attaches_the_drive_manual(self):

        text = excerpts("ako sa nastavuje pid regulator na frekvencnom menici")

        self.assertIn("PID_CONTROL.md", text)
        self.assertIn("P09.04", text)
        self.assertNotIn("/CURSOR_INSTRUCTIONS.md", text)
        self.assertNotIn("CK_TP7", text)
        self.assertNotIn("0x", text)

    def test_installed_loop_manuals_show_rtu(self):

        paths = (
            ROOT / "docs/manuals/CK_7082E_Cursor_Manuals/CONFIGURATION.md",
            ROOT / "docs/manuals/CK_3043ES_3083ES_Cursor_Manuals/VARIABLES.md",
        )

        for path in paths:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("protocol: tcp", text)
            self.assertIn("method: rtu", text)

    def test_reboot_homing_manual_matches_the_master(self):

        motion = (ROOT / "docs/manuals/EM2RS_556_Cursor_Manuals/MOTION_CONTROL.md").read_text(encoding="utf-8")
        variables = (ROOT / "docs/manuals/EM2RS_556_Cursor_Manuals/VARIABLES.md").read_text(encoding="utf-8")
        sent = excerpts("co spravi ventil po rebote raspberry")

        self.assertNotIn("bez explicitného schválenia zakázaný", motion)
        self.assertIn("reboote Raspberry Pi", motion)
        self.assertIn("park_percent", motion)
        self.assertNotIn("false po reštarte alebo strate referencie", variables)
        self.assertIn("reboote Raspberry Pi", sent)
        self.assertNotIn("bez explicitného schválenia zakázaný", sent)

    def test_stepper_question_gets_the_whole_driver_setup(self):

        text = excerpts("ako je nastaveny step motor driver")

        self.assertIn("EM2RS_556_Cursor_Manuals/CONFIGURATION.md", text)
        self.assertLess(text.index("EM2RS"), text.index("INVT") if "INVT" in text else len(text))
        self.assertIn("Pr5.00", text)
        self.assertIn("0,8 A", text)
        self.assertIn("absolútna poloha", text)
        self.assertNotIn("mechanický predpoklad", text)

    def test_system_description_answers_behavior_and_hides_access(self):

        text = system_excerpts("kedy system sam zastavi pri kavitacii")

        self.assertIn("Kavitácia", text)
        self.assertIn("p_gen_prim_from_frq", text)
        self.assertIn("min_kpa", text)
        self.assertNotIn("750", text)
        self.assertNotIn("0x", text)
        self.assertNotIn("password", text.lower())
        self.assertNotIn("100.126", text)
        self.assertNotIn("dbeaver", text.lower())
        self.assertNotIn("@", text)

    def test_system_description_ignores_an_unrelated_sentence(self):

        self.assertEqual(system_excerpts("abcdef xyzzy"), "")

    def test_yaml_chapters_reach_the_description_without_secrets(self):

        chapters = _chapters()
        titles = [title for title, _text in chapters]
        loops = "Riadiaci systém / Prúdové slučky a konverzia (CK-7082E)"

        self.assertTrue(any(title.endswith("common.yaml") for title in titles))
        self.assertTrue(any("invt_gd20.yaml" in title for title in titles))
        self.assertIn(loops, titles)
        self.assertIn("iot-converter", dict(chapters)[loops])
        self.assertNotIn("###{", SYSTEM_DOC.read_text(encoding="utf-8"))

        self.assertFalse(any("secrets.yaml" in title for title in titles))
        body = "\n".join(text for _title, text in chapters)
        self.assertNotIn("sk-proj", body)
        self.assertNotIn("admin_key", body)
        self.assertNotIn("session_secret", body)
        self.assertNotIn("archive_readonly", body)

    def test_behavior_question_reaches_the_model(self):

        _, client = self._ask(
            {"reply": "x", "understood": "", "question": True, "changes": []},
            text="kedy system sam zastavi pri kavitacii",
        )
        sent = "\n".join(item["content"] for item in client.sent["messages"])

        self.assertIn("Opis riadiaceho systému", sent)
        self.assertNotIn("password", sent.lower())

    def test_criteria_sentence_attaches_no_manual(self):

        self.assertEqual(excerpts("hystereza generatora 2 stupne"), "")

    def test_wiring_table_reaches_the_model(self):

        _, client = self._ask({"reply": "x", "understood": "", "question": True, "changes": []})
        sent = client.sent["messages"][0]["content"]

        self.assertIn("| t3 | t_gen_in | 7 | 8 | 9 |", sent)
        self.assertIn("| i7, p7 | p_evap_prim | 13 | 14 |", sent)

    def test_secrets_never_reach_model(self):

        _, client = self._ask({"reply": "x", "understood": "", "question": True, "changes": []})
        sent = json.dumps(client.sent["messages"], ensure_ascii=False)

        self.assertNotIn("api_key:", sent)
        self.assertNotIn("password", sent)

    def test_code_sheet_says_what_the_master_writes(self):

        root = self.var / "root"

        for name in (EM2RS, GD20):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / name, root / name)

        doc = (root / GD20).read_text(encoding="utf-8")
        for path, value in RAMP.items():
            doc = edit_text(doc, tuple(path.split(".")), value)
        (root / GD20).write_text(doc, encoding="utf-8")

        text = code_sheet(root)

        self.assertIn("Pr0.00 = 200 pulzov na otáčku", text)
        self.assertIn("Pr5.00 = 0,8 A (slovo 8)", text)
        self.assertIn("absolútna poloha", text)
        self.assertIn("P00.01 = 2, len keď menič stojí", text)
        self.assertIn("P00.11 = 5 s, aj keď menič beží", text)
        self.assertIn("P00.12 = 5 s, aj keď menič beží", text)
        self.assertIn("P00.06 required_value 7 master nezapisuje ani nečíta", text)
        self.assertIn("pressure_interlock", text)
        self.assertIn("pid_defaults", text)
        self.assertNotIn("0x", text)

    def test_runtime_sheet_uses_the_last_sample_and_hides_addresses(self):

        journal = "\n".join([
            "GD20 ts=2026-11-17 14:49:10 f=0.0 fset=35.0 dc=321.1 V=0.0 I=0.0 rpm=0 "
            "sp=0.0 fb=0.0 ai2=97.5 fault=0 ext=False status=3 run=0",
            "EM2RS ts=2026-11-17 14:49:10 status=CONFIG_MATCH pr0=200/200 pr5=8/8 "
            "mode=1 pos=300 speed=50/50 acc=100/100 dec=100/100 pause=0 gd20=no/-811.5",
            "GD20 setup P00.01 0x0001 2 == 2",
            "EM2RS setup pulse_per_revolution 0x0001 100 -> 200",
            "GD20 setup P05.04 0x0504 deferred until STOP",
        ])
        text = runtime_sheet(journal)

        self.assertIn("stojí, STOP", text)
        self.assertIn("kontrolované hodnoty sedia", text)
        self.assertIn("Pr5.00 8/8 (0,8 A)", text)
        self.assertIn("P00.01: sedí, hodnota 2", text)
        self.assertIn("Pr0.00: pri štarte zapísané z 100 na 200", text)
        self.assertIn("P05.04: zápis odložený, kým menič stojí", text)
        self.assertNotIn("0x", text)

    def test_program_sheet_reaches_the_model(self):

        _, client = self._ask(
            {"reply": "x", "understood": "", "question": True, "changes": []},
            text="ako je nastaveny step motor driver",
        )
        sent = "\n".join(item["content"] for item in client.sent["messages"])

        self.assertIn("## Čo kód robí", sent)
        self.assertIn("## Čo program práve hlási", sent)
        self.assertIn("search_code", sent)
        self.assertNotIn("0x", program_sheet(""))

    def test_code_lookup_is_off_when_disabled(self):

        _, client = self._ask(
            {"reply": "x", "understood": "", "question": True, "changes": []},
            cfg={"setup_agent": {"code_lookup": False}},
        )

        self.assertNotIn("tools", client.sent)
        self.assertNotIn("search_code", client.sent["messages"][-2]["content"])

    def test_code_lookup_reads_before_the_answer(self):

        client = _LookupClient()
        result = agent.ask(
            "ako sa zachova t_cond_in",
            [],
            self.values,
            True,
            {},
            var_dir=self.var,
            client_factory=lambda key, timeout: client,
        )
        tool = client.sent[1]["messages"][-1]

        self.assertEqual(tool["role"], "tool")
        self.assertIn("condenser_high", tool["content"])
        self.assertNotIn("0x", tool["content"])
        self.assertIsNone(result["proposal"])
        self.assertEqual(client.sent[0]["tool_choice"], "required")

    def test_channel_catalog_lists_number_device_and_alias(self):

        def fail(key, timeout):
            raise AssertionError("catalog does not call the model")

        result = agent.ask(
            "napis s v odrazkach cislo kanalu device a jeho alias",
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )
        reply = result["reply"]

        self.assertIsNone(result["proposal"])
        self.assertFalse(result["question"])
        self.assertEqual(reply, agent.channel_catalog())
        self.assertIn("CK-3083ES, alias ", reply)
        self.assertIn("t1 — t_evap_in", reply)
        self.assertIn("t8 — t8", reply)
        self.assertIn("CK-7082E, alias ", reply)
        self.assertIn("i4 — condenser_flow", reply)
        self.assertIn("p6 — p_gen_prim", reply)
        self.assertIn("INVT GD20, alias ", reply)
        self.assertIn("EM2RS-556, alias ", reply)
        self.assertNotIn("0x", reply)
        self.assertNotIn("svork", reply.lower())
        self.assertFalse((self.var / "setup-usage.json").exists())

    def test_a_rename_is_not_a_channel_catalog(self):

        self.assertFalse(agent.is_channel_catalog("Kartu Temp premenuj na Teploty"))
        self.assertFalse(agent.is_channel_catalog("na ktoru svorku je t3"))

    def test_display_rename_does_not_call_the_model(self):

        def fail(key, timeout):
            raise AssertionError("a display rename does not call the model")

        result = agent.ask(
            "oprav t_gen_in na t_gen_in_test",
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )
        change = result["proposal"]["changes"][0]

        self.assertEqual((change["key"], change["new"]), ("channels.t3.label", "t_gen_in_test"))
        self.assertEqual(result["proposal"]["edges"], [])
        self.assertIn("t_gen_in", result["reply"])
        self.assertFalse((self.var / "setup-usage.json").exists())

    def test_rename_of_evaporator_label(self):

        result = agent.label_change("Premenuj t_evap_in na t-evap_in", self.values)

        self.assertEqual(result["proposal"]["changes"][0]["key"], "channels.t1.label")
        self.assertEqual(result["proposal"]["changes"][0]["new"], "t-evap_in")

    def test_shared_name_asks_which_channel(self):

        def fail(key, timeout):
            raise AssertionError("an ambiguous rename does not call the model")

        result = agent.ask(
            "skry p_gen_prim",
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )

        self.assertTrue(result["question"])
        self.assertIsNone(result["proposal"])
        self.assertIn("i6", result["reply"])
        self.assertIn("p6", result["reply"])

    def test_a_number_after_oprav_stays_with_the_model(self):

        result, client = self._ask(
            {"reply": "x", "understood": "", "question": True, "changes": []},
            text="oprav t_gen_in na 85",
        )

        self.assertIsNotNone(client.sent)
        self.assertIsNone(result["proposal"])

    def test_a_rename_does_not_force_code_lookup(self):

        self.assertFalse(agent._needs_code([
            {"role": "user", "content": "oprav t_gen_in na t_gen_in_test"},
        ]))
        self.assertTrue(agent._needs_code([
            {"role": "user", "content": "ako sa zachova t_gen_in"},
        ]))

    def test_a_card_label_question_must_read_the_code(self):

        self.assertTrue(agent._needs_code([
            {"role": "user", "content": "Čo znamená položka INVT na karte Step-Driver?"},
        ]))
        self.assertFalse(agent._needs_code([
            {"role": "user", "content": "Hysteréza generátora 2 stupne"},
        ]))


class _LookupClient:

    def __init__(self):

        self.sent = []
        self.chat = SimpleNamespace(completions=self)

    def create(self, **kwargs):

        self.sent.append(kwargs)

        if len(self.sent) == 1:
            call = SimpleNamespace(
                id="call_1",
                function=SimpleNamespace(
                    name="search_code",
                    arguments=json.dumps({"query": "condenser_high"}),
                ),
            )
            message = SimpleNamespace(content=None, tool_calls=[call])
        else:
            message = SimpleNamespace(
                content=json.dumps({
                    "reply": "Pri stabilnom meniči stop až nad 31 °C.",
                    "understood": "",
                    "question": True,
                    "changes": [],
                }),
                tool_calls=None,
            )

        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


class SetupServicesTest(unittest.TestCase):

    def test_restart_pending_after_write(self):

        starts = {"iot-master": 100.0, "iot-db-archive": 100.0, "iot-dashboard": 50.0}

        self.assertTrue(services.restart_pending([{"ts": 60, "restart": True}], starts))
        self.assertFalse(services.restart_pending([{"ts": 40, "restart": True}], starts))
        self.assertFalse(services.restart_pending([{"ts": 60, "restart": False}], starts))
        self.assertFalse(services.restart_pending([{"ts": 60, "restart": True}], None))


if __name__ == "__main__":
    unittest.main()
