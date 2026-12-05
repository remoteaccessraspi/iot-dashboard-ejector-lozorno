import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from iot_core.manual_info import agent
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

    def test_wiring_table_reaches_the_assistant(self):

        _, client = self._ask({"reply": "x"}, text="na ktoru svorku je t_gen_in")
        sent = client.sent["messages"][0]["content"]

        self.assertIn("| t3 | t_gen_in | 7 | 8 | 9 |", sent)
        self.assertIn("| i7, p7 | p_evap_prim | 13 | 14 |", sent)
        self.assertNotIn("Setup-Agent ju nemení", sent)

    def test_reply_only_no_proposal_fields(self):

        result, client = self._ask({"reply": "Systém štartuje po držaní teplôt."})

        self.assertEqual(result, {"reply": "Systém štartuje po držaní teplôt."})
        self.assertNotIn("proposal", result)
        self.assertNotIn("changes", result)
        schema = client.sent["response_format"]["json_schema"]["schema"]
        self.assertEqual(schema["required"], ["reply"])
        self.assertNotIn("changes", schema["properties"])
        self.assertIn("Manuál agenta Assistant", client.sent["messages"][0]["content"])
        self.assertIn("Nič z nich sa cez túto kartu nemení", client.sent["messages"][1]["content"])

    def test_park_start_circle_rules_reach_the_assistant(self):

        _, client = self._ask({"reply": "x"}, text="kedy sa spusti menic a ventil")
        sent = client.sent["messages"][0]["content"]

        self.assertIn("Park 50 % štart meniča neblokuje", sent)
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

    def test_disabled_agent(self):

        with self.assertRaises(agent.AgentError):
            self._ask({"reply": "x"}, cfg={"manual_info_agent": {"enabled": False}})

    def test_broken_json_is_reported(self):

        with self.assertRaises(agent.AgentError):
            self._ask("nie je json")


if __name__ == "__main__":
    unittest.main()
