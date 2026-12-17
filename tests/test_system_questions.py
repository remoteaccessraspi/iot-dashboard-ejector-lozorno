"""Každá otázka o vlastnostiach systému má odpoveď, ktorú kód aj YAML potvrdzujú.

Zoznam otázok je v tests/system_questions/. Test neberie odpoveď na vieru:
spustí kontrolu, ktorá ju overí.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.system_questions import QUESTIONS  # noqa: E402


class SystemQuestionsTest(unittest.TestCase):

    def test_there_are_at_least_200_questions(self):

        self.assertGreaterEqual(len(QUESTIONS), 200)

    def test_every_question_is_complete_and_unique(self):

        texts = [item["question"] for item in QUESTIONS]
        self.assertEqual(len(texts), len(set(texts)))
        self.assertEqual([item["id"] for item in QUESTIONS], list(range(1, len(QUESTIONS) + 1)))

        for item in QUESTIONS:
            for field in ("area", "question", "answer", "source"):
                self.assertTrue(str(item[field]).strip(), (item["id"], field))
            self.assertTrue(callable(item["check"]), item["id"])

    def test_every_answer_is_confirmed_by_the_system(self):

        for item in QUESTIONS:
            with self.subTest(id=item["id"], question=item["question"]):
                self.assertIs(item["check"](), True)


if __name__ == "__main__":
    unittest.main()
