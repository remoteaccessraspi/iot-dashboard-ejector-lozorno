from datetime import timedelta

from iot_core.devices.invt_gd20 import (
    GD20_RUN_GAP_MAX_S, ai_volts_to_kpa, external_stop_active, gd20_is_running,
    gd20_run_account, gd20_run_hours, gd20_sample_age_s, gd20_setup_items,
    gd20_setup_word, gd20_stability, kpa_to_pid_raw, percent_to_kpa,
)

from .base import CFG, NOW, has, q

GD = "Menič INVT GD20"

G = CFG["invt_gd20"]
PRESSURE = G["pressure"]
CMD = G["commands"]["pid_reference"]
MON = G["monitoring"]
PARAMS = G["parameters"]


def _items():

    return {item["key"]: item for item in gd20_setup_items(G)}


q(GD, "Aké je slave ID a alias meniča?",
  "Slave 100, na HMI sa zobrazuje ako „INVT GD20“.",
  "invt_gd20.yaml",
  lambda: G["slave_id"] == 100 and G["alias"] == "INVT GD20" and G["enabled"] is True)

q(GD, "Ako často sa ukladá história meniča do databázy?",
  "Raz za 30 sekúnd (polling.history_interval_s). Čítanie ide v bežnom 5 s cykle, ale do histórie sa zapíše len každý 30. s.",
  "invt_gd20.yaml polling.history_interval_s",
  lambda: G["polling"]["history_interval_s"] == 30)

q(GD, "Aký rozsah tlaku má snímač spätnej väzby meniča?",
  "0 až 1500 kPa pri prúde 4 až 20 mA.",
  "invt_gd20.yaml pressure",
  lambda: (PRESSURE["min_kpa"], PRESSURE["max_kpa"], PRESSURE["signal_min_ma"], PRESSURE["signal_max_ma"]) == (0, 1500, 4, 20))

q(GD, "Ako menič hlási analógový vstup AI2 cez Modbus?",
  "Ako napätie 0 až 10 V, ktoré zodpovedá 0 až 20 mA; v registri 0x300D s mierkou 0,01 V.",
  "invt_gd20.yaml pressure.ai_report_*, monitoring.ai2",
  lambda: (PRESSURE["ai_report_min_v"], PRESSURE["ai_report_max_v"], PRESSURE["ai_report_min_ma"], PRESSURE["ai_report_max_ma"]) == (0, 10, 0, 20)
  and MON["ai2"]["address"] == 0x300D and MON["ai2"]["scale"] == 0.01 and MON["ai2"]["alias"] == "p_gen_prim_from_frq")

q(GD, "Koľko kPa je pri 5 V na AI2?",
  "562,5 kPa (5 V je 10 mA, to je 37,5 % rozsahu 4–20 mA).",
  "invt_gd20.py ai_volts_to_kpa",
  lambda: abs(ai_volts_to_kpa(5.0, PRESSURE) - 562.5) < 1e-9)

q(GD, "Pri akom napätí AI2 je tlak 0 kPa a pri akom 1500 kPa?",
  "0 kPa pri 2 V (4 mA), 1500 kPa pri 10 V (20 mA).",
  "invt_gd20.py ai_volts_to_kpa",
  lambda: abs(ai_volts_to_kpa(2.0, PRESSURE)) < 1e-9 and abs(ai_volts_to_kpa(10.0, PRESSURE) - 1500.0) < 1e-9)

q(GD, "Čo vráti prepočet AI2, keď je napätie pod 2 V alebo nad 10 V?",
  "Nič (NULL): hodnota mimo rozsahu snímača sa nepočíta ako tlak.",
  "invt_gd20.py ai_volts_to_kpa",
  lambda: ai_volts_to_kpa(1.99, PRESSURE) is None and ai_volts_to_kpa(10.1, PRESSURE) is None and ai_volts_to_kpa(None, PRESSURE) is None)

q(GD, "Koľko kPa je 50 % z rozsahu PID?",
  "750 kPa. Percentá sa lineárne mapujú na 0–1500 kPa a mimo 0–100 % sa vráti NULL.",
  "invt_gd20.py percent_to_kpa",
  lambda: percent_to_kpa(50, PRESSURE) == 750.0 and percent_to_kpa(101, PRESSURE) is None and percent_to_kpa(-1, PRESSURE) is None)

q(GD, "Do ktorého registra sa zapisuje žiadaná hodnota tlaku (PID reference) a v akých jednotkách?",
  "Do 0x2002, ako surová hodnota 0 až 1000 (0,1 %), kde 1000 zodpovedá 1500 kPa.",
  "invt_gd20.yaml commands.pid_reference",
  lambda: CMD["address"] == 0x2002 and (CMD["raw_min"], CMD["raw_max"], CMD["scale"]) == (0, 1000, 0.1)
  and (CMD["engineering_min"], CMD["engineering_max"]) == (0, 1500))

q(GD, "Ktorá surová hodnota zodpovedá 750 kPa?",
  "500 (50 % z 1000). 1500 kPa je 1000 a 0 kPa je 0.",
  "invt_gd20.py kpa_to_pid_raw",
  lambda: kpa_to_pid_raw(750, CMD) == 500 and kpa_to_pid_raw(1500, CMD) == 1000 and kpa_to_pid_raw(0, CMD) == 0)

q(GD, "Čo sa stane pri žiadanej hodnote nad 1500 kPa alebo zápornej?",
  "Prepočet vráti NULL, takže sa nič nezapíše. HMI a API také hodnoty vopred odmietnu.",
  "invt_gd20.py kpa_to_pid_raw, app.py",
  lambda: kpa_to_pid_raw(1501, CMD) is None and kpa_to_pid_raw(-1, CMD) is None and kpa_to_pid_raw(float("nan"), CMD) is None
  and kpa_to_pid_raw(None, CMD) is None)

q(GD, "Aké povelové hodnoty pozná register 0x2000?",
  "Run forward 1, run reverse 2, stop 5, coast stop 6 a fault reset 7.",
  "invt_gd20.yaml commands.control",
  lambda: CMD is not None and G["commands"]["control"]["address"] == 0x2000
  and G["commands"]["control"]["values"] == {"run_forward": 1, "run_reverse": 2, "stop": 5, "coast_stop": 6, "fault_reset": 7})

q(GD, "Z ktorého registra sa číta stav meniča a ktoré hodnoty znamenajú chod?",
  "Zo stavového slova 0x2100. Chod znamenajú 1 (RUN FWD) a 2 (RUN REV). 3 STOP, 4 FAULT, 5 POFF a 6 PRE-EXCITING chod nie sú.",
  "invt_gd20.yaml monitoring.status_word",
  lambda: MON["status_word"]["address"] == 0x2100 and MON["status_word"]["running_values"] == [1, 2]
  and gd20_is_running(1) and gd20_is_running(2) and not gd20_is_running(3) and not gd20_is_running(4)
  and not gd20_is_running(6) and gd20_is_running(None) is None)

q(GD, "Je nulová výstupná frekvencia dôkaz, že menič stojí?",
  "Nie. Chod určuje len stavové slovo (RUN), nulová frekvencia pri RUN nie je STOP.",
  "invt_gd20.yaml komentár status_word",
  lambda: has("config/devices/invt_gd20.yaml", "Nulová frekvencia pri RUN nie je STOP."))

q(GD, "Čo sa uloží, keď menič neodpovie na čítanie stavového slova?",
  "Zapíše sa OFFLINE. Starý stav running ani status_code sa neponechajú.",
  "invt_gd20.yaml komentár, invt_gd20.py",
  lambda: has("config/devices/invt_gd20.yaml", "master zapíše OFFLINE. Starý running a status_code sa neponechajú."))

q(GD, "Ktoré merané veličiny menič číta z bloku 0x3000 až 0x3009?",
  "Frekvenciu, nastavenú frekvenciu, napätie DC zbernice, výstupné napätie, prúd, otáčky, výkon, moment, PID nastavenie a PID spätnú väzbu.",
  "invt_gd20.yaml monitoring, invt_gd20.py _BLOCK_KEYS",
  lambda: [MON[k]["address"] for k in ("running_frequency", "set_frequency", "dc_bus_voltage", "output_voltage", "output_current",
                                       "motor_speed", "output_power", "output_torque", "pid_setting", "pid_feedback")]
  == list(range(0x3000, 0x300A)))

q(GD, "Aké mierky majú frekvencia, napätie DC zbernice a prúd?",
  "Frekvencia 0,01 Hz, DC zbernica 0,1 V, prúd 0,1 A, výstupné napätie 1 V.",
  "invt_gd20.yaml monitoring",
  lambda: (MON["running_frequency"]["scale"], MON["dc_bus_voltage"]["scale"], MON["output_current"]["scale"], MON["output_voltage"]["scale"])
  == (0.01, 0.1, 0.1, 1.0))

q(GD, "Ktorý register nesie kód poruchy meniča?",
  "0x5000 (fault_code).",
  "invt_gd20.yaml monitoring.fault_code",
  lambda: MON["fault_code"]["address"] == 0x5000)

q(GD, "Ako je zapojený externý stop?",
  "Spínač medzi S4 a COM, bit 3 registra stavu DI 0x300A. V kľude je zopnutý; rozopnutie (aj prerušený vodič) spustí voľný dobeh.",
  "invt_gd20.yaml external_stop",
  lambda: (G["external_stop"]["terminal"], G["external_stop"]["bit"], G["external_stop"]["active_value"]) == ("S4", 3, 1)
  and MON["digital_input_state"]["address"] == 0x300A)

q(GD, "Ako sa z registra DI vyhodnotí aktívny externý stop?",
  "Bit 3 s hodnotou 1 znamená aktívny stop. Hodnota 8 je aktívny, 0 neaktívny, chýbajúca hodnota nevie.",
  "invt_gd20.py external_stop_active",
  lambda: external_stop_active(8, G["external_stop"]) is True and external_stop_active(0, G["external_stop"]) is False
  and external_stop_active(None, G["external_stop"]) is None and external_stop_active(7, G["external_stop"]) is False)

q(GD, "Čo sa stane po zopnutí externého stopu späť?",
  "Menič nehlási chybu a motor sám nenaštartuje; treba nový RUN.",
  "invt_gd20.yaml komentár",
  lambda: has("config/devices/invt_gd20.yaml", "Po zopnutí späť menič nehlási chybu a motor sám nenaštartuje."))

q(GD, "Ktoré parametre meniča master zapíše pri štarte?",
  "Šesť: P01.21=0, P05.10=8, P00.11=5,0 s, P00.12=5,0 s, P00.01=2 a P05.04=6. Zapíše sa len to, čo sa od meniča líši.",
  "invt_gd20.yaml setup",
  lambda: [(i["parameter"], i["expected"]) for i in gd20_setup_items(G)]
  == [("P01.21", 0), ("P05.10", 8), ("P00.11", 50), ("P00.12", 50), ("P00.01", 2), ("P05.04", 6)])

q(GD, "Ktoré dva parametre sa zapisujú len pri zastavenom meniči?",
  "P00.01 (zdroj povelu) a P05.04 (funkcia S4). Pri chode sa odložia (DEFER) a doplnia pri prvom STOP.",
  "invt_gd20.yaml setup.stop_only, invt_gd20.py",
  lambda: [k for k, i in _items().items() if i["stop_only"]] == ["run_command_source", "s4_terminal_function"]
  and has("iot_core/devices/invt_gd20.py", '"DEFER", "drive is not stopped"'))

q(GD, "Prečo sa v setupe zapíše čas rozbehu ako slovo 50, nie 5?",
  "Parameter P00.11 má mierku 0,1 s, takže 5,0 s je slovo 50.",
  "invt_gd20.py gd20_setup_word",
  lambda: gd20_setup_word(PARAMS["acceleration_time"]) == (50, None) and gd20_setup_word(PARAMS["deceleration_time"]) == (50, None))

q(GD, "Čo urobí setup s hodnotou, ktorá nie je celým krokom registra?",
  "Odmietne ju s dôvodom (napr. „not a register step“), zápis sa neuskutoční.",
  "invt_gd20.py gd20_setup_word",
  lambda: gd20_setup_word({"address": 1, "scale": 0.1, "required_value": 5.05})[1] == "not a register step"
  and gd20_setup_word({"address": 1, "min": 1, "required_value": 0})[1] == "below minimum"
  and gd20_setup_word({"address": 1, "max": 1, "required_value": 2})[1] == "above maximum"
  and gd20_setup_word({"address": 1})[1] == "missing required_value")

q(GD, "Zapisuje master PID konštanty P09.04 až P09.06?",
  "Nie. Konštanty PID sú v meniči a master ich pri štarte neprepíše; hodnoty v YAML sú len poznámka z manuálu (kp 1,00, Ti 0,10 s, Td 0,00 s).",
  "invt_gd20.yaml pid_defaults, setup.parameters",
  lambda: not {"pid_kp", "pid_ti", "pid_td"} & set(G["setup"]["parameters"]) and G["pid_defaults"] == {"kp": 1.0, "ti_s": 0.1, "td_s": 0.0})

q(GD, "Ktoré ďalšie parametre meniča sa len porovnávajú v pomocnom skripte?",
  "Zdroj frekvencie P00.06=7, zdroj PID referencie P09.00=6, zdroj spätnej väzby P09.02=1, Modbus rýchlosť P14.01=3 a formát P14.02=0.",
  "invt_gd20.yaml parameters required_value, scripts/test_gd20_pid.py",
  lambda: [PARAMS[k]["required_value"] for k in ("frequency_source_a", "pid_reference_source", "pid_feedback_source", "modbus_baudrate", "modbus_format")]
  == [7, 6, 1, 3, 0] and "frequency_source_a" not in G["setup"]["parameters"])

q(GD, "Ako sa počíta stabilita tlaku meniča?",
  "Rozdiel PID spätnej väzby od nastavenej hodnoty musí byť do 50 kPa, menič online, beží a vzorka je mladšia ako 10 s. Napr. 805 pri 800 je stabilné, 851 nie.",
  "invt_gd20.py gd20_stability, em2rs_556.yaml p7_trim.invt_tolerance_kpa",
  lambda: CFG["em2rs_556"]["valve"]["p7_trim"]["invt_tolerance_kpa"] == 50 and G["stability"]["max_age_s"] == 10
  and gd20_stability(800, 830, 50, 1, 1, 5, 10) == (True, 30.0) and gd20_stability(800, 851, 50, 1, 1, 5, 10)[0] is False
  and gd20_stability(800, 850, 50, 1, 1, 5, 10)[0] is True)

q(GD, "Kedy menič nie je stabilný napriek malému rozdielu tlaku?",
  "Keď je vzorka stará (nad 10 s), menič nebeží alebo nie je online, alebo chýba nastavená či spätná hodnota.",
  "invt_gd20.py gd20_stability",
  lambda: not gd20_stability(800, 800, 50, 1, 1, 11, 10)[0] and not gd20_stability(800, 800, 50, 0, 1, 1, 10)[0]
  and not gd20_stability(800, 800, 50, 1, 0, 1, 10)[0] and not gd20_stability(None, 800, 50, 1, 1, 1, 10)[0])

q(GD, "Ako sa počíta vek vzorky meniča a čo pri vzorke z budúcnosti?",
  "Je to rozdiel teraz a času vzorky; záporný vek (hodiny poskočili) sa berie ako 0 s. Chýbajúci čas dáva nič.",
  "invt_gd20.py gd20_sample_age_s",
  lambda: gd20_sample_age_s(NOW - timedelta(seconds=7), NOW) == 7.0 and gd20_sample_age_s(NOW + timedelta(seconds=3), NOW) == 0.0
  and gd20_sample_age_s(None, NOW) is None)

q(GD, "Ako sa počítajú prevádzkové hodiny meniča?",
  "Sčítavajú sa sekundy medzi dvoma po sebe nasledujúcimi vzorkami v chode; jeden krok je najviac 10 s, aby výpadok nezvýšil hodiny.",
  "invt_gd20.py gd20_run_account, GD20_RUN_GAP_MAX_S",
  lambda: GD20_RUN_GAP_MAX_S == 10 and gd20_run_account(1, NOW, 1, NOW + timedelta(seconds=5)) == (5, True)
  and gd20_run_account(1, NOW, 1, NOW + timedelta(seconds=60)) == (10, True))

q(GD, "Pripočíta sa čas, keď menič predtým stál alebo bol offline?",
  "Nie. Počíta sa iba keď bola predošlá aj súčasná vzorka v chode; inak 0 s. Neznámy stav dáva 0 a False.",
  "invt_gd20.py gd20_run_account",
  lambda: gd20_run_account(0, NOW, 1, NOW + timedelta(seconds=5)) == (0, True)
  and gd20_run_account(1, NOW, 0, NOW + timedelta(seconds=5)) == (0, True) and gd20_run_account(1, NOW, None, NOW) == (0, False))

q(GD, "Ako sa sekundy chodu prevedú na hodiny v HMI?",
  "Podeľou 3600 a zaokrúhlia na 0,1 h: 5400 s je 1,5 h, 3600 s je 1,0 h. Záporné alebo chýbajúce nie je.",
  "invt_gd20.py gd20_run_hours",
  lambda: gd20_run_hours(5400) == 1.5 and gd20_run_hours(3600) == 1.0 and gd20_run_hours(None) is None and gd20_run_hours(-1) is None)

q(GD, "Opakuje master po štarte starý povel RUN z databázy?",
  "Nie. Starý RUN sa po štarte masteru neprehrá, čerpadlo sa samo nerozbehne. Prehrá sa len STOP, ktorý mohol prísť pred prvým cyklom.",
  "invt_gd20.py _apply_pending_command",
  lambda: has("iot_core/devices/invt_gd20.py", "Starý RUN sa po štarte mastera neprehráva. STOP áno",
              'if row is None or str(row[0]).strip() != "0":'))

q(GD, "Zapíše master žiadaný tlak, ktorý menič už má?",
  "Nie. Ak sa surová hodnota v meniči zhoduje, nič sa nepíše a zápis nastane len pri odchýlke („setpoint mismatch“).",
  "invt_gd20.py _write_setpoint",
  lambda: has("iot_core/devices/invt_gd20.py", "kpa_to_pid_raw(actual_kpa, command) == raw", "GD20 setpoint mismatch"))

q(GD, "Kedy master ignoruje zadanú hodnotu tlaku?",
  "Keď nie je číslo alebo je mimo 0–1500 kPa (nedá sa previesť na surovú hodnotu). Zaznamená „GD20 setpoint ignored“.",
  "invt_gd20.py",
  lambda: has("iot_core/devices/invt_gd20.py", "self._ignore_setpoint(row)", "GD20 setpoint ignored:"))

q(GD, "Kedy master RUN neprevedie do meniča?",
  "Pri aktívnom externom stope, pri blokujúcom alarme a keď teploty nepovoľujú štart. Servisný RUN so živou servisnou reláciou obchádza alarm aj teploty, externý stop nie.",
  "invt_gd20.py _apply_pending_command",
  lambda: has("iot_core/devices/invt_gd20.py", "GD20 RUN blocked by external stop", "GD20 RUN blocked by alarm",
              "GD20 RUN blocked by temperatures", "service_run = source == RUN_SOURCE and self._service_session_open(db_conn)"))

q(GD, "Aká hodnota povelu RUN a STOP sa ukladá do control_state gd20_run?",
  "Text „1“ znamená RUN, „0“ STOP, iná hodnota sa ignoruje. Master z nich zapíše 0x0001 alebo 0x0005 do 0x2000.",
  "invt_gd20.py",
  lambda: has("iot_core/devices/invt_gd20.py", 'if value == "1":', 'elif value == "0":', 'values["run_forward"]', 'values["stop"]'))

q(GD, "Rozlišujú sa dva povely v tej istej sekunde?",
  "Áno. Časová značka má len sekundy, preto je kľúčom povelu aj hodnota a zdroj; RUN a STOP v jednej sekunde sa nezlúčia.",
  "invt_gd20.py _command_key",
  lambda: has("iot_core/devices/invt_gd20.py", "updated_ts má len sekundy. RUN a STOP v tej istej sekunde rozlíši hodnota a zdroj.")
  and __import__("iot_core.devices.invt_gd20", fromlist=["x"])._command_key(("1", NOW, "hmi")) != __import__("iot_core.devices.invt_gd20", fromlist=["x"])._command_key(("0", NOW, "hmi")))

q(GD, "Čo sa uloží do stavu meniča, keď čítanie zlyhá?",
  "Riadok stavu dostane online 0 a running 0, updated_ts sa nepohne (drží poslednú dobrú vzorku), aby HMI neukazovalo starý chod.",
  "invt_gd20.py _set_offline",
  lambda: has("iot_core/devices/invt_gd20.py", "SET online = 0,", "running = 0,", "updated_ts = updated_ts"))
