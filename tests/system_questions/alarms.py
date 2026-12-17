from datetime import timedelta

from iot_core.alarms.book import (
    CAVITATION, COMM_LOSS, EM2RS_FAULT, GD20_FAULT, LOOP_RANGE, T_COND_HIGH,
    T_EVAP_LOW, T_GEN_LOW, TEMP_SOURCE, closed_stop_limit_steps, drive_fault,
)
from iot_core.mail.alarm_mail import build_alarm_message, load_recipients
from iot_core.ready import (
    channel_hyst, channel_in_limit, condenser_below_start, condenser_high,
    evaporator_band, generator_below_stop, generator_cold, operation_ready,
    ready_max_age_s, ready_max_gap_s, start_hold_s, temperatures_allow_start,
)

from .base import (
    CFG, NOW, at, drive, has, lacks, new_book, q, state, stopped, temps, text,
)

START = "Štart a pripravenosť"
ALARM = "Alarmy a mail"
CAV = "Kavitácia"

CH = CFG["channels"]


def vals(gen=85.0, cond=20.0, evap=25.0):

    return [evap, None, gen, None, None, cond, None, None]


def series(values, start=-130, end=0, step=5, skip=()):

    return [(at(s), values) for s in range(start, end + 1, step) if s not in skip]


def ready(samples, **kw):

    return operation_ready(CH, samples, NOW, hold_s=120, max_age_s=10, max_gap_s=15, **kw)


# --------------------------------------------------
# SCENÁRE S REÁLNOU KONFIGURÁCIOU
# --------------------------------------------------

def cycle(book, repo, seconds, gen=85.0, cond=20.0, evap=25.0, running=True, **extra):

    ts = at(seconds)
    temps(repo, ts, gen=gen, cond=cond, evap=evap)

    if running:
        drive(repo, ts, **extra)
    else:
        stopped(repo, ts, **extra)

    book.observe(None, ts)
    return ts


def temp_scenario(first, second, hold=15, **start_values):

    """Dva vzorky s odstupom hold sekúnd. first/second sú kwargs pre cycle()."""

    book, repo = new_book()
    book.start_check = lambda: False
    cycle(book, repo, 0, **first)
    cycle(book, repo, hold, **second)
    return book, repo


def gen_state(repo):

    return state(repo, T_GEN_LOW, TEMP_SOURCE, 3)


def cond_state(repo):

    return state(repo, T_COND_HIGH, TEMP_SOURCE, 6)


def evap_state(repo):

    return state(repo, T_EVAP_LOW, TEMP_SOURCE, 1)


def cavitation_run(freq, pressure=700.0, wait=10, armed=True, gen=85.0, enabled=True):

    book, repo = new_book()
    book.start_check = lambda: False
    book.cavitation_enabled = enabled

    if armed:
        cycle(book, repo, 0, gen=gen, ai2_kpa=810.0, frequency_actual_hz=40.0)

    cycle(book, repo, 5, gen=gen, ai2_kpa=pressure, frequency_actual_hz=freq)
    cycle(book, repo, 5 + wait, gen=gen, ai2_kpa=pressure, frequency_actual_hz=freq)
    return book, repo


def cav_state(repo):

    return state(repo, CAVITATION, "invt_gd20", 100)


def comm_misses(source, device_id, inhibit, count):

    book, repo = new_book()

    for _ in range(count):
        book.note_link(None, source, device_id, False, inhibit, NOW)

    return book, repo


# --------------------------------------------------
# ŠTART A PRIPRAVENOSŤ
# --------------------------------------------------

q(START, "Aké dve teploty rozhodujú, či sa smie spustiť čerpadlo?",
  "Iba t_gen_in (vstup do generátora) a t_cond_in (vstup do kondenzátora). Ostatné kanály podmienku štartu nemenia.",
  "ready.py READY_CHANNELS",
  lambda: __import__("iot_core.ready", fromlist=["x"]).READY_CHANNELS == ("t_gen_in", "t_cond_in")
  and temperatures_allow_start(CH, vals(85, 20, None)) and temperatures_allow_start(CH, vals(85, 20, -30.0)))

q(START, "Od akej teploty generátora je štart povolený?",
  "Od 81 °C (ready_min 80 plus hysteréza 1). Pri 80,9 °C ešte nie.",
  "ck_3083es_8ch.yaml t3, ready.py channel_in_limit",
  lambda: temperatures_allow_start(CH, vals(81.0, 20)) and not temperatures_allow_start(CH, vals(80.9, 20)))

q(START, "Do akej teploty vstupu do kondenzátora je štart povolený?",
  "Pod 27 °C (ready_max 28 mínus hysteréza 1). Pri presne 27,0 °C štart ešte nie je povolený.",
  "ck_3083es_8ch.yaml t6, ready.py channel_in_limit",
  lambda: temperatures_allow_start(CH, vals(85, 26.9)) and not temperatures_allow_start(CH, vals(85, 27.0)))

q(START, "Čo urobí štartová podmienka, keď niektorá z dvoch teplôt chýba (NULL)?",
  "Neumožní štart. Chýbajúca hodnota sa berie ako nesplnená podmienka.",
  "ready.py channel_in_limit",
  lambda: not temperatures_allow_start(CH, vals(None, 20)) and not temperatures_allow_start(CH, vals(85, None)))

q(START, "Ako dlho musia byť podmienky štartu nepretržite splnené?",
  "120 sekúnd (ck_3083es_8ch.start.hold_s). 120 s stačí, 115 s nie.",
  "ck_3083es_8ch.yaml start.hold_s, ready.py operation_ready",
  lambda: start_hold_s(CFG) == 120 and ready(series(vals())) and not ready(series(vals(), start=-115)))

q(START, "Ako starý môže byť najnovší teplotný vzorok pre štart?",
  "Najviac 10 sekúnd (alarms.ready_max_age_s). Vzorka stará 10 s ešte platí, 11 s už nie.",
  "common.yaml alarms.ready_max_age_s",
  lambda: ready_max_age_s(CFG) == 10 and ready(series(vals(), end=-10)) and not ready(series(vals(), end=-11, step=1, start=-140)))

q(START, "Čo sa stane, keď sa v teplotných vzorkách objaví medzera?",
  "Medzera väčšia ako 15 s (ready_max_gap_s) vynuluje odpočet 120 s. Jedno vynechané meranie (medzera presne 15 s) štart nezruší.",
  "common.yaml alarms.ready_max_gap_s, ready.py",
  lambda: ready_max_gap_s(CFG) == 15 and ready(series(vals(), skip=(-70, -65), start=-130)) is True
  and not ready(series(vals(), skip=(-70, -65, -60), start=-130)) is True)

q(START, "Čo sa stane s odpočtom, keď jedna vzorka podmienky nesplní?",
  "Odpočet sa vynuluje a musí sa spustiť odznova. Platí len súvislý úsek splnených vzoriek až po dnešok.",
  "ready.py operation_ready",
  lambda: not ready(series(vals()) + [(at(-60), vals(70, 20))]) and ready(series(vals(), start=-130) + [(at(-132), vals(70, 20))]))

q(START, "Ak je hold_s rovné 0, kedy je štart povolený?",
  "Hneď, ak je najnovšia vzorka čerstvá a teploty sú v poriadku. Odpočet sa nepoužije.",
  "ready.py operation_ready",
  lambda: operation_ready(CH, [(at(0), vals())], NOW, hold_s=0) is True)

q(START, "Čo vráti vyhodnotenie, keď nie je žiadna teplotná vzorka?",
  "False (štart nie je povolený).",
  "ready.py operation_ready",
  lambda: operation_ready(CH, [], NOW) is False and operation_ready(CH, None, NOW) is False)

q(START, "Aký chod môže zdržať automatický štart okrem 120 s?",
  "Vstup do výparníka t_evap_in: kým je pod dolnou hranicou (stav low) alebo ešte nedržal 120 s nad ňou, automatický štart čaká.",
  "alarms/book.py _evaporator_blocks_auto_start",
  lambda: has("iot_core/alarms/book.py", "def _evaporator_blocks_auto_start", "held < self.temp_start_hold_s"))

q(START, "Od akej teploty generátora sa chod zastaví?",
  "Pod 79 °C (ready_min 80 mínus hysteréza 1), po 15 s trvania. Pri 79,0 °C ešte nie.",
  "ready.py generator_below_stop",
  lambda: generator_below_stop(CH, vals(78.9)) and not generator_below_stop(CH, vals(79.0)))

q(START, "Ako sa líši „studený generátor“ od zastavenia pre nízku teplotu?",
  "Studený generátor je pod 80 °C (bez hysterézy). Používa sa pri kavitácii: studený generátor nie je porucha čerpadla, takže nevznikne alarm.",
  "ready.py generator_cold, alarms/book.py _observe_cavitation",
  lambda: generator_cold(CH, vals(79.9)) and not generator_cold(CH, vals(80.0)))

q(START, "Od akej teploty vstupu do kondenzátora sa chod zastaví?",
  "Nad 29 °C (ready_max 28 plus hysteréza 1), po 15 s trvania. Pri 29,0 °C ešte nie.",
  "ready.py condenser_high",
  lambda: condenser_high(CH, vals(cond=29.1)) and not condenser_high(CH, vals(cond=29.0)))

q(START, "Aká je horná hranica kondenzátora, keď je menič stabilný?",
  "Nad 31 °C (ready_max_stable 30 plus hysteréza 1). Do 31,0 °C stabilný menič ide ďalej.",
  "ck_3083es_8ch.yaml t6.ready_max_stable, ready.py",
  lambda: not condenser_high(CH, vals(cond=30.9), stable=True) and condenser_high(CH, vals(cond=31.1), stable=True)
  and not condenser_high(CH, vals(cond=31.0), stable=True))

q(START, "Od akej teploty sa kondenzátor považuje za dosť nízky na štart?",
  "Pod 27 °C (ready_max mínus hysteréza).",
  "ready.py condenser_below_start",
  lambda: condenser_below_start(CH, vals(cond=26.9)) and not condenser_below_start(CH, vals(cond=27.0)))

q(START, "Aké pásmo má vstup do výparníka t_evap_in?",
  "Pod 17 °C je stav low (stop), nad 19 °C ok (obnova), medzi 17 a 19 °C vrátane drží predchádzajúci stav (hold).",
  "ready.py evaporator_band",
  lambda: evaporator_band(CH, vals(evap=16.9))[1] == "low" and evaporator_band(CH, vals(evap=17.0))[1] == "hold"
  and evaporator_band(CH, vals(evap=19.0))[1] == "hold" and evaporator_band(CH, vals(evap=19.1))[1] == "ok")

q(START, "Čo vráti pásmo výparníka, keď chýba teplota?",
  "Kanál bez hodnoty, teda nie je ani low, ani ok. Chýbajúca teplota samotná zastavenie nespôsobí.",
  "ready.py evaporator_band",
  lambda: evaporator_band(CH, vals(evap=None))[1] is None)

q(START, "Aká hysteréza sa použije, keď je ready_hyst záporný alebo chýba?",
  "Nula. Záporná, prázdna alebo nečíselná hysteréza sa berie ako 0.",
  "ready.py channel_hyst",
  lambda: channel_hyst({"ready_hyst": -3}) == 0 and channel_hyst({}) == 0 and channel_hyst({"ready_hyst": "x"}) == 0
  and channel_hyst({"ready_hyst": 2}) == 2.0 and channel_hyst(None) == 0)

q(START, "Môže kanál bez ready_min a ready_max zabezpečiť podmienku štartu?",
  "Nie. channel_in_limit vráti pre kanál bez hraníc False.",
  "ready.py channel_in_limit",
  lambda: channel_in_limit({"name": "x"}, 50) is False and channel_in_limit({"ready_min": 10}, "abc") is False)

q(START, "Čo sa stane s nesprávnymi hodnotami čakacích časov v YAML?",
  "Neplatná alebo nekladná hodnota ready_max_age_s a ready_max_gap_s sa nahradí predvolenou (10 s a 15 s). hold_s s neplatným textom sa berie ako 120.",
  "ready.py _positive_seconds, start_hold_s",
  lambda: ready_max_age_s({"alarms": {"ready_max_age_s": 0}}) == 10 and ready_max_gap_s({"alarms": {"ready_max_gap_s": "x"}}) == 15
  and start_hold_s({"ck_3083es_8ch": {"start": {"hold_s": "x"}}}) == 120 and ready_max_age_s({}) == 10)

q(START, "Aká podmienka sa nevyžaduje, keď servisný režim spúšťa čerpadlo?",
  "Servisný chod (alebo otvorený testovací plán) obchádza teplotnú podmienku štartu aj automatické zastavenia; ručný STOP ostáva.",
  "app.py gd20 run, alarms/book.py _service_run_holds",
  lambda: has("app.py", "temperatures are not ready") and has("iot_core/alarms/book.py", "_service_run_holds", "service_bypass"))

q(START, "Čo spôsobí automatický stop pre teplotu a čo sa stane potom?",
  "Master pošle STOP s zdrojom alarm a zaznamená obnovu (temp_recover). Keď sa teploty vrátia a trvajú, menič sa po odpočte znova sám spustí.",
  "alarms/book.py _stop_for_*, _recover_temperature",
  lambda: has("iot_core/alarms/book.py", "arm_temp_recover", "request_gd20_run", "def _recover_temperature"))

# --------------------------------------------------
# AUTOMATICKÉ STOPY (scenáre)
# --------------------------------------------------

q(START, "Čo sa stane, keď je generátor 15 s pod 79 °C počas chodu?",
  "Vznikne varovanie T_GEN_LOW (trieda WARNING, nezamyká a neblokuje chod), master pošle STOP a zapamätá si obnovu po opätovnom ohreve.",
  "alarms/book.py _observe_generator",
  lambda: (lambda b, r: gen_state(r)["class"] == "WARNING" and r.stops == 1 and int(r.recover["armed"]) == 1
           and not b.blocks(None))(*temp_scenario(dict(gen=78.9), dict(gen=78.9))))

q(START, "Zastaví sa chod pri generátore 79,5 °C?",
  "Nie. Stop hranica je 79 °C (80 mínus hysteréza 1), takže pásmo 79 až 81 °C chod nezastaví.",
  "alarms/book.py _observe_generator",
  lambda: (lambda b, r: gen_state(r) is None and r.stops == 0)(*temp_scenario(dict(gen=79.5), dict(gen=79.5))))

q(START, "Zastaví sa chod už po 14 s pod hranicou generátora?",
  "Nie, stop_hold_s je 15 s. Po 14 s ešte nič, po 15 s stop.",
  "ck_3083es_8ch.yaml start.stop_hold_s",
  lambda: CFG["ck_3083es_8ch"]["start"]["stop_hold_s"] == 15
  and (lambda b, r: r.stops == 0 and gen_state(r) is None)(*temp_scenario(dict(gen=70.0), dict(gen=70.0), hold=14))
  and (lambda b, r: r.stops == 1)(*temp_scenario(dict(gen=70.0), dict(gen=70.0), hold=15)))

q(START, "Čo urobí studený generátor, keď menič nebeží?",
  "Varovanie T_GEN_LOW sa zobrazí, ale STOP ani obnova sa nenastavia (nie je čo zastaviť).",
  "alarms/book.py _observe_generator",
  lambda: (lambda b, r: gen_state(r) is not None and r.stops == 0 and r.recover is None)(
      *temp_scenario(dict(gen=70.0, running=False), dict(gen=70.0, running=False))))

q(START, "Čo sa stane pri vstupe do kondenzátora nad 29 °C po 15 s?",
  "Varovanie T_COND_HIGH, STOP a obnova po poklese teploty. Chod blokuje len dočasne, nie ako zamknutý alarm.",
  "alarms/book.py _stop_for_condenser",
  lambda: (lambda b, r: cond_state(r)["class"] == "WARNING" and r.stops == 1 and not b.blocks(None))(
      *temp_scenario(dict(cond=29.5), dict(cond=29.5))))

q(START, "Zastaví sa chod pri kondenzátore presne 29,0 °C?",
  "Nie. Hranica je prísne vyššia než 29,0 °C.",
  "ready.py condenser_high",
  lambda: (lambda b, r: cond_state(r) is None and r.stops == 0)(*temp_scenario(dict(cond=29.0), dict(cond=29.0))))

q(START, "Tolerujú sa vyššie teploty kondenzátora, keď je tlak v pumpe stabilný?",
  "Áno. Pri stabilnom meniči (odchýlka PID do 50 kPa) sa stop posúva na 31 °C. Pri 30,5 °C chod pokračuje, pri 31,5 °C sa zastaví.",
  "alarms/book.py _stop_for_condenser",
  lambda: (lambda calm, hot: calm[1].stops == 0 and hot[1].stops == 1)(
      temp_scenario(dict(cond=30.5, pid_setpoint_kpa=800.0, pid_feedback_kpa=805.0),
                    dict(cond=30.5, pid_setpoint_kpa=800.0, pid_feedback_kpa=805.0)),
      temp_scenario(dict(cond=31.5, pid_setpoint_kpa=800.0, pid_feedback_kpa=805.0),
                    dict(cond=31.5, pid_setpoint_kpa=800.0, pid_feedback_kpa=805.0))))

q(START, "Čo sa stane s nestabilným tlakom (odchýlka nad 50 kPa) pri 30,5 °C kondenzátora?",
  "Menič sa pokladá za nestabilný, takže platí bežný limit 29 °C a po 15 s sa chod zastaví.",
  "alarms/book.py _gd20_pressure_stable",
  lambda: (lambda b, r: r.stops == 1)(*temp_scenario(
      dict(cond=30.5, pid_setpoint_kpa=800.0, pid_feedback_kpa=860.0),
      dict(cond=30.5, pid_setpoint_kpa=800.0, pid_feedback_kpa=860.0))))

q(START, "Čo sa stane, keď je vstup do výparníka 15 s pod 17 °C?",
  "Varovanie T_EVAP_LOW, STOP a obnova po poklese pod dolnú hranicu a opätovnom prekročení 19 °C.",
  "alarms/book.py _observe_evaporator",
  lambda: (lambda b, r: evap_state(r)["class"] == "WARNING" and r.stops == 1)(
      *temp_scenario(dict(evap=16.5), dict(evap=16.5))))

q(START, "Zastaví sa chod pri vstupe do výparníka 17,5 °C?",
  "Nie, 17 až 19 °C je pásmo bez zásahu.",
  "alarms/book.py _observe_evaporator",
  lambda: (lambda b, r: evap_state(r) is None and r.stops == 0)(*temp_scenario(dict(evap=17.5), dict(evap=17.5))))

q(START, "Môže prepnúť teplota z varovania na zamknutý alarm?",
  "Nie. Teplotné alarmy T_GEN_LOW, T_COND_HIGH a T_EVAP_LOW sú len WARNING, nezamykajú sa a po návrate podmienky zmiznú bez potvrdenia.",
  "alarms/book.py",
  lambda: (lambda b, r: gen_state(r)["latched"] in (0, False) and gen_state(r)["inhibit_run"] in (0, False)
           and gen_state(r)["class"] == "WARNING")(*temp_scenario(dict(gen=70.0), dict(gen=70.0))))

def _cold_warning_clears():

    book, repo = temp_scenario(dict(gen=70.0, running=False), dict(gen=70.0, running=False))
    book.start_check = lambda: False
    cycle(book, repo, 30, gen=82.0, running=False)
    still_there = gen_state(repo) is not None
    book.start_check = lambda: True
    cycle(book, repo, 35, gen=82.0, running=False)
    return still_there and gen_state(repo) is None


q(START, "Zruší sa varovanie o studenom generátore automaticky?",
  "Áno, ale až keď teploty znova umožnia štart (pripravenosť po 120 s). Dovtedy varovanie ostáva zobrazené aj pri už vyššej teplote.",
  "alarms/book.py _observe_generator, tests/test_alarm_book.py",
  _cold_warning_clears)

# --------------------------------------------------
# ALARMY A MAIL
# --------------------------------------------------

q(ALARM, "Aké kódy alarmov systém pozná?",
  "COMM_LOSS, GD20_FAULT, EM2RS_FAULT, CAVITATION, T_GEN_LOW, T_COND_HIGH, T_EVAP_LOW a LOOP_RANGE.",
  "alarms/book.py",
  lambda: [COMM_LOSS, GD20_FAULT, EM2RS_FAULT, CAVITATION, T_GEN_LOW, T_COND_HIGH, T_EVAP_LOW, LOOP_RANGE]
  == ["COMM_LOSS", "GD20_FAULT", "EM2RS_FAULT", "CAVITATION", "T_GEN_LOW", "T_COND_HIGH", "T_EVAP_LOW", "LOOP_RANGE"])

q(ALARM, "Po koľkých po sebe nasledujúcich neúspešných cykloch vznikne COMM_LOSS?",
  "Po 3 (alarms.comm_fail_cycles), čo pri 5 s perióde je približne 15 s. Po 2 cykloch alarm ešte nie je.",
  "common.yaml alarms.comm_fail_cycles",
  lambda: CFG["alarms"]["comm_fail_cycles"] == 3 and state(comm_misses("ck_7082e", 3, True, 2)[1], COMM_LOSS, "ck_7082e", 3) is None
  and state(comm_misses("ck_7082e", 3, True, 3)[1], COMM_LOSS, "ck_7082e", 3) is not None)

q(ALARM, "Ktoré výpadky komunikácie blokujú chod?",
  "Slučky CK-7082E a menič INVT GD20. Výpadok teplomeru CK-3083ES alebo ventilu EM2RS chod neblokuje.",
  "modbus_master.py _LINK",
  lambda: {k: v for k, v in __import__("iot_core.runners.modbus_master", fromlist=["x"])._LINK.items()}
  == {"CK-3083ES_8CH": ("ck_3083es", False), "CK-7082E_8CH": ("ck_7082e", True),
      "INVT GD20": ("invt_gd20", True), "EM2RS-556": ("em2rs_556", False)})

q(ALARM, "Je COMM_LOSS pre CK-7082E zamknutý a čo ho uvoľní?",
  "Je to ALARM so zámkom (latched), blokuje chod a uvoľní ho len potvrdenie (ACK) po návrate spojenia.",
  "alarms/book.py note_link",
  lambda: (lambda s: s["class"] == "ALARM" and int(s["latched"]) == 1 and int(s["inhibit_run"]) == 1
           and s["release_policy"] == "ACK")(state(comm_misses("ck_7082e", 3, True, 3)[1], COMM_LOSS, "ck_7082e", 3)))

q(ALARM, "Blokuje COMM_LOSS teplomeru chod čerpadla?",
  "Nie. Je zamknutý ALARM, ale s príznakom inhibit_run 0.",
  "alarms/book.py note_link",
  lambda: (lambda b, r: int(state(r, COMM_LOSS, "ck_3083es", 2)["inhibit_run"]) == 0 and not b.blocks(None))(
      *comm_misses("ck_3083es", 2, False, 3)))

q(ALARM, "Čo sa stane s COMM_LOSS po obnove spojenia?",
  "Podmienka sa vypne, ale záznam ostáva v zozname, kým ho operátor nepotvrdí. Chod ostáva blokovaný do ACK.",
  "alarms/book.py note_link",
  lambda: (lambda b, r: (b.note_link(None, "invt_gd20", 100, True, True, NOW),
                         int(state(r, COMM_LOSS, "invt_gd20", 100)["condition_on"]) == 0 and b.blocks(None))[1])(
      *comm_misses("invt_gd20", 100, True, 3)))

q(ALARM, "Čo urobí potvrdenie (ACK) COMM_LOSS po návrate spojenia?",
  "Odstráni stav alarmu a odblokuje chod. Pri stále trvajúcej poruche len označí ACK a stav ostane.",
  "alarms/book.py acknowledge",
  lambda: (lambda b, r: (b.note_link(None, "invt_gd20", 100, True, True, NOW),
                         b.acknowledge(None, COMM_LOSS, "invt_gd20", 100, NOW),
                         state(r, COMM_LOSS, "invt_gd20", 100) is None and not b.blocks(None))[2])(
      *comm_misses("invt_gd20", 100, True, 3))
  and (lambda b, r: (b.acknowledge(None, COMM_LOSS, "invt_gd20", 100, NOW),
                     state(r, COMM_LOSS, "invt_gd20", 100)["ack_ts"] is not None)[1])(*comm_misses("invt_gd20", 100, True, 3)))

q(ALARM, "Aký je rozdiel medzi triedami ALARM a WARNING?",
  "ALARM je zamknutý (latched) a uvoľní ho ACK, môže blokovať chod a ako jediný posiela mail. WARNING sa sám zruší, nemá ACK a mail nesposiela.",
  "alarms/book.py _raise, _notify_alarm",
  lambda: has("iot_core/alarms/book.py", 'event.get("class") != "ALARM"'))

q(ALARM, "Kedy vznikne GD20_FAULT?",
  "Keď stav meniča je 4 (FAULT) alebo kód poruchy je nenulový. Vzniká ako ALARM s blokovaním chodu.",
  "alarms/book.py drive_fault",
  lambda: drive_fault(4, 0) and drive_fault(1, 5) and not drive_fault(3, 0) and not drive_fault(1, None))

q(ALARM, "Čo sa stane s GD20_FAULT, keď menič prestane odpovedať?",
  "Nezruší sa. Offline stav alarm neuvoľní. Uvoľní ho ACK po zmiznutí poruchy.",
  "tests/test_alarm_book.py, alarms/book.py",
  lambda: (lambda b, r: (drive(r, NOW, running=0, status_code=4, fault_code=37), b.observe(None, NOW),
                         drive(r, NOW, running=0, online=0, status_code=3, fault_code=0), b.observe(None, NOW),
                         state(r, GD20_FAULT, "invt_gd20", 100) is not None and b.blocks(None))[4])(*new_book()))

q(ALARM, "Blokuje porucha ventilu EM2RS chod čerpadla?",
  "Nie. EM2RS_FAULT je ALARM bez inhibit_run, takže čerpadlo môže bežať.",
  "alarms/book.py",
  lambda: (lambda b, r: (setattr(r, "em2rs", {"device_id": 31, "online": 1, "alarm": 1, "alarm_text": "x"}),
                         b.observe(None, NOW),
                         int(state(r, EM2RS_FAULT, "em2rs_556", 31)["inhibit_run"]) == 0 and not b.blocks(None))[2])(*new_book()))

q(ALARM, "Aké hranice prúdu rozhodujú o LOOP_RANGE a ktoré kanály sa pozerajú?",
  "Kanály i6, i7 a i8; alarm pri prúde pod 3,5 mA alebo nad 21,0 mA.",
  "common.yaml alarms",
  lambda: (lambda b, r: (setattr(r, "loop", {"ts": NOW, "i6": 3.4, "i7": 21.1, "i8": 12.0}),
                         drive(r, NOW, running=0, status_code=3), b.observe(None, NOW),
                         state(r, LOOP_RANGE, "ck_7082e", 6) is not None and state(r, LOOP_RANGE, "ck_7082e", 7) is not None
                         and state(r, LOOP_RANGE, "ck_7082e", 8) is None)[3])(*new_book()))

q(ALARM, "Je LOOP_RANGE vždy ALARM?",
  "Nie. Počas chodu meniča je zamknutý ALARM s blokovaním chodu, pri zastavenom meniči len WARNING bez zámku.",
  "alarms/book.py",
  lambda: (lambda b, r: (setattr(r, "loop", {"ts": NOW, "i6": 2.0, "i7": 12.0, "i8": 12.0}),
                         drive(r, NOW), b.observe(None, NOW),
                         state(r, LOOP_RANGE, "ck_7082e", 6)["class"] == "ALARM" and b.blocks(None))[3])(*new_book())
  and (lambda b, r: (setattr(r, "loop", {"ts": NOW, "i6": 2.0, "i7": 12.0, "i8": 12.0}),
                     stopped(r, NOW), b.observe(None, NOW),
                     state(r, LOOP_RANGE, "ck_7082e", 6)["class"] == "WARNING")[3])(*new_book()))

q(ALARM, "Považuje sa prúd presne 3,5 mA alebo 21,0 mA za poruchu?",
  "Nie. Porucha je až pod 3,5 a nad 21,0 mA.",
  "alarms/book.py",
  lambda: (lambda b, r: (setattr(r, "loop", {"ts": NOW, "i6": 3.5, "i7": 21.0, "i8": 12.0}),
                         drive(r, NOW), b.observe(None, NOW), b.open_rows(None) == [])[3])(*new_book()))

q(ALARM, "Kedy sa pošle mail o alarme?",
  "Raz pri vzniku alarmu triedy ALARM. Varovania (WARNING) mail nespúšťajú a opakované cykly ten istý alarm znova neposielajú.",
  "alarms/book.py _notify_alarm",
  lambda: (lambda b, r: (b.note_link(None, "ck_3083es", 2, False, False, NOW), b.note_link(None, "ck_3083es", 2, False, False, NOW),
                         b.note_link(None, "ck_3083es", 2, False, False, NOW), b.note_link(None, "ck_3083es", 2, False, False, NOW),
                         len(b.sent) == 1 and b.sent[0]["code"] == COMM_LOSS)[4])(*new_book())
  and (lambda b, r: (temp_scenario(dict(gen=70.0), dict(gen=70.0)) and True))(*new_book())
  and temp_scenario(dict(gen=70.0), dict(gen=70.0))[0].sent == [])

q(ALARM, "Čo obsahuje predmet a hlavička alarmového mailu?",
  "Predmet „ALARM <meno hostiteľa> <kód>“ a hlavičku Auto-Submitted: auto-generated, aby odpovedače neodpovedali.",
  "mail/alarm_mail.py build_alarm_message",
  lambda: (lambda m: m["Subject"].startswith("ALARM ") and m["Subject"].endswith(" COMM_LOSS")
           and m["Auto-Submitted"] == "auto-generated")(
      build_alarm_message({"from": "a@b.c"}, ["x@y.z"], {"code": "COMM_LOSS", "source": "ck_7082e", "device_id": 3, "inhibit_run": 1})))

q(ALARM, "Čo mail hovorí o blokovaní chodu?",
  "Riadok „Blokuje chod: áno“ pri inhibit_run = 1, inak „nie“.",
  "mail/alarm_mail.py",
  lambda: "Blokuje chod: áno" in build_alarm_message({"from": "a"}, ["x"], {"code": "A", "inhibit_run": 1}).get_content()
  and "Blokuje chod: nie" in build_alarm_message({"from": "a"}, ["x"], {"code": "A", "inhibit_run": 0}).get_content())

q(ALARM, "Ako sa posiela mail a kedy to skončí chybou?",
  "SMTP s STARTTLS, 20 s timeout, 2 pokusy s 3 s pauzou. Mail beží vo vlákne na pozadí, chyba odoslania nezastaví master.",
  "mail/alarm_mail.py",
  lambda: has("iot_core/mail/alarm_mail.py", "smtp.starttls", "_TIMEOUT_S = 20", "_ATTEMPTS = 2", "time.sleep(3)", "daemon=True"))

q(ALARM, "Kde je zoznam príjemcov mailu a kde heslo odosielateľa?",
  "Príjemcovia sú v config/emails.yaml, SMTP prístupové údaje v config/secrets.yaml (nikdy v gite a čítanie je zakázané agentom).",
  "mail/alarm_mail.py, .gitignore",
  lambda: len(load_recipients()) >= 1 and has(".gitignore", "secrets.yaml"))

q(ALARM, "Ako sa vyhodnotia alarmy počas otvoreného testovacieho plánu?",
  "Nové alarmy ani maily nevznikajú (_raise sa vráti hneď), kým je plán otvorený a servisná relácia čerstvá.",
  "alarms/book.py _test_plan_active, _raise",
  lambda: has("iot_core/alarms/book.py", "if self._test_plan_active(conn, now):\n            return"))

q(ALARM, "Kto môže na HMI potvrdiť alarm tlačidlom Ack?",
  "Tlačidlo Ack sa zobrazí len pre nepotvrdený ALARM a len v servisnom režime. Návštevník bez servisu ho nevidí.",
  "static/js/alarms.js, app.py",
  lambda: has("static/js/alarms.js", "showAck && alarm && !row.acked") and has("templates/header.html", 'data-show-ack="{{ 1 if service else 0 }}"')
  and has("app.py", "/api/alarms/ack"))

# --------------------------------------------------
# KAVITÁCIA
# --------------------------------------------------

q(CAV, "Pri akom tlaku a frekvencii vznikne kavitačný alarm?",
  "Keď beží menič na limite 45 Hz a tlak AI2 je pod 750 kPa nepretržite 10 s. Až potom vznikne alarm.",
  "invt_gd20.yaml cavitation",
  lambda: (lambda c: c["min_kpa"] == 750 and c["confirm_s"] == 10 and c["frequency_limit_hz"] == 45 and c["enabled"] is True)(CFG["invt_gd20"]["cavitation"])
  and cav_state(cavitation_run(45.0)[1])["class"] == "ALARM")

q(CAV, "Vznikne alarm už po 9 sekundách pod 750 kPa?",
  "Nie. Treba 10 s (confirm_s).",
  "invt_gd20.yaml cavitation.confirm_s",
  lambda: cav_state(cavitation_run(45.0, wait=9)[1]) is None)

q(CAV, "Započíta sa frekvencia 44,98 Hz ako limit?",
  "Áno, tolerancia 0,02 Hz (krok 0x3000 je 0,01 Hz), takže 44,98 Hz už platí. 44,97 Hz nie.",
  "alarms/book.py _LIMIT_TOLERANCE_HZ",
  lambda: cav_state(cavitation_run(44.98)[1]) is not None and cav_state(cavitation_run(44.97)[1]) is None)

q(CAV, "Vznikne alarm, ak čerpadlo beží pomaly (napr. 40 Hz) s nízkym tlakom?",
  "Nie. Alarm je viazaný na dosiahnutý limit frekvencie; nízky tlak pri nižších otáčkach je normálny rozbeh alebo regulácia.",
  "alarms/book.py _observe_cavitation",
  lambda: cav_state(cavitation_run(40.0)[1]) is None)

q(CAV, "Čo je „odistenie“ (armed) kavitačného dohľadu?",
  "Dohľad sa odistí, až keď tlak raz dosiahol 750 kPa v tomto behu alebo v histórii za posledné 3 h. Pri rozbehu pod prahom preto nevznikne falošný alarm.",
  "alarms/book.py, common.yaml cavitation_arm_lookback_s",
  lambda: CFG["alarms"]["cavitation_arm_lookback_s"] == 10800 and cav_state(cavitation_run(45.0, armed=False)[1]) is None)

q(CAV, "Čo sa stane, keď sa pred reštartom tlak dosiahol v histórii?",
  "Dohľad sa odistí z histórie (gd20_reached_kpa), takže po reštarte masteru ide kavitácia hneď strážiť.",
  "alarms/book.py, SqlRepo.gd20_reached_kpa",
  lambda: (lambda b, r: (setattr(r, "reached", True), cycle(b, r, 5, ai2_kpa=700.0, frequency_actual_hz=45.0),
                         cycle(b, r, 15, ai2_kpa=700.0, frequency_actual_hz=45.0), cav_state(r) is not None)[3])(*new_book()))

q(CAV, "Čo urobí systém pri kavitácii?",
  "Vytvorí zamknutý ALARM CAVITATION s blokovaním chodu, pošle STOP meniču a odošle mail. ACK ho uvoľní.",
  "alarms/book.py _observe_cavitation",
  lambda: (lambda b, r: (lambda s: s["class"] == "ALARM" and int(s["inhibit_run"]) == 1 and s["release_policy"] == "ACK"
                         and r.stops == 1 and len(b.sent) == 1 and b.blocks(None))(cav_state(r)))(*cavitation_run(45.0)))

q(CAV, "Vznikne kavitačný alarm, keď je generátor studený (pod 80 °C)?",
  "Nie. Studený generátor nie je porucha čerpadla: príde STOP a teplotná obnova, bez zamknutého alarmu a bez mailu.",
  "alarms/book.py _observe_cavitation",
  lambda: (lambda b, r: cav_state(r) is None and r.stops >= 1 and b.sent == [])(*cavitation_run(45.0, gen=70.0)))

q(CAV, "Čo sa stane, keď je dohľad kavitácie vypnutý (enabled: false)?",
  "Žiadny alarm nevznikne, nech je tlak aký chce.",
  "invt_gd20.yaml cavitation.enabled",
  lambda: cav_state(cavitation_run(45.0, enabled=False)[1]) is None)

q(CAV, "Čo urobí zastavený menič s kavitačným alarmom?",
  "Podmienka sa vypne (condition_on 0), ale zamknutý alarm ostáva do ACK a chod zostáva blokovaný.",
  "alarms/book.py _observe_cavitation",
  lambda: (lambda b, r: (cycle(b, r, 30, running=False, ai2_kpa=244.0, frequency_actual_hz=0.0),
                         int(cav_state(r)["condition_on"]) == 0 and b.blocks(None))[1])(*cavitation_run(45.0)))

q(CAV, "Kedy sa kavitačný odpočet prerušuje?",
  "Keď tlak vystúpi nad 750 kPa alebo frekvencia klesne pod limit. Potom sa odpočet 10 s začína odznova.",
  "alarms/book.py _observe_cavitation",
  lambda: (lambda b, r: (cycle(b, r, 10, ai2_kpa=760.0, frequency_actual_hz=45.0),
                         cycle(b, r, 15, ai2_kpa=700.0, frequency_actual_hz=45.0),
                         cycle(b, r, 24, ai2_kpa=700.0, frequency_actual_hz=45.0),
                         cav_state(r) is None)[3])(*cavitation_run(45.0, wait=0)))
