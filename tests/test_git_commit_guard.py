import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class GitCommitGuardTests(unittest.TestCase):

    def test_commit_script_stops_when_config_is_dirty(self):

        text = (ROOT / "git_commit.sh").read_text(encoding="utf-8")
        check = text.find("git status --porcelain -- config/")
        add = text.find("git add")

        self.assertGreater(check, -1)
        self.assertLess(check, add)
        self.assertIn("exit 1", text[check:add])

    def test_update_script_stops_when_config_is_dirty(self):

        # git_update.sh je dvojča git_commit.sh; Setup zmeny v config/
        # nesmie ticho zobrať do "update …" commitu a pushnúť.
        text = (ROOT / "git_update.sh").read_text(encoding="utf-8")
        check = text.find("git status --porcelain -- config/")
        add = text.find("git add")

        self.assertGreater(check, -1)
        self.assertLess(check, add)
        self.assertIn("exit 1", text[check:add])


if __name__ == "__main__":
    unittest.main()
