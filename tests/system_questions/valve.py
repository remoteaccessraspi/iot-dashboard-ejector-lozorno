from iot_core.alarms.book import closed_stop_limit_steps
from iot_core.devices.em2rs_556 import (
    clamp_position, half_trim_step, homing_delta, judge_word, motion_limit_s,
    needs_boot_setup, overall_status, park_target_steps, percent_to_steps,
    settle_wait_s, split_int32, trim_open_limit, trim_step_pulses,
    words_to_int32, _SETUP_FORBIDDEN,
)

from .base import CFG, has, new_book, q
from .alarms import cycle

V = "Ventil EM2RS-556"

E = CFG["em2rs_556"]
VALVE = E["valve"]
TRIM = VALVE["p7_trim"]
MOTION = E["motion"]
CHECK = E["startup_check"]["parameters"]


def _closed_stop(percent_value, steps, expect_stop):

    cfg = dict(CFG)
    valve = dict(VALVE)
    valve["closed_stop_percent"] = percent_value
    book, repo = new_book(dict(cfg, em2rs_556=dict(E, valve=valve)))
    book.start_check = lambda: False
    return book, repo


def _valve_row(ts, steps, **extra):

    row = {
        "device_id": 31, "online": 1, "alarm": 0, "alarm_text": None,
        "position_valid": 1, "motion_phase": "IDLE", "actual_position_steps": steps,
        "sample_ts": ts, "updated_ts": ts,
    }
    row.update(extra)
    return row


q(V, "Aké slave ID a alias má krokový ovládač ventilu?",
  "Slave 31, na HMI „Step-Driver“.",
  "em2rs_556.yaml",
  lambda: E["slave_id"] == 31 and E["alias"] == "Step-Driver" and E["enabled"] is True)

q(V, "Koľko impulzov na otáčku a koľko krokov má celý zdvih ventilu?",
  "200 impulzov na otáčku a 600 krokov celého zdvihu, teda 3 otáčky.",
  "em2rs_556.yaml valve",
  lambda: (VALVE["pulses_per_revolution"], VALVE["full_travel_steps"], VALVE["full_travel_revolutions"]) == (200, 600, 3)
  and 600 / 200 == 3)

q(V, "Ako sa ventil referencuje (homing)?",
  "Nemá koncové spínače. Ide sa 650 krokov v smere CLOSE na doraz a motor tam stratí kroky; pozícia 0 sa potom nastaví ako nula.",
  "em2rs_556.yaml valve.homing_*",
  lambda: VALVE["homing_steps"] == 650 and VALVE["homing_direction"] == "CLOSE" and VALVE["homing_limit_switches"] is False
  and VALVE["homing_method"] == "stall_at_end" and homing_delta(VALVE) == -650 and VALVE["homing_steps"] > VALVE["full_travel_steps"])

q(V, "Ako sa záporný posun −650 zapíše do dvoch registrov?",
  "Ako 32-bitové číslo v dvojkovom doplnku: horné slovo 65535 a dolné 64886; opačný prevod dá −650.",
  "em2rs_556.py split_int32, words_to_int32",
  lambda: split_int32(-650) == (65535, 64886) and words_to_int32(65535, 64886) == -650 and split_int32(300) == (0, 300))

q(V, "Aký najdlhší pohyb pri homingu je ešte povolený?",
  "3,9 s (650 krokov / 200 na otáčku / 50 ot/min × 60). Dlhší pohyb spustí alarm a rýchle zastavenie.",
  "em2rs_556.py motion_limit_s",
  lambda: abs(motion_limit_s(VALVE, MOTION) - 3.9) < 1e-9 and MOTION["default_speed_rpm"] == 50
  and has("iot_core/devices/em2rs_556.py", "motion longer than {limit:.1f} s for {steps} pulses"))

q(V, "Aké rozsahy polohy ventilu sú povolené?",
  "0 až 600 krokov, teda 0 až 100 %.",
  "em2rs_556.yaml valve",
  lambda: (VALVE["min_position_steps"], VALVE["max_position_steps"], VALVE["min_position_percent"], VALVE["max_position_percent"])
  == (0, 600, 0.0, 100.0) and E["manual"]["max_steps"] == 600)

q(V, "Koľko krokov je 50 % a čo pri nad 100 %?",
  "50 % je 300 krokov, 100 % je 600. Hodnota nad 100 % sa orezáva na 600, záporná na 0.",
  "em2rs_556.py percent_to_steps",
  lambda: percent_to_steps(50, 600) == 300 and percent_to_steps(100, 600) == 600 and percent_to_steps(120, 600) == 600
  and percent_to_steps(-5, 600) == 0)

q(V, "Kam sa ventil odparkuje a kedy?",
  "Na 50 % (300 krokov), keď sa menič zastaví alebo neodpovedá, a po reštarte Raspberry po referencovaní.",
  "em2rs_556.yaml valve.park_percent, em2rs_556.py",
  lambda: VALVE["park_percent"] == 50 and park_target_steps(VALVE) == 300 and park_target_steps({"full_travel_steps": 600}) is None
  and has("iot_core/devices/em2rs_556.py", "_park_after_homing", "_hold_park"))

q(V, "Ako dlho musí menič neodpovedať, aby sa ventil odparkoval ako po STOP?",
  "Comm_fail_cycles × perióda, teda 3 × 5 s = 15 s.",
  "modbus_master.py, em2rs_556.py note_gd20",
  lambda: CFG["alarms"]["comm_fail_cycles"] * CFG["modbus"]["poll_period_s"] == 15
  and has("iot_core/runners/modbus_master.py", "lost_after_s"))

q(V, "Aké štartovacie kontroly (startup_check) ovládača sa robia a čo sa pri nezhode stane?",
  "Len porovnanie (check_only): Pr0.00=200, Pr5.00=8 (0,8 A), Path0 režim 1, rýchlosť 50, zrýchlenie a spomalenie 100, pauza 0. Nezhoda sa len hlási, nič sa neprepisuje.",
  "em2rs_556.yaml startup_check",
  lambda: {k: v["expected"] for k, v in CHECK.items()} == {
      "pulse_per_revolution": 200, "peak_current": 8, "path0_mode": 1, "path0_speed": 50,
      "path0_acceleration": 100, "path0_deceleration": 100, "path0_pause_time": 0}
  and all(v["policy"] == "check_only" for v in CHECK.values()))

q(V, "Ako sa vyhodnotí jedno slovo štartovacej kontroly?",
  "MATCH pri zhode, DIFFERENT pri rozdiele, READ_ERROR pri chybe čítania a MANUAL_APPROVAL_REQUIRED, keď očakávaná hodnota nie je určená (úspešné čítanie nie je zhoda).",
  "em2rs_556.py judge_word",
  lambda: judge_word(200, 200, None)[0] == "MATCH" and judge_word(200, 100, None)[0] == "DIFFERENT"
  and judge_word(200, None, "timeout")[0] == "READ_ERROR" and judge_word(None, 5, None)[0] == "MANUAL_APPROVAL_REQUIRED")

q(V, "Aký je celkový výsledok štartovacej kontroly?",
  "CONFIG_MATCH iba keď sa zhodujú všetky slová; chyba čítania dá CONFIG_READ_ERROR, rozdiel CONFIG_MISMATCH, inak CONFIG_NOT_CHECKED.",
  "em2rs_556.py overall_status",
  lambda: overall_status([{"result": "MATCH", "expected": 1}]) == "CONFIG_MATCH"
  and overall_status([{"result": "DIFFERENT", "expected": 1}]) == "CONFIG_MISMATCH"
  and overall_status([{"result": "READ_ERROR", "expected": 1}]) == "CONFIG_READ_ERROR"
  and overall_status([{"result": "MANUAL_APPROVAL_REQUIRED", "expected": None}]) == "CONFIG_NOT_CHECKED" and overall_status([]) == "CONFIG_NOT_CHECKED")

q(V, "Ktoré registre ovládača sa pri nastavení nikdy nezapisujú?",
  "0x6002 (príkazový register) a 0x1801; zakázané sú v setupe natvrdo.",
  "em2rs_556.py _SETUP_FORBIDDEN",
  lambda: _SETUP_FORBIDDEN == frozenset({0x6002, 0x1801}))

q(V, "Ako sa zistí, že sa Raspberry reštartovalo a treba ventil znova referencovať?",
  "Porovná sa boot-id jadra s uloženým v var/em2rs_boot_id: iné id znamená nový boot. Chýbajúce id reštart nehlási.",
  "em2rs_556.py needs_boot_setup",
  lambda: needs_boot_setup("a", "b") is True and needs_boot_setup("a", "a") is False and needs_boot_setup(None, "b") is False
  and has("iot_core/devices/em2rs_556.py", "var\" / \"em2rs_boot_id\"", "/proc/sys/kernel/random/boot_id"))

q(V, "Čo urobí prvé čítanie požiadaviek z HMI po štarte masteru?",
  "Len si zapamätá staré kliknutia (homing, polohu, režim, reset alarmu), nevykoná ich.",
  "em2rs_556.py _read_requests",
  lambda: has("iot_core/devices/em2rs_556.py", "Prvé čítanie po štarte mastera len zapamätá staré kliknutia, nevykoná ich."))

q(V, "Aké fázy pohybu ventil rozlišuje?",
  "IDLE, HOMING_MOVE, HOMING_ZERO, POSITION_MOVE, TRIM_SETTLE, TRIM_HOLD a ALARM.",
  "em2rs_556.py motion_phase",
  lambda: all(has("iot_core/devices/em2rs_556.py", f'"{phase}"') for phase in
              ("IDLE", "HOMING_MOVE", "HOMING_ZERO", "POSITION_MOVE", "TRIM_SETTLE", "TRIM_HOLD", "ALARM")))

q(V, "Čo robí p7_trim a kedy je aktívny?",
  "Jemne dolaďuje polohu ventilu, aby sa tlak p7 (výparník) priblížil k zadanej hodnote. Beží len v režime AUTO, s platnou polohou, bez alarmu a pri stabilnom meniči.",
  "em2rs_556.yaml p7_trim, em2rs_556.py _poll_trim",
  lambda: TRIM["enabled"] is True and has("iot_core/devices/em2rs_556.py", "def _poll_trim"))

q(V, "Aká je citlivosť trimu a kedy sa ventil nehýbe?",
  "Citlivosť 1,98 kPa (11 krokov), pásmo pokoja 1,08 kPa (6 krokov). Chyba pod pásmom pokoja ventil nehýbe.",
  "em2rs_556.yaml p7_trim",
  lambda: (TRIM["sensitivity_kpa"], TRIM["stop_band_kpa"], TRIM["k_kpa_per_step"]) == (1.98, 1.08, 0.18)
  and trim_step_pulses(1.98, 0.18) == 11 and trim_step_pulses(1.08, 0.18) == 6)

q(V, "Koľko impulzov je 9 kPa chyby?",
  "50 impulzov (9 / 0,18), pri zápornej chybe −50. Pri nulovom koeficiente 0.",
  "em2rs_556.py trim_step_pulses",
  lambda: trim_step_pulses(9, 0.18) == 50 and trim_step_pulses(-9, 0.18) == -50 and trim_step_pulses(9, 0) == 0)

q(V, "Aká je najväčšia otvorená poloha pre trim?",
  "50 % zdvihu (300 krokov): max_open_percent 50.",
  "em2rs_556.yaml, em2rs_556.py trim_open_limit",
  lambda: TRIM["max_open_percent"] == 50 and trim_open_limit(600, 50, 600) == 300 and trim_open_limit(600, None, 600) == 600)

q(V, "Ako sa orezáva cieľová poloha trimu?",
  "Na hranice 0 až horný limit: 250 + 100 pri strope 300 je 300, 10 − 50 pri dolnej hranici 0 je 0.",
  "em2rs_556.py clamp_position",
  lambda: clamp_position(250, 100, 0, 300) == 300 and clamp_position(10, -50, 0, 300) == 0 and clamp_position(100, 20, 0, 300) == 120)

q(V, "Ako dlho ventil čaká na ustálenie tlaku po kroku?",
  "Do 15 krokov 30 s, do 35 krokov 70 s, do 70 krokov 90 s, do 130 krokov 130 s. Nad 130 krokov pribudne 5 s na každých 10 krokov (150 krokov je 140 s).",
  "em2rs_556.yaml settle_wait, em2rs_556.py settle_wait_s",
  lambda: (lambda t, x: [settle_wait_s(n, t, x) for n in (10, 15, 16, 35, 36, 70, 71, 130, 131, 200)])(
      TRIM["settle_wait"], TRIM["settle_extra_per_10_steps_s"])
  == [30.0, 30.0, 70.0, 70.0, 90.0, 90.0, 130.0, 130.0, 130.5, 165.0] and settle_wait_s(150, TRIM["settle_wait"], 5) == 140.0)

q(V, "Čo sa stane, keď tlak po kroku nereaguje o aspoň 1 kPa?",
  "Ďalší krok sa skúsi s polovičnou veľkosťou (no_response_kpa 1): 11 sa zmení na 6, −11 na −6, 1 na 0, −3 na −2.",
  "em2rs_556.yaml no_response_kpa, em2rs_556.py half_trim_step",
  lambda: TRIM["no_response_kpa"] == 1 and half_trim_step(11) == 6 and half_trim_step(-11) == -6 and half_trim_step(1) == 0
  and half_trim_step(-3) == -2)

q(V, "Koľko vzoriek potvrdí chybu pred krokom a kedy sa čakanie predĺži?",
  "Tri po sebe (confirm_samples 3). Keď tlak ešte kolíše o viac ako 1 kPa na 3 vzorkách, čas sa raz predĺži o 60 s.",
  "em2rs_556.yaml p7_trim",
  lambda: (TRIM["confirm_samples"], TRIM["settle_span_kpa"], TRIM["settle_span_samples"], TRIM["settle_extra_s"]) == (3, 1, 3, 60))

q(V, "Odkiaľ trim berie cieľový tlak p7?",
  "Z karty na HMI (control_state em2rs_p7_setpoint_kpa), nie z YAML; rozsah 0 až 220 kPa.",
  "em2rs_556.py, app.py",
  lambda: has("iot_core/devices/em2rs_556.py", "em2rs_p7_setpoint_kpa") and has("app.py", "em2rs_p7_setpoint_kpa"))

q(V, "Aká je hranica zatvoreného ventilu, pri ktorej sa zastaví chod?",
  "closed_stop_percent 0, teda poloha 0 krokov (úplne zatvorené). 10 % je 60 krokov, 150 % sa orezáva na 600, „na“ funkciu vypína.",
  "em2rs_556.yaml, alarms/book.py closed_stop_limit_steps",
  lambda: VALVE["closed_stop_percent"] == 0 and closed_stop_limit_steps(VALVE["closed_stop_percent"], 600) == 0
  and closed_stop_limit_steps(10, 600) == 60 and closed_stop_limit_steps(150, 600) == 600
  and closed_stop_limit_steps("na", 600) is None and closed_stop_limit_steps(-5, 600) == 0)

def book_now(seconds):

    from .base import at
    return at(seconds)


def _valve_alarm_run(steps, percent_value=0, **row):

    book, repo = _closed_stop(percent_value, steps, None)

    for second in (0, 5, 10, 15, 20):
        repo.em2rs = _valve_row(book_now(second), steps, **row)
        cycle(book, repo, second, running=True)

    return repo.stops


q(V, "Zastaví sa chod, keď je ventil dlhšie na 0 krokoch?",
  "Áno. Pri zatvorenom ventile (poloha 0, platná poloha, nie je homing) master pošle STOP a naplánuje obnovu ventilu.",
  "alarms/book.py _observe_valve_closed",
  lambda: _valve_alarm_run(0) >= 1)

q(V, "Zastaví sa chod pri ventile na 300 krokoch?",
  "Nie, 300 krokov je nad hranicou zatvorenia.",
  "alarms/book.py _observe_valve_closed",
  lambda: _valve_alarm_run(300) == 0)

q(V, "Zastaví sa chod, keď ventil robí homing?",
  "Nie. Počas fázy HOMING sa zatvorená poloha ignoruje, lebo poloha nie je spoľahlivá.",
  "alarms/book.py _valve_closed",
  lambda: _valve_alarm_run(0, motion_phase="HOMING_MOVE") == 0)

q(V, "Zastaví sa chod pri neplatnej polohe ventilu?",
  "Nie. Bez platnej polohy (position_valid 0) sa zatvorenie nehodnotí.",
  "alarms/book.py _valve_closed",
  lambda: _valve_alarm_run(0, position_valid=0) == 0)

q(V, "Čo urobí nastavenie closed_stop_percent „na“?",
  "Vypne zastavenie pri zatvorenom ventile; chod ostane aj pri polohe 0.",
  "alarms/book.py closed_stop_limit_steps",
  lambda: _valve_alarm_run(0, percent_value="na") == 0)

q(V, "Ktorý HTTP zásah je zakázaný, keď beží menič alebo je ventil v AUTO?",
  "Ručný homing a presun na polohu sa odmietnu (409), keď je ovládač offline, v alarme, v režime AUTO alebo keď je poloha platná a menič nebeží.",
  "app.py /api/em2rs/homing, /position",
  lambda: has("app.py", "/api/em2rs/homing", "/api/em2rs/position", "status_code=409"))
