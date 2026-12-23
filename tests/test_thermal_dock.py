import re
import unittest
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "static" / "js" / "thermal_dock.js").read_text(encoding="utf-8")
CSS = (ROOT / "static" / "css" / "style.css").read_text(encoding="utf-8")


class Request:
    cookies = {}

    def __init__(self, path):
        self.url = type("Url", (), {"path": path})()

    def url_for(self, name, path=""):
        return "/static/" + path


def render_header(path, service):

    env = Environment(loader=FileSystemLoader(str(ROOT / "templates")))
    env.globals.update(
        service_active=lambda request: service,
        service_idle_min=lambda: 30,
        static_version=lambda name: "1",
        card_alias=lambda name: name,
        mobile_client=lambda request: False,
    )

    return env.get_template("header.html").render(request=Request(path))


class HeaderTests(unittest.TestCase):

    def test_service_card_gets_the_dock(self):

        for path in ("/gd20", "/ck-3083es", "/ck-7082e", "/em2rs", "/graph", "/setup"):
            html = render_header(path, True)

            self.assertIn('id="thermalDock"', html, path)
            self.assertIn('id="thermalHandle"', html, path)
            self.assertIn("js/thermal_dock.js", html, path)

    def test_main_test_plans_and_thermal_never_get_the_dock(self):

        # Main má vlastný panel, Test-Plans stĺpec Energy, Thermal vlastnú kartu (duplicita).
        for path in ("/", "/test-plans", "/thermal"):
            html = render_header(path, True)

            self.assertNotIn("thermalDock", html, path)
            self.assertNotIn("thermalHandle", html, path)
            self.assertNotIn("thermal_dock.js", html, path)

    def test_user_mode_has_no_dock_and_clears_the_state(self):

        for path in ("/", "/manual-info", "/graph"):
            html = render_header(path, False)

            self.assertNotIn('id="thermalDock"', html, path)
            self.assertNotIn("thermal_dock.js", html, path)
            self.assertIn('sessionStorage.removeItem("hmi_thermal_dock")', html, path)
            self.assertIn('sessionStorage.removeItem("hmi_thermal_hist")', html, path)

    def test_dock_starts_hidden(self):

        html = render_header("/gd20", True)

        self.assertRegex(html, r'<button[^>]*id="thermalHandle"[^>]*\bhidden\b')
        self.assertRegex(html, r'<div id="thermalDock"[^>]*\bhidden\b')
        self.assertIn('const saved = readStore(STATE_KEY);', JS)
        self.assertIn('apply(STATES.indexOf(saved) >= 0 ? saved : "hidden", false);', JS)

    def test_every_id_the_script_uses_is_in_the_header(self):

        html = render_header("/gd20", True)
        ids = set(re.findall(r'id="([^"]+)"', html))

        for used in re.findall(r'el\("([A-Za-z0-9_]+)"\)', JS):
            self.assertIn(used, ids, used)

        for key in ("Q0", "Qk", "Qg", "Eer"):
            for prefix in ("tdTile", "tdV", "tdG", "tdS"):
                self.assertIn(prefix + key, ids)

        for used in ("tdQ0", "tdQk", "tdQg", "tdEer", "tdBal", "tdBalV", "tdBalRow"):
            self.assertIn(used, ids)

    def test_buttons_are_touch_sized_and_labelled(self):

        html = render_header("/gd20", True)

        for button in re.findall(r"<button[^>]*thermal[^>]*>", html):
            self.assertIn("aria-label", button)

        self.assertRegex(CSS, r"\.thermal-btn \{[^}]*width: 44px;[^}]*height: 44px;")


class ScriptTests(unittest.TestCase):

    def test_script_is_read_only(self):

        self.assertEqual(re.findall(r'fetch\(([^,)]+)', JS), ['"/api/latest"'])
        self.assertNotRegex(JS, r"method\s*:")
        self.assertNotIn("POST", JS)
        self.assertNotIn("innerHTML", JS)
        self.assertNotIn("<input", JS)

    def test_polls_only_while_visible_every_sample_period(self):

        self.assertIn("const POLL_MS = 5000;", JS)
        self.assertIn('state === "hidden" || document.hidden', JS)
        self.assertIn("visibilitychange", JS)

    def test_history_is_bounded_and_breaks_on_gaps(self):

        self.assertIn("const WINDOW_MS = 10 * 60 * 1000;", JS)
        self.assertIn("const MAX_SAMPLES = 150;", JS)
        self.assertIn("p.v === null", JS)
        self.assertIn("GAP_MS", JS)

    def test_state_lives_only_in_the_session(self):

        self.assertNotIn("localStorage", JS)
        self.assertIn("sessionStorage", JS)
        self.assertIn('el("serviceClose")', JS)

    def test_escape_yields_to_the_side_menu_and_inputs(self):

        self.assertIn('document.body.classList.contains("nav-open")', JS)
        self.assertIn('tag === "INPUT"', JS)
        # Posluchač klávesu Escape je registrovaný vo fáze capture (pred nav.js).
        self.assertRegex(JS, r'addEventListener\("keydown", \(event\) => \{[\s\S]*?"Escape"[\s\S]*?\}, true\);')

    def test_values_come_from_power_only(self):

        for name in ("cooling", "condenser", "generator", "energy_balance", "eer"):
            self.assertIn("power." + name, JS)

        # Nič sa nepočíta zo surových teplôt ani prietokov.
        self.assertNotIn("t_evap", JS)
        self.assertNotIn("* 4.2", JS)


class StyleTests(unittest.TestCase):

    def test_dock_stays_below_alarms_and_side_menu(self):

        menu = int(re.search(r"\.nav > \.nav-links \{[^}]*z-index: (\d+)", CSS).group(1))
        nav_handle = int(re.search(r"\.nav > \.nav-handle \{[^}]*z-index: (\d+)", CSS).group(1))
        dock = int(re.search(r"\.thermal-dock \{[^}]*z-index: (\d+)", CSS).group(1))
        handle = int(re.search(r"\.thermal-handle \{[^}]*z-index: (\d+)", CSS).group(1))

        self.assertLess(dock, menu)
        self.assertLess(handle, menu)
        self.assertLess(dock, nav_handle)

    def test_page_reserves_room_for_the_dock(self):

        self.assertRegex(
            CSS, r"body\.hmi-theme\.thermal-strip \{\s*padding-bottom: calc\(var\(--thermal-dock-h, 60px\) \+ 12px\);"
        )
        self.assertRegex(
            CSS, r"body\.hmi-theme\.thermal-expanded \{\s*padding-bottom: calc\(var\(--thermal-dock-h, 236px\) \+ 12px\);"
        )
        self.assertIn("--thermal-dock-h", JS)
        self.assertIn("dock.offsetHeight", JS)
        self.assertIn("ResizeObserver", JS)

    def test_unit_is_hidden_without_a_value(self):

        self.assertIn(".thermal-kv .na small", CSS)
        self.assertIn(".thermal-tile.off small", CSS)
        self.assertIn('classList.toggle("na", text === "-")', JS)

    def test_hidden_attribute_wins(self):

        self.assertIn(".thermal-dock[hidden]", CSS)
        self.assertIn(".thermal-handle[hidden]", CSS)

    def test_no_animation_or_external_resources(self):

        block = CSS[CSS.index("THERMAL DOCK"):CSS.index("Thermal Performance (service)")]

        self.assertNotIn("@keyframes", block)
        self.assertNotIn("animation", block)
        self.assertNotIn("url(", block)


if __name__ == "__main__":
    unittest.main()
