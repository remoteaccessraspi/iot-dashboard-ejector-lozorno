import re
import unittest
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "static" / "js" / "test_plans.js").read_text(encoding="utf-8")
CSS = (ROOT / "static" / "css" / "style.css").read_text(encoding="utf-8")


class Request:
    cookies = {}

    def __init__(self):
        self.url = type("Url", (), {"path": "/test-plans"})()

    def url_for(self, name, path=""):
        return "/static/" + path


def render_page():

    env = Environment(loader=FileSystemLoader(str(ROOT / "templates")))
    env.globals.update(
        service_active=lambda request: True,
        service_idle_min=lambda: 30,
        static_version=lambda name: "1",
        card_alias=lambda name: name,
        mobile_client=lambda request: False,
    )

    return env.get_template("test_plans.html").render(request=Request(), refresh_ms=2000)


class TemplateTests(unittest.TestCase):

    def test_three_columns_settings_system_energy(self):

        html = render_page()
        start = html.index('<div class="plan-cols">')
        end = html.index('<div class="plan-sensors">')
        cols = html[start:end]

        order = [cols.index(name) for name in ("plan-settings", "plan-system", "plan-energy")]

        self.assertEqual(order, sorted(order))
        self.assertEqual(len(re.findall(r"<section class=\"hmi-panel", cols)), 3)
        self.assertIn("<h2>Energy</h2>", cols)

    def test_every_energy_id_exists_for_the_script(self):

        html = render_page()

        for key in ("Q0", "Qk", "Qg", "Eer", "Bal"):
            for prefix in ("enRow", "enVal", "enSub"):
                self.assertIn(f'id="{prefix}{key}"', html)

        for used in ("enDrive", "enNote"):
            self.assertIn(f'id="{used}"', html)

        labels = ("Cooling power", "Condenser power", "Generator power", "EER thermal", "Energy balance")

        for label in labels:
            self.assertIn(label, html)

    def test_the_controls_are_untouched(self):

        html = render_page()

        for element in (
            "planSelect", "planConfirm", "planEnd", "planRun", "planStop", "freqInput", "freqSet",
            "valveInput", "valveSet", "planTemps", "planPressures", "planFlows", "warnBar",
        ):
            self.assertIn(f'id="{element}"', html)

    def test_no_thermal_dock_on_this_card(self):

        html = render_page()

        self.assertNotIn("thermalDock", html)
        self.assertNotIn("thermal_dock.js", html)


class ScriptTests(unittest.TestCase):

    def test_energy_is_rendered_from_the_existing_latest_call(self):

        self.assertEqual(JS.count('fetch("/api/latest"'), 1)
        self.assertIn("renderEnergy(energy)", JS)
        self.assertIn("data.power", JS)
        self.assertIn("renderSensors(data)", JS)

    def test_nothing_is_calculated_from_raw_readings(self):

        block = JS[JS.index("// Energy column"):JS.index("function renderSensors")]

        self.assertNotIn("4.2", block)
        self.assertNotIn("t_evap", block)
        self.assertNotIn("fetch(", block)
        self.assertNotIn("method", block)

    def test_missing_value_is_a_dash_with_a_reason(self):

        for reason in ("no flow", "drive stopped", "stale", "dT <= 0", "power too low"):
            self.assertIn(f'"{reason}"', JS)

        self.assertIn('valueEl.textContent = shown ? value : "-";', JS)
        self.assertIn('rowEl.classList.toggle("off", !shown);', JS)


class StyleTests(unittest.TestCase):

    def test_columns_are_36_34_30_and_stack_on_narrow_screens(self):

        self.assertRegex(
            CSS,
            r"\.plan-cols \{\s*display: grid;\s*grid-template-columns: minmax\(0, 0\.36fr\) minmax\(0, 0\.34fr\) minmax\(0, 0\.3fr\);",
        )
        self.assertRegex(CSS, r"@media \(max-width: 720px\) \{[^@]*\.plan-cols[^@]*grid-template-columns: 1fr;")

    def test_energy_styles_exist(self):

        for selector in (".plan-energy-head", ".en-pill.ok", ".en-pill.idle", ".plan-energy-table", ".plan-energy .plan-note"):
            self.assertIn(selector, CSS)


if __name__ == "__main__":
    unittest.main()


class ActivePlanIndicatorTests(unittest.TestCase):

    def test_title_has_active_plan_badge_before_end_button(self):

        html = render_page()
        badge = html.index('id="planActive"')

        self.assertLess(html.index("Test-Plans\n"), badge)
        self.assertLess(badge, html.index('id="planEnd"'))
        self.assertIn("No active plan", html)

    def test_js_sets_badge_from_state_active_only(self):

        self.assertIn('getElementById("planActive")', JS)
        self.assertIn('"ACTIVE: " + (plan.name || plan.id)', JS)
        self.assertIn('"No active plan"', JS)

    def test_css_badge_states(self):

        self.assertIn(".plan-active.ok", CSS)
        self.assertIn(".plan-active.idle", CSS)
