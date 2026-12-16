import datetime
import json
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from iot_core.setup import agent, services
from iot_core.setup.manual_pdf import excerpts as pdf_excerpts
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

    def test_current_loop_dimensions_come_from_the_pdf(self):

        text = pdf_excerpts("ake su rozmery modulu pre prudove slucky")
        readme = (ROOT / "docs/manuals/CK_7082E_Cursor_Manuals/README.md").read_text(encoding="utf-8")

        self.assertIn("CK-7082E", text)
        self.assertIn("95 mm", text)
        self.assertIn("110 mm", text)
        self.assertIn("30 mm", text)
        self.assertNotIn("CK-3083ES", text)
        self.assertNotIn("95 mm", readme)
        index = (ROOT / "docs/lozorno/inventory.md").read_text(encoding="utf-8")
        self.assertIn("prúdovej slučky", index)
        self.assertIn("CK-7082E", index)
        self.assertIn("95 mm", index)
        self.assertIn("110 mm", index)
        self.assertIn("30 mm", index)
        self.assertEqual(pdf_excerpts("kedy system sam zastavi pri kavitacii"), "")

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
        self.assertIn("P00.06 required_value 7 sa pri štarte a zo Setup-Agent nezapisuje", text)
        self.assertIn("Karta Test-Plans", text)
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

    def test_p1_terminals_come_from_the_wiring_table(self):

        def fail(key, timeout):
            raise AssertionError("a wiring question does not call the model")

        result = agent.ask(
            "na ktory pin je pripojene cidlo p1",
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
        self.assertIn("p1 je prúdová slučka 4–20 mA na CK-7082E, tá istá slučka ako i1.", reply)
        self.assertIn("Mínus je svorka 1, plus je svorka 2.", reply)
        self.assertNotIn("slave", reply.lower())
        self.assertNotIn("0x", reply)
        self.assertFalse((self.var / "setup-usage.json").exists())

    def test_temperature_terminals_come_from_the_wiring_table(self):

        def fail(key, timeout):
            raise AssertionError("a wiring question does not call the model")

        result = agent.ask(
            "na ktoru svorku je t_gen_in",
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )

        self.assertIn("svorka 7", result["reply"])
        self.assertIn("svorky 8 a 9", result["reply"])
        self.assertIn("PT100", result["reply"])

    def test_drive_analog_input_has_no_terminal_in_the_table(self):

        def fail(key, timeout):
            raise AssertionError("a wiring question does not call the model")

        result = agent.ask(
            "na ktory pin je p_gen_prim_from_frq",
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )

        self.assertIn("AI2", result["reply"])
        self.assertNotIn("svorka 11", result["reply"])
        self.assertNotIn("svorka 12", result["reply"])

    def test_shared_wiring_name_asks_which_channel(self):

        def fail(key, timeout):
            raise AssertionError("a wiring question does not call the model")

        values = {
            **self.values,
            "channels.t1.label": "rovnaky",
            "channels.p6.label": "rovnaky",
        }
        result = agent.ask(
            "na ktory pin je rovnaky",
            [],
            values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )

        self.assertTrue(result["question"])
        self.assertIsNone(result["proposal"])
        self.assertIn("t1", result["reply"])
        self.assertIn("p6", result["reply"])

    def test_archive_extremes_do_not_call_the_model(self):

        text = (
            "test pripojenia k db. zisti aka bola minimalna a maximalna "
            "teplota za posledny mesiac t_evap_in"
        )
        sample = {
            "hours": 24 * 30,
            "edges": {
                "t1": {
                    "min": {"value": 14.800000190734863, "ts": datetime.datetime(2026, 12, 6, 4, 41, 3)},
                    "max": {"value": 20.399999618530273, "ts": datetime.datetime(2026, 11, 7, 11, 9, 31)},
                }
            },
        }

        def fail(key, timeout):
            raise AssertionError("an archive question does not call the model")

        def read(spec):
            self.assertEqual(spec["rows"][0]["channels"][0], "t1")
            self.assertEqual(spec["hours"], 24 * 30)
            self.assertTrue(spec["connection"])
            return sample

        with patch.object(agent, "_read_measurement", read):
            result = agent.ask(text, [], self.values, False, {}, var_dir=self.var, client_factory=fail)

        self.assertIsNone(agent.wiring_answer(text, self.values))
        self.assertIsNone(result["proposal"])
        self.assertFalse(result["question"])
        self.assertIn("Pripojenie k archívu meraní je v poriadku.", result["reply"])
        self.assertIn("t_evap_in za posledných 30 dní: minimum 14,8 °C (6. 12. 2026 04:41), maximum 20,4 °C (7. 11. 2026 11:09).", result["reply"])
        self.assertNotIn("svorka", result["reply"].lower())
        self.assertNotIn("3306", result["reply"])
        self.assertFalse((self.var / "setup-usage.json").exists())

    def test_temperature_criterion_without_a_period_stays_with_the_model(self):

        result, client = self._ask(
            {"reply": "x", "understood": "", "question": True, "changes": []},
            text="aka je minimalna teplota t_evap_in",
        )

        self.assertIsNotNone(client.sent)
        self.assertIsNone(result["proposal"])

    def test_archive_failure_does_not_invent_a_temperature(self):

        def fail(key, timeout):
            raise AssertionError("an archive failure does not call the model")

        def read(spec):
            raise RuntimeError("down")

        with patch.object(agent, "_read_measurement", read):
            result = agent.ask(
                "maximalna teplota t_gen_in za posledny tyzden",
                [],
                self.values,
                False,
                {},
                var_dir=self.var,
                client_factory=fail,
            )

        self.assertIn("K archívu meraní sa nepripojím.", result["reply"])
        self.assertNotIn("°C", result["reply"])
        self.assertIsNone(result["proposal"])

    def test_where_connected_still_answers_from_the_wiring_table(self):

        def fail(key, timeout):
            raise AssertionError("a wiring question does not call the model")

        result = agent.ask(
            "kde je pripojeny t_evap_in",
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )

        self.assertIn("svorka 1", result["reply"])
        self.assertIn("svorky 2 a 3", result["reply"])
        self.assertIn("PT100", result["reply"])
        self.assertIsNone(result["proposal"])

    def test_wiring_without_a_known_channel_stays_with_the_model(self):

        _, client = self._ask(
            {"reply": "x", "understood": "", "question": True, "changes": []},
            text="na ktory pin je pripojeny snimac xyz",
        )

        self.assertIn("| i1, p1 | NA | 1 | 2 |", client.sent["messages"][0]["content"])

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

    def test_average_and_share_come_from_the_archive(self):

        def fail(key, timeout):
            raise AssertionError("a statistic does not call the model")

        def read(spec):
            if spec["kind"] == "average":
                return {"hours": 1, "stats": {"t3": {"av": 15.36, "n": 682}}}
            self.assertEqual(spec["threshold"], 81)
            self.assertEqual(spec["direction"], "below")
            return {"hours": 24, "stats": {"t3": {"n": 100, "below": 100, "above": 0}}}

        with patch.object(agent, "_read_measurement", read):
            average = agent.ask(
                "aky je priemer teploty t_gen_in za poslednu hodinu",
                [],
                self.values,
                False,
                {},
                var_dir=self.var,
                client_factory=fail,
            )
            share = agent.ask(
                "kolko percent vzoriek t_gen_in za posledny den je pod 81",
                [],
                self.values,
                False,
                {},
                var_dir=self.var,
                client_factory=fail,
            )

        self.assertIn("priemer 15,4 °C z 682 platných vzoriek", average["reply"])
        self.assertIn("pod 81 °C je 100 % (100 z 100 platných vzoriek)", share["reply"])
        self.assertIsNone(average["proposal"])
        self.assertFalse((self.var / "setup-usage.json").exists())

    def test_open_alarms_and_event_counts_come_from_the_database(self):

        def fail(key, timeout):
            raise AssertionError("an alarm list does not call the model")

        def read(spec):
            if spec["kind"] == "open":
                return {
                    "kind": "open",
                    "rows": [
                        {"class": "ALARM", "code": "CAVITATION", "condition_on": 0, "ack_ts": None},
                        {"class": "WARNING", "code": "T_GEN_LOW", "condition_on": 1, "ack_ts": None},
                    ],
                }
            self.assertEqual(spec["hours"], 24 * 7)
            return {"kind": "events", "hours": spec["hours"], "rows": []}

        with patch.object(agent, "_read_alarms", read):
            opened = agent.ask(
                "ktore alarmy su teraz otvorene na liste",
                [],
                self.values,
                False,
                {},
                var_dir=self.var,
                client_factory=fail,
            )
            counted = agent.ask(
                "kolko alarmovych udalosti vzniklo za poslednych 7 dni",
                [],
                self.values,
                False,
                {},
                var_dir=self.var,
                client_factory=fail,
            )

        self.assertIn("CAVITATION je alarm, podmienka už neplatí, čaká na Ack", opened["reply"])
        self.assertIn("T_GEN_LOW je warning, podmienka platí, Ack nemá", opened["reply"])
        self.assertNotIn("100", opened["reply"])
        self.assertIn("nevznikla žiadna alarmová udalosť", counted["reply"])
        self.assertIsNone(agent.alarm_answer("kedy je kavitacia cerveny alarm"))
        self.assertIsNone(opened["proposal"])

    def test_pi_board_temperature_is_not_measured(self):

        def fail(key, timeout):
            raise AssertionError("a Pi temperature question does not call the model")

        result = agent.ask(
            "Meria sa teplota Pi?",
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )

        self.assertIsNone(result["proposal"])
        self.assertIn("Nie.", result["reply"])
        self.assertIn("PT100", result["reply"])
        self.assertIsNone(agent.pi_temperature_answer("aka je teplota t_gen_in"))

    def test_pi_configuration_comes_from_the_board_record(self):

        def fail(key, timeout):
            raise AssertionError("a Pi configuration question does not call the model")

        record = {
            "model": "Raspberry Pi 4 Model B Rev 1.5",
            "revision": "c03115",
            "os": "Debian GNU/Linux 13 (trixie)",
            "kernel": "6.18.34+rpt-rpi-v8",
            "mem_mb": 3795,
        }

        with patch.object(agent, "_read_pi_record", return_value=record):
            result = agent.ask(
                "aka je konfiguracia pi",
                [],
                self.values,
                False,
                {},
                var_dir=self.var,
                client_factory=fail,
            )

        self.assertIsNone(result["proposal"])
        self.assertIn("Raspberry Pi 4 Model B Rev 1.5", result["reply"])
        self.assertIn("c03115", result["reply"])
        self.assertIn("trixie", result["reply"])
        self.assertIn("6.18.34+rpt-rpi-v8", result["reply"])
        self.assertIn("3795 MB", result["reply"])
        self.assertIn("Teplota dosky sa nemeria", result["reply"])
        self.assertIsNone(agent.pi_configuration_answer("aka je konfiguracia menica"))

    def test_sensor_labels_are_answered_from_the_files(self):

        def fail(key, timeout):
            raise AssertionError("a sensor-label check does not call the model")

        result = agent.ask(
            "Su labely priradene senzorom spravne?",
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )

        self.assertIsNone(result["proposal"])
        self.assertIn("t3 t_gen_in", result["reply"])
        self.assertIn("i6 a p6 p_gen_prim", result["reply"])
        self.assertIn("0 až 1500 kPa", result["reply"])
        self.assertIn("Label NA majú t8, i1, i2, i3, p1, p2, p3", result["reply"])
        self.assertIn("podľa mena", result["reply"])
        self.assertIsNone(agent.sensor_label_answer("Premenuj t_gen_in na pi"))

    def test_manual_valve_move_in_stop_does_not_call_the_model(self):

        def fail(key, timeout):
            raise AssertionError("a stopped manual valve move does not call the model")

        result = agent.ask(
            "je mozne nastavit expanzny ventil manualne aj ked stroj je v rezime stop",
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )

        self.assertIsNone(result["proposal"])
        self.assertIn("Prepnutie expanzného ventilu do Manual ide aj v STOP", result["reply"])
        self.assertIn("označí ako videný", result["reply"])
        self.assertIn("sám nespustí", result["reply"])
        self.assertIn("Pump test", result["reply"])
        self.assertIsNone(agent.valve_manual_stop_answer("nastav park_percent na 10"))

    def test_expansion_modes_are_the_valve_not_the_drive(self):

        def fail(key, timeout):
            raise AssertionError("expansion Manual and Auto do not call the model")

        text = "ako funguje expanzny menic v manualnom a automatickom rezime"
        result = agent.ask(text, [], self.values, False, {}, var_dir=self.var, client_factory=fail)

        self.assertIsNone(result["proposal"])
        self.assertIn("Expanzný menič v systéme nie je", result["reply"])
        self.assertIn("0 až 100 %", result["reply"])
        self.assertIn("dolaďuje tlak výparníka p7", result["reply"])
        self.assertIn("0,18", result["reply"])
        self.assertNotIn("P00.06", result["reply"])
        self.assertIsNone(agent.valve_mode_answer(
            "ako funguje menic v manualnom a automatickom rezime", self.values,
        ))

    def test_manual_homing_conditions_do_not_call_the_model(self):

        def fail(key, timeout):
            raise AssertionError("a manual homing question does not call the model")

        result = agent.ask(
            "kedy je mozne spustit rucne hominig",
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )

        self.assertIsNone(result["proposal"])
        self.assertIn("len v režime Manual", result["reply"])
        self.assertIn("Prvý Homing", result["reply"])
        self.assertIn("sám nespustí", result["reply"])
        self.assertIn("V Auto sa Homing neprijme", result["reply"])
        self.assertIn("Pump test", result["reply"])
        self.assertNotIn("vždy", result["reply"])

    def test_valve_control_questions_do_not_call_the_model(self):

        def fail(key, timeout):
            raise AssertionError("a fixed valve question does not call the model")

        expected = {
            "Dá sa v režime Auto poslať expanzný ventil na zadané percentá?": "neberie",
            "Čo spraví doladenie p7, keď obsluha prepne expanzný ventil do Manual?": "hneď ukončí",
            "Kde sa zadáva žiadaný tlak p7 expanzného ventilu a je tento kľúč v YAML?": "nie do YAML",
            "Nad koľko percent Auto doladenie expanzný ventil neotvorí?": "nad 50 %",
            "Pri akej odchýlke p7 expanzný ventil v Auto z pokoja ide a pri akej odchýlke doladenie skončí?": "1,98 kPa",
            "Kam ide expanzný ventil po STOP, keď je v režime Manual?": "park 50 %",
            "Vykoná sa posun expanzného ventilu zadaný počas STOP, keď čerpadlo neskôr nabehne?": "sám nespustí",
        }

        for text, piece in expected.items():
            result = agent.ask(text, [], self.values, False, {}, var_dir=self.var, client_factory=fail)
            self.assertIsNone(result["proposal"], text)
            self.assertIn(piece, result["reply"], text)

        band = agent.valve_trim_band_answer(
            "Pri akej odchýlke p7 expanzný ventil v Auto z pokoja ide a pri akej odchýlke doladenie skončí?"
        )
        self.assertIn("1,08 kPa alebo menšia", band["reply"])
        self.assertIn("nie je odchýlka p7", band["reply"])

    def test_theoretical_valve_position_does_not_call_the_model(self):

        def fail(key, timeout):
            raise AssertionError("a theoretical valve position does not call the model")

        result = agent.ask(
            "viem v akej aktualnej polohe je ventil, aspon teoreticky, kedze nemame polohove snimace",
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )

        self.assertIsNone(result["proposal"])
        self.assertIn("počítadla krokov", result["reply"])
        self.assertIn("0 krokov je 0 %", result["reply"])
        self.assertIn("600 krokov", result["reply"])
        self.assertIn("MATCH znamená zhodu počítadla", result["reply"])
        self.assertIn("Prvý Homing ide aj pri stojacom meniči", result["reply"])

    def test_reboot_display_before_homing_does_not_call_the_model(self):

        def fail(key, timeout):
            raise AssertionError("a reboot display question does not call the model")

        result = agent.ask(
            "co sa bude zobrazovat po reboote pred platnym homingom",
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )

        self.assertIsNone(result["proposal"])
        self.assertIn("Homing required", result["reply"])
        self.assertIn("HOMING_MOVE", result["reply"])
        self.assertIn("HOMING_ZERO", result["reply"])
        self.assertIn("OFFLINE", result["reply"])
        self.assertIn("surové počítadlo", result["reply"])
        self.assertIn("Requested a Pulse check sú pomlčka", result["reply"])

    def test_hmi_cards_list_comes_from_the_screens(self):

        def fail(key, timeout):
            raise AssertionError("an HMI card list does not call the model")

        result = agent.ask(
            "analyzuj hmi karty, co obsahuju",
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )

        self.assertIsNone(result["proposal"])
        for piece in (
            "Main", "Graph", "Assistant", "Setup-Agent", "t_evap_in", "t_evap_out",
            "PT100", "Clear alarm", "Autoscale", "RUN HOURS", "na mobile",
        ):
            self.assertIn(piece, result["reply"])
        self.assertIn(self.values["card.ck_3083es_8ch"], result["reply"])
        self.assertIn(self.values["card.em2rs_556"], result["reply"])
        self.assertNotIn("templates/", result["reply"])
        self.assertIsNone(agent.hmi_cards_answer("Premenuj kartu Temp na Raspberry", self.values))

    def test_card_item_meanings_come_from_the_screen(self):

        def fail(key, timeout):
            raise AssertionError("an item meaning does not call the model")

        expected = {
            "Co znamena READY na karte Main?": "NOT READY",
            "Co znamena EXT STOP?": "S4",
            "Co znamena AUTO START na karte Main?": "čakajúca obnova",
            "Co znamena RUN HOURS?": "sekúnd RUN",
            "Co znamena Setpoint command na karte menica?": "Riadok Setpoint",
            "Co znamena PID feedback?": "iný riadok ako AI2",
            "Co znamena polozka AI2 na karte menica?": "slučka i6",
            "Co znamena DC bus?": "voltoch",
            "Co znamena Pulse check na karte ventilu?": "DIFFERENT",
            "Co znamena Phase na karte ventilu?": "TRIM_SETTLE",
            "Co znamena polozka INVT na karte ventilu?": "spätná väzba mínus žiadaná hodnota",
            "Co znamena Homing na karte ventilu?": "650 krokov",
            "Co znamena LIVE na grafe?": "posledných 10 min",
            "Co znamena Autoscale na grafe?": "Full",
            "Co znamena Clear alarm na karte ventilu?": "potvrdí len alarm tohto ventilu",
            "Co znamena RUN in service mode?": "S4 ostáva",
        }

        for text, piece in expected.items():
            result = agent.ask(text, [], self.values, False, {}, var_dir=self.var, client_factory=fail)
            self.assertIsNone(result["proposal"], text)
            self.assertIn(piece, result["reply"], text)

        self.assertIsNone(agent.item_meaning_answer("Co znamena phase?"))
        self.assertFalse((self.var / "setup-usage.json").exists())
        self.assertFalse((self.var / "setup-usage.json").exists())
        self.assertFalse((self.var / "setup-usage.json").exists())
        self.assertIsNone(agent.pi_configuration_answer("Meria sa teplota Pi?"))
        self.assertFalse((self.var / "setup-usage.json").exists())

    def test_step_driver_items_come_from_the_screen(self):

        def fail(key, timeout):
            raise AssertionError("a Step-Driver item does not call the model")

        expected = {
            "Co znamena ONLINE na karte ventilu?": "budič ventilu odpovedá",
            "Co znamena OFFLINE na karte ventilu?": "neodpovedá",
            "Co znamena AUTO na karte ventilu?": "sivý stav",
            "Co znamena MANUAL na karte ventilu?": "zelený stav",
            "Co znamena RUNNING na karte ventilu?": "práve ide",
            "Co znamena STOP na karte ventilu?": "sivý stav, keď budič práve nejde",
            "Co znamena ALARM na karte ventilu?": "poruchy pohybu",
            "Co znamena OK na karte ventilu?": "poruchu pohybu nemá",
            "Co znamena tlacidlo Manual na karte ventilu?": "prepne ventil do Manual",
            "Co znamena tlacidlo Auto na karte ventilu?": "prepne ventil do Auto",
            "Co znamena Position 0-100 % na karte ventilu?": "nie Actual",
            "Co znamena minus a plus pri polohe na karte ventilu?": "Príkaz nepošlú",
            "Co znamena SET polohy na karte ventilu?": "Mimo rozsahu sa nepošle",
            "Co znamena Setpoint na karte ventilu?": "žiadaný tlak p7",
            "Co znamena SET setpointu na karte ventilu?": "rozsahu na štítku",
            "Co znamena Mode na karte ventilu?": "AUTO alebo MANUAL",
            "Co znamena Requested na karte ventilu?": "posledná zadaná poloha",
            "Co znamena Actual na karte ventilu?": "600 krokov je 100 %",
            "Co znamena p_evap_prim na karte ventilu?": "nameraný tlak p7",
            "Co znamena Last DB write na karte ventilu?": "starší ako 15 s",
            "Co znamena Values unchanged since na karte ventilu?": "uložené hodnoty ventilu",
            "Co znamena Phase na karte ventilu?": "TRIM_HOLD",
            "som na karte step driver, ale neviem zmenit position": "menič nebeží a poloha už je platná",
            "preco nejde zmenit polohu ventilu": "RUN in service mode",
            "preco je position siva na karte ventilu": "pole zelené",
        }

        for text, piece in expected.items():
            result = agent.ask(text, [], self.values, False, {}, var_dir=self.var, client_factory=fail)
            self.assertIsNone(result["proposal"], text)
            self.assertIn(piece, result["reply"], text)

    def test_card_alias_follows_the_device_not_a_pi_abbreviation(self):

        def fail(key, timeout):
            raise AssertionError("a card alias does not call the model")

        def ask(text):
            return agent.ask(text, [], self.values, False, {}, var_dir=self.var, client_factory=fail)

        temp = ask("Premenuj kartu Temp na Raspberry")
        drive = ask("Premenuj INVT GD20 na raspi")
        valve = ask("Premenuj Step-Driver na Pi")
        loops = ask("Zmeň alias Loop na RPi")
        channel = ask("Premenuj t_gen_in na pi")
        host = ask("Premenuj raspberry na raspi")
        miss = ask("Premenuj Pi na Teploty")
        typo = ask("Premenuj raspbery na Pi")
        main = ask("Premenuj kartu Main na raspi")
        named = ask("Ako sa volá zariadenie raspberry a aký má alias?")
        taken = ask("Premenuj Temp na Loop")

        self.assertEqual(
            [(c["key"], c["new"]) for c in temp["proposal"]["changes"]],
            [("card.ck_3083es_8ch", "Raspberry")],
        )
        self.assertEqual(drive["proposal"]["changes"][0]["key"], "card.invt_gd20")
        self.assertEqual(drive["proposal"]["changes"][0]["new"], "raspi")
        self.assertEqual(valve["proposal"]["changes"][0]["key"], "card.em2rs_556")
        self.assertEqual(valve["proposal"]["changes"][0]["new"], "Pi")
        self.assertEqual(loops["proposal"]["changes"][0]["key"], "card.ck_7082e_8ch")
        self.assertEqual(loops["proposal"]["changes"][0]["new"], "RPi")
        self.assertEqual(channel["proposal"]["changes"][0]["key"], "channels.t3.label")
        self.assertEqual(channel["proposal"]["changes"][0]["new"], "pi")
        for refused in (host, miss, typo, main, named):
            self.assertIsNone(refused["proposal"])
        self.assertIn("nie je karta", miss["reply"])
        self.assertIn(str(self.values["card.ck_3083es_8ch"]), miss["reply"])
        self.assertIn("Main", main["reply"])
        self.assertIn("riadiaci počítač", named["reply"])
        self.assertIn("CK-3083ES", named["reply"])
        self.assertEqual(taken["proposal"]["changes"], [])
        self.assertIn("rovnaký názov", taken["reply"])
        renamed = dict(self.values)
        renamed["card.ck_3083es_8ch"] = "Pi"
        own = agent.card_alias_answer("Premenuj Pi na Teploty", renamed, propose=True)
        self.assertEqual(own["proposal"]["changes"][0]["key"], "card.ck_3083es_8ch")
        self.assertEqual(own["proposal"]["changes"][0]["new"], "Teploty")
        self.assertFalse((self.var / "setup-usage.json").exists())

    def test_communication_loss_is_answered_per_device(self):

        def fail(key, timeout):
            raise AssertionError("a communication-loss question does not call the model")

        result = agent.ask(
            "Čo sa stane, keď vypadne komunikácia so zariadením?",
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )

        self.assertIsNone(result["proposal"])
        self.assertIn("COMM_LOSS", result["reply"])
        self.assertIn("park 50 %", result["reply"])
        self.assertIn("STOP nepošle", result["reply"])
        self.assertIn("Teploty pritom ostávajú", result["reply"])
        self.assertIsNone(agent.comm_loss_answer("aká je teplota t_gen_in"))

    def test_loop_warning_becomes_alarm_when_the_drive_starts(self):

        def fail(key, timeout):
            raise AssertionError("a loop-warning question does not call the model")

        result = agent.ask(
            "Ostane warning prúdovej slučky alarmom, keď menič medzitým nabehne?",
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )

        self.assertIsNone(result["proposal"])
        self.assertIn("Áno", result["reply"])
        self.assertIn("ostane ALARM", result["reply"])
        self.assertIn("i6, i7 a i8", result["reply"])
        self.assertIsNone(agent.loop_warning_answer("aká je teplota t_gen_in"))

    def test_start_from_a_temperature_asks_which_edge(self):

        def fail(key, timeout):
            raise AssertionError("an ambiguous start does not call the model")

        result = agent.ask(
            "Štart generátora od 85 °C. Spomaľ PID. Zavri ventil.",
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )

        self.assertTrue(result["question"])
        self.assertIsNone(result["proposal"])
        self.assertIn("81", result["reply"])
        self.assertIn("79", result["reply"])
        self.assertIn("P09.04", result["reply"])
        self.assertIn("karte ventilu", result["reply"])
        self.assertNotIn("navrhujem", result["reply"].lower())

    def test_state_message_names_the_soft_and_hard_range(self):

        text = agent._state_message(self.values, False)

        self.assertIn("start.hold_s = 120", text)
        self.assertIn("mäkký rozsah 30 až 600", text)
        self.assertIn("tvrdý rozsah 5 až 3600", text)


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
