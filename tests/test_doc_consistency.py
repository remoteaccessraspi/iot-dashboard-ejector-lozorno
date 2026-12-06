import unittest
from pathlib import Path

from iot_core.setup.program import code_sheet


ROOT = Path(__file__).resolve().parents[1]


def _text(path):

    return (ROOT / path).read_text(encoding="utf-8")


class InactiveKeyTests(unittest.TestCase):

    def test_inactive_keys_reach_the_agent(self):

        text = code_sheet()

        for key in (
            "modbus.method",
            "em2rs_556.polling.interval_s",
            "invt_gd20.pressure.feedback_input",
            "invt_gd20.monitoring.ai1",
        ):
            self.assertIn(key, text)

    def test_readme_lists_the_same_inactive_keys(self):

        text = _text("README.md")

        for key in (
            "modbus.method",
            "em2rs_556.polling.interval_s",
            "invt_gd20.pressure.feedback_input",
            "invt_gd20.monitoring.ai1",
        ):
            self.assertIn(key, text)


class BehaviourTextTests(unittest.TestCase):

    def test_missed_status_word_is_offline(self):

        text = _text("config/devices/invt_gd20.yaml")

        self.assertNotIn("posledný running a status_code ostanú", text)
        self.assertIn("master zapíše OFFLINE", text)

    def test_speed_key_is_only_a_timeout(self):

        text = _text("docs/latex/riadiaci-system-ejektorove-chladenie.tex")

        self.assertIn("len časový limit pohybu", text)
        self.assertNotIn("rýchlosť pohybu", text)

    def test_run_stays_clickable_during_an_alarm(self):

        text = _text("docs/latex/riadiaci-system-ejektorove-chladenie.tex")

        self.assertIn("Blokujúci alarm tlačidlo nechá zapnuté", text)
        self.assertNotIn("alebo blokuje alarm", text)

    def test_hmi_commands_run_inside_execute(self):

        text = _text("docs/latex/riadiaci-system-ejektorove-chladenie.tex")

        self.assertIn("vo vnútri", text)
        self.assertNotIn("spracovanie príkazov z~tabuľky riadenia", text)

    def test_ramp_time_comes_from_the_code_message(self):

        text = _text("docs/agent/manual_info.md")

        self.assertNotIn("Zapísaných 5,0 s", text)
        self.assertIn("Zapísaný čas ber zo správy o kóde", text)

    def test_assistant_manual_breaks_the_park_start_circle(self):

        text = _text("docs/agent/manual_info.md")
        latex = _text("docs/latex/riadiaci-system-ejektorove-chladenie.tex")

        self.assertIn("Park na `park_percent` štart meniča neblokuje", text)
        self.assertIn("t_evap_in` bežné RUN neblokuje", text)
        self.assertIn("falošný kruh", text)
        self.assertIn("ani ho neblokuje", latex)
        self.assertIn("Park ventilu na \\texttt{park\\_percent} bežné RUN", latex)

    def test_setup_spec_matches_the_card(self):

        text = _text("docs/agent/zadanie.md")

        self.assertIn("_setup_api", text)
        self.assertIn("drive.acceleration_s", text)
        self.assertIn("drive.deceleration_s", text)
        self.assertIn('"new": "85"', text)
        self.assertIn("**Accept**", text)
        self.assertIn("**Revert**", text)
        self.assertIn("**Restart**", text)
        self.assertNotIn("_service_api", text)
        self.assertNotIn("alebo null", text)
        self.assertNotIn('"old":', text)
        self.assertNotIn("**Súhlas**", text)
        self.assertNotIn("**Vrátiť**", text)
        self.assertNotIn("**Reštartovať**", text)
        self.assertNotIn("telefónu cez sieť", text)

    def test_openai_note_stays_inside_this_repo(self):

        text = _text("docs/OPENAI.md")

        self.assertNotIn("pdf-translate/.env.example", text)

    def test_latex_names_both_cards_and_the_accept_button(self):

        text = _text("docs/latex/riadiaci-system-ejektorove-chladenie.tex")

        self.assertIn("pre karty Setup-Agent a Assistant", text)
        self.assertIn("sumy Costs API sú len na Setup-Agent", text)
        self.assertNotIn("Prijať", text)
        self.assertNotIn("OpenAI náklady", text)
        self.assertNotIn("panel Usage / Costs", text)

    def test_hold_run_policy_is_unused(self):

        text = _text("docs/latex/riadiaci-system-ejektorove-chladenie.tex")
        book = _text("iot_core/alarms/book.py")

        self.assertIn("kód zapisuje NONE alebo ACK", text)
        self.assertIn("ACK\\_AND\\_HOLD\\_RUN v enum je nepoužitá", text)
        self.assertNotIn("ACK_AND_HOLD_RUN", book)

    def test_operator_sheet_matches_restart_and_parking(self):

        text = _text("docs/manuals/prevadzka-teploty-tlaky-alarmy.py")

        self.assertNotIn("sudo ./restart_all.sh", text)
        self.assertIn("./restart_all.sh", text)
        self.assertIn("Po STOP, poruche meniča alebo výpadku komunikácie", text)
        self.assertIn("Stabilná hrana", text)

    def test_latex_matches_restart_and_parking(self):

        text = _text("docs/latex/riadiaci-system-ejektorove-chladenie.tex")

        self.assertNotIn(r"sudo ./restart\_all.sh", text)
        self.assertIn(r"./restart\_all.sh", text)
        self.assertNotIn("Po každom STOP ide ventil na park", text)
        self.assertIn("platnú polohu", text)
        self.assertIn("bez alarmu", text)

    def test_setup_spec_matches_agent_messages_and_restart(self):

        text = _text("docs/agent/zadanie.md")
        common = _text("config/common.yaml")

        self.assertIn("The agent is not configured. The key is missing.", text)
        self.assertIn("The agent is unavailable. Try later.", text)
        self.assertIn("The OpenAI key is not valid.", text)
        self.assertIn("The OpenAI credit is used up.", text)
        self.assertIn("Today's request limit is used up.", text)
        self.assertIn(
            "The agent replied unclearly. Try another sentence.", text
        )
        self.assertIn(
            "The file changed in the meantime. Repeat the proposal.", text
        )
        self.assertIn("daemon", text)
        self.assertIn("úryvky manuálov", text)
        self.assertIn("program.py", text)
        self.assertIn("git_commit.sh", text)
        self.assertIn("git_update.sh", text)
        self.assertNotIn("slovenskou hláškou", text)
        self.assertNotIn("Agent nie je nastavený, chýba kľúč.", text)
        self.assertNotIn("odpojeným procesom", text)
        self.assertNotIn("Súhlasom", text)
        self.assertNotIn("10. Vrátiť ", text)
        self.assertNotIn(
            "Do modelu ide len `pravidla.md`, hodnoty povolených kľúčov",
            text,
        )
        self.assertNotIn("Vrátiť sa nerátajú", common)
        self.assertIn("Revert sa nerátajú", common)

    def test_docs_describe_unknown_drive_and_blocked_valve_moves(self):

        readme = _text("README.md")
        latex = _text("docs/latex/riadiaci-system-ejektorove-chladenie.tex")
        sheet = _text("docs/manuals/prevadzka-teploty-tlaky-alarmy.py")
        motion = _text("docs/manuals/EM2RS_556_Cursor_Manuals/MOTION_CONTROL.md")

        self.assertIn("UNKNOWN", readme)
        self.assertIn("git_commit.sh", readme)
        self.assertIn("git_update.sh", readme)
        self.assertIn("confirmed running", readme)
        self.assertIn("UNKNOWN", latex)
        self.assertIn("Drive state is unknown", latex)
        self.assertIn("UNKNOWN", sheet)
        self.assertIn("gd20_running is True", motion)


if __name__ == "__main__":
    unittest.main()
