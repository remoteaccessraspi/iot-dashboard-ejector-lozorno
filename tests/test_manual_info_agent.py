import datetime
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from iot_core.manual_info import agent
from iot_core.setup import agent as setup_agent
from iot_core.setup.keys import read_values

ROOT = Path(__file__).resolve().parents[1]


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


class ManualInfoAgentTest(unittest.TestCase):

    def setUp(self):

        self.var = Path(tempfile.mkdtemp())
        self.values = read_values(ROOT)
        self.secrets = patch.object(agent, "load_openai_secrets", return_value={"api_key": "test"})
        self.secrets.start()

    def tearDown(self):

        self.secrets.stop()
        shutil.rmtree(self.var)

    def _ask(self, answer, text="ako funguje start", cfg=None):

        client = _Client(answer)
        result = agent.ask(
            text,
            [],
            self.values,
            False,
            cfg or {},
            var_dir=self.var,
            client_factory=lambda key, timeout: client,
        )
        return result, client

    def test_wiring_reply_matches_setup(self):

        def fail(key, timeout):
            raise AssertionError("a wiring question does not call the model")

        text = "na ktoru svorku je t_gen_in"
        result = agent.ask(
            text, [], self.values, False, {}, var_dir=self.var, client_factory=fail,
        )

        self.assertEqual(result, {"reply": setup_agent.wiring_answer(text, self.values)["reply"]})
        self.assertIn("svorka 7", result["reply"])
        self.assertNotIn("proposal", result)
        self.assertFalse((self.var / "manual-info-usage.json").exists())

    def test_archive_reply_matches_setup(self):

        def fail(key, timeout):
            raise AssertionError("an archive question does not call the model")

        text = (
            "test pripojenia k db. zisti aka bola minimalna a maximalna "
            "teplota za posledny mesiac t_evap_in"
        )
        sample = {
            "hours": 24 * 30,
            "edges": {
                "t1": {
                    "min": {"value": 14.8, "ts": datetime.datetime(2026, 12, 6, 4, 41, 3)},
                    "max": {"value": 20.4, "ts": datetime.datetime(2026, 11, 7, 11, 23)},
                }
            },
        }

        def read(spec):
            return sample

        with patch.object(setup_agent, "_read_measurement", read):
            result = agent.ask(
                text, [], self.values, False, {}, var_dir=self.var, client_factory=fail,
            )
            expected = setup_agent.measurement_answer(text, self.values, read=read)

        self.assertEqual(result, {"reply": expected["reply"]})
        self.assertIn("14,8 °C", result["reply"])
        self.assertIn("20,4 °C", result["reply"])
        self.assertNotIn("proposal", result)
        self.assertFalse((self.var / "manual-info-usage.json").exists())

    def test_manual_valve_move_in_stop_matches_setup(self):

        def fail(key, timeout):
            raise AssertionError("a stopped manual valve move does not call the model")

        text = "je mozne nastavit expanzny ventil manualne aj ked stroj je v rezime stop"
        result = agent.ask(text, [], self.values, False, {}, var_dir=self.var, client_factory=fail)

        self.assertEqual(result, {"reply": setup_agent.valve_manual_stop_answer(text)["reply"]})
        self.assertIn("sám nespustí", result["reply"])
        self.assertNotIn("proposal", result)

    def test_expansion_modes_match_setup(self):

        def fail(key, timeout):
            raise AssertionError("expansion Manual and Auto do not call the model")

        text = "ako funguje expanzny menic v manualnom a automatickom rezime"
        result = agent.ask(text, [], self.values, False, {}, var_dir=self.var, client_factory=fail)

        self.assertEqual(result, {"reply": setup_agent.valve_mode_answer(text, self.values)["reply"]})
        self.assertIn("Expanzný menič v systéme nie je", result["reply"])
        self.assertNotIn("P00.06", result["reply"])

    def test_manual_homing_matches_setup(self):

        def fail(key, timeout):
            raise AssertionError("a manual homing question does not call the model")

        text = "kedy je mozne spustit rucne hominig"
        result = agent.ask(text, [], self.values, False, {}, var_dir=self.var, client_factory=fail)

        self.assertEqual(result, {"reply": setup_agent.homing_answer(text)["reply"]})
        self.assertIn("sám nespustí", result["reply"])
        self.assertNotIn("vždy", result["reply"])

    def test_valve_control_questions_match_setup(self):

        def fail(key, timeout):
            raise AssertionError("a fixed valve question does not call the model")

        text = "Vykoná sa posun expanzného ventilu zadaný počas STOP, keď čerpadlo neskôr nabehne?"
        result = agent.ask(text, [], self.values, False, {}, var_dir=self.var, client_factory=fail)

        self.assertEqual(result, {"reply": setup_agent.valve_later_move_answer(text)["reply"]})
        self.assertIn("sám nespustí", result["reply"])
        self.assertNotIn("počká", result["reply"])

    def test_theoretical_valve_position_matches_setup(self):

        def fail(key, timeout):
            raise AssertionError("a theoretical valve position does not call the model")

        text = "viem v akej aktualnej polohe je ventil, aspon teoreticky, kedze nemame polohove snimace"
        result = agent.ask(text, [], self.values, False, {}, var_dir=self.var, client_factory=fail)

        self.assertEqual(result, {"reply": setup_agent.valve_position_answer(text)["reply"]})
        self.assertIn("počítadla krokov", result["reply"])

    def test_reboot_display_before_homing_matches_setup(self):

        def fail(key, timeout):
            raise AssertionError("a reboot display question does not call the model")

        text = "co sa bude zobrazovat po reboote pred platnym homingom"
        result = agent.ask(text, [], self.values, False, {}, var_dir=self.var, client_factory=fail)

        self.assertEqual(result, {"reply": setup_agent.valve_reboot_display_answer(text)["reply"]})
        self.assertIn("Homing required", result["reply"])

    def test_channel_catalog_matches_setup(self):

        def fail(key, timeout):
            raise AssertionError("a channel catalog does not call the model")

        text = "napis s v odrazkach cislo kanalu device a jeho alias"
        result = agent.ask(
            text, [], self.values, False, {}, var_dir=self.var, client_factory=fail,
        )

        self.assertEqual(result, {"reply": setup_agent.channel_catalog()})
        self.assertNotIn("proposal", result)

    def test_a_rename_is_explained_without_a_proposal(self):

        result, client = self._ask(
            {"reply": "Zmenu robí karta Setup-Agent v servise.", "changes": [{"key": "channels.t1.label", "new": "x"}]},
            text="premenuj t_evap_in na t-evap_in",
        )

        self.assertEqual(result, {"reply": (
            "Zmenu zobrazovaného názvu kanála t1 z t_evap_in na t-evap_in "
            "robí karta Setup-Agent v servisnom režime. Interné meno t_evap_in ostáva."
        )})
        self.assertIsNone(client.sent)
        self.assertNotIn("changes", result)
        self.assertNotIn("proposal", result)

    def test_reply_only_no_proposal_fields(self):

        result, client = self._ask(
            {"reply": "Systém štartuje po držaní teplôt.", "changes": [{"key": "x", "new": "1"}]},
            cfg={"manual_info_agent": {"code_lookup": False}},
        )

        self.assertEqual(result, {"reply": "Systém štartuje po držaní teplôt."})
        self.assertNotIn("proposal", result)
        self.assertNotIn("changes", result)
        schema = client.sent["response_format"]["json_schema"]["schema"]
        self.assertEqual(schema["required"], ["reply"])
        self.assertNotIn("changes", schema["properties"])
        self.assertIn("Manuál agenta Assistant", client.sent["messages"][0]["content"])
        self.assertIn("Nič z nich sa cez túto kartu nemení", client.sent["messages"][1]["content"])
        self.assertIn("bez kruhu", client.sent["messages"][0]["content"])
        self.assertNotIn("Setup-Agent ju nemení", client.sent["messages"][0]["content"])

    def test_code_lookup_is_off_when_disabled(self):

        _, client = self._ask(
            {"reply": "x"},
            text="ako sa zachova t_cond_in",
            cfg={"manual_info_agent": {"code_lookup": False}},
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
        self.assertEqual(result, {"reply": "Pri stabilnom meniči stop až nad 31 °C."})
        self.assertNotIn("proposal", result)
        self.assertNotIn("changes", result)
        self.assertEqual(client.sent[0]["tool_choice"], "required")
        self.assertIn("bez kruhu", client.sent[0]["messages"][0]["content"])

    def test_a_card_label_question_must_read_the_code(self):

        self.assertTrue(agent._needs_code([
            {"role": "user", "content": "Čo znamená položka INVT na karte Step-Driver?"},
        ]))
        self.assertFalse(agent._needs_code([
            {"role": "user", "content": "Ako sa volá táto karta?"},
        ]))

    def test_park_start_circle_rules_reach_the_assistant(self):

        _, client = self._ask({"reply": "x"}, text="kedy sa spusti menic a ventil")
        sent = client.sent["messages"][0]["content"]

        self.assertIn("Park na `park_percent` štart meniča neblokuje", sent)
        self.assertIn("falošný kruh", sent)
        self.assertIn("t_evap_in` bežné RUN neblokuje", sent)

    def test_empty_text_is_refused(self):

        with self.assertRaises(agent.AgentError):
            self._ask({"reply": "x"}, text="  ")

    def test_long_text_is_refused_before_call(self):

        with self.assertRaises(agent.AgentError):
            self._ask({"reply": "x"}, text="x" * 1001)

    def test_daily_limit_is_separate_from_setup(self):

        answer = {"reply": "ok"}
        cfg = {"manual_info_agent": {"daily_limit": 1}}
        self._ask(answer, cfg=cfg)

        with self.assertRaises(agent.AgentError):
            self._ask(answer, cfg=cfg)

        self.assertTrue((self.var / "manual-info-usage.json").exists())
        self.assertFalse((self.var / "setup-usage.json").exists())

    def test_usage_counts_questions(self):

        self._ask({"reply": "x"})
        summary = agent.usage_summary({}, var_dir=self.var)

        self.assertEqual(summary, {"questions_today": 1, "daily_limit": 100})

    def test_pi_abbreviation_does_not_rename_a_card(self):

        def fail(key, timeout):
            raise AssertionError("a card name does not call the model")

        renamed = agent.ask(
            "Premenuj kartu Temp na Raspberry",
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )
        missed = agent.ask(
            "Premenuj Pi na Teploty",
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )
        menu = agent.ask(
            "Premenuj kartu Main na raspi",
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )

        self.assertNotIn("proposal", renamed)
        self.assertNotIn("Navrhujem", renamed["reply"])
        self.assertIn("Setup-Agent", renamed["reply"])
        self.assertIn("CK-3083ES", renamed["reply"])
        self.assertIn("nie je karta", missed["reply"])
        self.assertIn("Main", menu["reply"])
        self.assertNotIn("vykonáva", menu["reply"])
        channel = agent.ask(
            "Premenuj t_gen_in na pi",
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )
        self.assertIn("t3", channel["reply"])
        self.assertIn("t_gen_in ostáva", channel["reply"])
        self.assertNotIn("Navrhujem", channel["reply"])
        with patch.object(setup_agent, "_read_pi_record", return_value={
            "model": "Raspberry Pi 4 Model B Rev 1.5",
            "revision": "c03115",
            "os": "Debian GNU/Linux 13 (trixie)",
            "kernel": "6.18.34+rpt-rpi-v8",
            "mem_mb": 3795,
        }):
            board = agent.ask(
                "aka je konfiguracia pi",
                [],
                self.values,
                False,
                {},
                var_dir=self.var,
                client_factory=fail,
            )
        self.assertEqual(set(board), {"reply"})
        self.assertIn("3795 MB", board["reply"])
        sentence = "Su labely priradene senzorom spravne?"
        labels = agent.ask(
            sentence,
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )
        self.assertEqual(labels, {"reply": setup_agent.sensor_label_answer(sentence)["reply"]})
        inventory = "analyzuj hmi karty, co obsahuju"
        cards = agent.ask(
            inventory,
            [],
            self.values,
            False,
            {},
            var_dir=self.var,
            client_factory=fail,
        )
        self.assertEqual(cards, {"reply": setup_agent.hmi_cards_answer(inventory, self.values)["reply"]})
        meaning = "Co znamena PID feedback?"
        item = agent.ask(meaning, [], self.values, False, {}, var_dir=self.var, client_factory=fail)
        self.assertEqual(item, {"reply": setup_agent.item_meaning_answer(meaning)["reply"]})
        self.assertIn("iný riadok ako AI2", item["reply"])
        self.assertNotIn("Navrhujem", board["reply"])
        self.assertFalse((self.var / "manual-info-usage.json").exists())

    def test_disabled_agent(self):

        with self.assertRaises(agent.AgentError):
            self._ask({"reply": "x"}, cfg={"manual_info_agent": {"enabled": False}})

    def test_broken_json_is_reported(self):

        with self.assertRaises(agent.AgentError):
            self._ask("nie je json")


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
                    "changes": [{"key": "channels.t6.ready_max", "new": "30"}],
                }),
                tool_calls=None,
            )

        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


if __name__ == "__main__":
    unittest.main()
