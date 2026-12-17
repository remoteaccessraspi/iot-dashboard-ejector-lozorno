from iot_core.devices.ck_3083es_8ch import Ck3083es8chDevice
from iot_core.devices.ck_7082e_8ch import Ck7082e8chDevice, compute_converted
from iot_core.modbus.compat import call_with_fallback
from iot_core.modbus.client import timeout_sec

from .base import CFG, NOW, FakeClient, FakeDb, has, lacks, q, text

BUS = "Zbernica a zariadenia"
TEMP = "Teploty CK-3083ES"
LOOP = "Prúdové slučky CK-7082E"

M = CFG["modbus"]


def _ck3083_poll(registers):

    db = FakeDb()
    device = Ck3083es8chDevice(
        M["slaves"]["CK-3083ES_8CH"], M["registers"]["CK-3083ES_8CH"],
    )
    result = device.execute(FakeClient(registers), db, NOW)
    return result, db.log


def _ck7082_poll(registers, low_ma=3.5):

    db = FakeDb()
    device = Ck7082e8chDevice(
        M["slaves"]["CK-7082E_8CH"], M["registers"]["CK-7082E_8CH"],
        CFG["conversion"], low_ma,
    )
    result = device.execute(FakeClient(registers), db, NOW)
    return result, db.log


def _close(a, b):

    return a is not None and abs(a - b) < 1e-6


def _invalid_marker():

    result, log = _ck3083_poll([215, 55546, 0, 0, 0, 0, 0, 0])
    params = log[0][1]
    return result is True and _close(params[1], 21.5) and params[2] is None and _close(params[3], 0.0)


def _negative_temperature():

    result, log = _ck3083_poll([65436, 0, 0, 0, 0, 0, 0, 0])
    return _close(log[0][1][1], -10.0)


def _short_reply_fails():

    result, log = _ck3083_poll([215, 215])
    return result is False and log == []


def _loop_poll():

    result, log = _ck7082_poll([4000, 4000, 4000, 8000, 12000, 12000, 20000, 3000])
    loop_sql, loop_params = log[0]
    conv_sql, conv_params = log[1]
    p = conv_params
    return (
        result is True
        and "INSERT INTO current_loop" in loop_sql
        and "INSERT INTO conversion_table" in conv_sql
        and _close(loop_params[4], 8.0) and _close(loop_params[8], 3.0)
        and p[1] == 7
        and _close(p[5], 3.125) and _close(p[6], 6.25) and _close(p[7], 750.0)
        and _close(p[8], 220.0) and p[9] is None
        and _close(p[2], 4.0)
    )


def _fallback_tries_keyword_names():

    seen = []

    def reader(**kwargs):
        seen.append(sorted(kwargs))
        if "unit" not in kwargs:
            raise TypeError("no unit")
        return "ok"

    return call_with_fallback(reader, address=2, count=8, unit_id=3) == "ok" \
        and seen[0] == ["address", "count", "device_id"] and seen[1] == ["address", "count", "unit"]


q(BUS, "Aká fyzická zbernica a aké parametre používa master na čítanie zariadení?",
  "Jednu RS485 zbernicu Modbus RTU cez USB prevodník FTDI (port /dev/serial/by-id/usb-FTDI_…), 9600 Bd, bez parity, 1 stop bit.",
  "config/common.yaml, modbus",
  lambda: M["baudrate"] == 9600 and M["parity"] == "N" and M["stopbits"] == 1 and "FTDI" in M["port"])

q(BUS, "Ako často master prejde všetky zariadenia (perióda poll cyklu)?",
  "Raz za 5 sekúnd. Všetky zariadenia v jednom cykle dostanú ten istý časový údaj.",
  "common.yaml modbus.poll_period_s, modbus_master.py",
  lambda: M["poll_period_s"] == 5 and has("iot_core/runners/modbus_master.py", "ts = datetime.now().replace(microsecond=0)"))

q(BUS, "Aký timeout čakania na odpoveď má Modbus klient?",
  "0,55 s. Keď kľúč v YAML chýba, použije sa rovnaká predvolená hodnota 0,55 s.",
  "common.yaml modbus.timeout_sec, modbus/client.py",
  lambda: M["timeout_sec"] == 0.55 and timeout_sec({}) == 0.55 and timeout_sec(None) == 0.55)

q(BUS, "Aké slave ID majú jednotlivé zariadenia na zbernici?",
  "CK-3083ES (teploty) 2, CK-7082E (prúdové slučky) 3, EM2RS-556 (krokový pohon ventilu) 31 a INVT GD20 (menič) 100.",
  "config/common.yaml, devices/*.yaml",
  lambda: M["slaves"] == {"CK-3083ES_8CH": 2, "CK-7082E_8CH": 3}
  and CFG["em2rs_556"]["slave_id"] == 31 and CFG["invt_gd20"]["slave_id"] == 100)

q(BUS, "V akom poradí master zariadenia v cykle obsluhuje?",
  "Najprv teploty CK-3083ES, potom slučky CK-7082E, potom menič INVT GD20 a nakoniec ventil EM2RS-556. Až po všetkých sa spustí vyhodnotenie alarmov.",
  "modbus_master.py, main() a service_cycle()",
  lambda: (lambda s: s.index("ck_3083es,") < s.index("ck_7082e,") < s.index("InvtGd20Device(\n                slave_id")
           < s.index("Em2rs556Device(\n            slave_id") and s.index("book.observe(db_conn, ts)") > s.index("device.execute"))
  (text("iot_core/runners/modbus_master.py")))

q(BUS, "Aká pauza je medzi rámcami na zbernici?",
  "0,03 s medzi zariadeniami aj pred zápismi do menič a ventilu.",
  "modbus_master.py FRAME_DELAY, devices/*.py",
  lambda: has("iot_core/runners/modbus_master.py", "FRAME_DELAY = 0.03", "frame_delay_s=0.03")
  and has("iot_core/devices/invt_gd20.py", "time.sleep(0.03)"))

q(BUS, "Má kľúč modbus.method v YAML nejaký účinok?",
  "Nie. Klient je vždy Modbus RTU, kľúč Python nečíta a v súbore je označený ako neaktívny.",
  "common.yaml, modbus/client.py",
  lambda: has("config/common.yaml", "NEAKTÍVNE: method Python nečíta") and lacks("iot_core/modbus/client.py", '"method"', "cfg['method']"))

q(BUS, "Čo urobí master, keď sériový port pri štarte nie je dostupný?",
  "Opakuje otvorenie portu každých 5 sekúnd, kým sa USB prevodník neobjaví (štart po bootе alebo po opätovnom zapojení).",
  "modbus/client.py wait_for_client",
  lambda: has("iot_core/modbus/client.py", "def wait_for_client(retry_sec=5.0)", "time.sleep(retry_sec)"))

q(BUS, "Čo sa stane, keď niektoré zariadenie pri čítaní vyhodí výnimku?",
  "Zapíše sa ako zlyhanie komunikácie tohto zariadenia a klient sa 3-krát pokúsi o opätovné pripojenie portu.",
  "modbus_master.py reconnect_client, service_cycle",
  lambda: has("iot_core/runners/modbus_master.py", "for attempt in range(3):", "reconnect_client(client)", "note_link(book, db_conn, device, False, ts)"))

q(BUS, "Chyba pri zápise do databázy: počíta sa ako výpadok zbernice?",
  "Nie. Zariadenie vráti DB_WRITE_FAILED a master pri ňom nenahlási zlyhanie komunikácie, takže COMM_LOSS by nepravdivo hlásil poruchu zbernice.",
  "modbus_master.py service_cycle, devices/base_device.py",
  lambda: has("iot_core/runners/modbus_master.py", "if result is DB_WRITE_FAILED:", "COMM_LOSS by klámalo"))

q(BUS, "Čo sa stane s celým cyklom, keď sa nedá obnoviť spojenie s databázou?",
  "Cyklus sa vynechá: zariadenia sa nepýtajú a vyhodnotenie alarmov nebeží. Pri ďalšom cykle sa pripojenie skúša znova.",
  "modbus_master.py service_cycle/reopen_db",
  lambda: has("iot_core/runners/modbus_master.py", "db_conn = reopen_db(db_conn)", "if db_conn is None:\n        return None"))

q(BUS, "Ktoré zariadenie zapisuje tabuľku temperature a ktoré tabuľky current_loop a conversion_table?",
  "CK-3083ES zapisuje temperature (ts, t1–t8). CK-7082E zapisuje current_loop (prúdy i1–i8) a conversion_table (prepočet p1–p8 s odkazom current_loop_id).",
  "devices/ck_3083es_8ch.py, ck_7082e_8ch.py",
  lambda: has("iot_core/devices/ck_3083es_8ch.py", "INSERT INTO temperature")
  and has("iot_core/devices/ck_7082e_8ch.py", "INSERT INTO current_loop", "INSERT INTO conversion_table", "current_loop_id"))

q(BUS, "Prečo je converter vypnutý a kto robí prepočet prúdov na tlak a prietok?",
  "Prepočet robí priamo master (CK-7082E zariadenie v každom cykle). Samostatný converter je vypnutý (features.converter: false), inak by vznikali duplicitné riadky.",
  "common.yaml features, ck_7082e_8ch.py",
  lambda: CFG["features"]["converter"] is False and has("iot_core/devices/ck_7082e_8ch.py", "conversion_table"))

q(BUS, "Čo robí call_with_fallback a prečo existuje?",
  "Volá čítanie registrov s rôznymi názvami parametra adresy zariadenia (device_id, unit, slave, pozične), aby kód fungoval s pymodbus 2.x aj 3.x.",
  "modbus/compat.py", _fallback_tries_keyword_names)

q(TEMP, "Koľko teplotných kanálov má modul CK-3083ES a ako sa volajú?",
  "Osem PT100 kanálov: t1 t_evap_in, t2 t_gen_out, t3 t_gen_in, t4 t_control, t5 t_cond_out, t6 t_cond_in, t7 t_evap_out a t8 (nepoužitý).",
  "ck_3083es_8ch.yaml channels",
  lambda: [CFG["channels"][f"t{i}"]["name"] for i in range(1, 9)]
  == ["t_evap_in", "t_gen_out", "t_gen_in", "t_control", "t_cond_out", "t_cond_in", "t_evap_out", "t8"])

q(TEMP, "Ktorý teplotný kanál nie je pripojený a ako sa na HMI skryje?",
  "t8. Má zobrazovaný názov NA a riadok s názvom NA HMI nezobrazí.",
  "ck_3083es_8ch.yaml t8, app.py _hmi_label/_name_is_na",
  lambda: CFG["channels"]["t8"]["label"] == "NA" and has("app.py", "def _name_is_na"))

q(TEMP, "Aké registre a mierku používa čítanie teplôt?",
  "Čítanie holding registrov od adresy 2, 8 registrov, so znamienkom, mierka 0,1 °C na jednotku.",
  "ck_3083es_8ch.yaml modbus.registers",
  lambda: M["registers"]["CK-3083ES_8CH"] == {"function": "holding_registers", "address": 2, "count": 8, "scale": 0.1, "signed": True})

q(TEMP, "Ako sa v databáze zobrazí kanál, ktorý modul hlási hodnotou −999?",
  "Ako NULL (nepoužiteľná hodnota). Hodnota −999 sa do štatistík ani do grafu nepočíta.",
  "ck_3083es_8ch.py, app.py _valid_temperature",
  _invalid_marker)

q(TEMP, "Prečíta sa správne záporná teplota?",
  "Áno. Registre sú so znamienkom (signed), takže raw 65436 znamená −10,0 °C.",
  "ck_3083es_8ch.py", _negative_temperature)

q(TEMP, "Čo urobí zariadenie, keď modul vráti iný počet registrov, než sa čakalo?",
  "Čítanie sa pokladá za zlyhanie: nič sa nezapíše do databázy a zariadenie vráti False (počíta sa do výpadku komunikácie).",
  "ck_3083es_8ch.py", _short_reply_fails)

q(TEMP, "Ako sa volá karta s teplotami a odkiaľ sa berie jej názov?",
  "Predvolene Temp. Názov je alias ck_3083es_8ch.alias v YAML a Setup-Agent ho vie premenovať (najviac 24 znakov).",
  "ck_3083es_8ch.yaml alias, app.py card_alias",
  lambda: CFG["ck_3083es_8ch"]["alias"] == "Temp" and has("app.py", "def card_alias") and "card.ck_3083es_8ch" in __import__("iot_core.setup.keys", fromlist=["KEYS"]).KEYS)

q(TEMP, "Na ktoré kanály teplôt sa viažu štartovacie a stop hranice?",
  "Na t1 t_evap_in (ready_min 18), t3 t_gen_in (ready_min 80) a t6 t_cond_in (ready_max 28, ready_max_stable 30). Kanály t2, t4, t5 a t7 hranice nemajú.",
  "ck_3083es_8ch.yaml channels",
  lambda: (lambda c: c["t1"]["ready_min"] == 18 and c["t3"]["ready_min"] == 80 and c["t6"]["ready_max"] == 28
           and c["t6"]["ready_max_stable"] == 30
           and all(not any(k.startswith("ready_") for k in c[t]) for t in ("t2", "t4", "t5", "t7", "t8")))
  (CFG["channels"]))

q(TEMP, "Aké hysterézie majú teplotné kanály?",
  "t_evap_in, t_gen_in aj t_cond_in majú ready_hyst 1 °C.",
  "ck_3083es_8ch.yaml channels",
  lambda: all(CFG["channels"][t]["ready_hyst"] == 1 for t in ("t1", "t3", "t6")))

q(TEMP, "Ako sú teploty zoskupené na karte Temp?",
  "Evaporator: t_evap_in, t_evap_out, t_control. Generator: t_gen_in, t_gen_out. Condenser: t_cond_in, t_cond_out.",
  "static/js/main.js TEMP_GROUPS",
  lambda: has("static/js/main.js", '["Evaporator", ["t_evap_in", "t_evap_out", "t_control"]]',
              '["Generator", ["t_gen_in", "t_gen_out"]]', '["Condenser", ["t_cond_in", "t_cond_out"]]'))

q(TEMP, "Aká je jednotka teplotných kanálov?",
  "Stupne Celzia (°C) pre všetkých osem kanálov okrem nepoužitého t8, ktorý jednotku nemá.",
  "ck_3083es_8ch.yaml",
  lambda: all(CFG["channels"][f"t{i}"]["unit"] == "°C" for i in range(1, 8)) and CFG["channels"]["t8"]["unit"] == "")

q(LOOP, "Aké prúdové vstupy modul CK-7082E sníma a čo znamenajú?",
  "i4 condenser_flow, i5 evaporator_flow (prietoky), i6 p_gen_prim, i7 p_evap_prim a i8 p_cond_prim (tlaky). i1 až i3 sú nepoužité.",
  "ck_7082e_8ch.yaml channels",
  lambda: [CFG["channels"][f"i{i}"]["name"] for i in range(1, 9)]
  == ["i1", "i2", "i3", "condenser_flow", "evaporator_flow", "p_gen_prim", "p_evap_prim", "p_cond_prim"])

q(LOOP, "Podľa akého vzorca sa prúd 4–20 mA prepočíta na tlak alebo prietok?",
  "p = a + (i − 4) · (b − a) / 16, kde a je hodnota pri 4 mA a b hodnota pri 20 mA. Napríklad 12 mA pri rozsahu 0–1500 kPa je 750 kPa.",
  "ck_7082e_8ch.yaml conversion, ck_7082e_8ch.py compute_converted",
  lambda: _close(compute_converted(12.0, 0, 1500), 750.0) and _close(compute_converted(8.0, 0, 12.5), 3.125))

q(LOOP, "Aké rozsahy majú prepočítané kanály?",
  "p4 a p5 (prietoky) 0–12,5 l/s, p6 p_gen_prim 0–1500 kPa, p7 p_evap_prim 0–220 kPa, p8 p_cond_prim 0–400 kPa.",
  "ck_7082e_8ch.yaml conversion.channels",
  lambda: (lambda c: [(c[p]["a"], c[p]["b"]) for p in ("p4", "p5", "p6", "p7", "p8")]
           == [(0, 12.5), (0, 12.5), (0, 1500.0), (0, 220.0), (0, 400.0)])(CFG["conversion"]["channels"]))

q(LOOP, "Čo sa vypočíta, keď je prúd pod 3,5 mA?",
  "Nič, výsledok je prázdny (NULL). Pod alarms.loop_low_ma sa kanál pokladá za odpojený alebo chybný, nie za fyzikálnu hodnotu.",
  "ck_7082e_8ch.py compute_converted",
  lambda: compute_converted(3.49, 0, 1500) is None and compute_converted(None, 0, 1500) is None)

q(LOOP, "Čo sa vypočíta pri prúde medzi 3,5 a 4 mA?",
  "Prúd sa zarovná na 4 mA, takže výsledok je dolná hodnota rozsahu (a). Pri 3,8 mA na kanáli 0–1500 kPa je to 0 kPa.",
  "ck_7082e_8ch.py compute_converted",
  lambda: _close(compute_converted(3.8, 0, 1500), 0.0) and _close(compute_converted(3.5, 0, 1500), 0.0))

q(LOOP, "Čo sa vypočíta pri prúde nad 20 mA?",
  "Prúd sa zarovná na 20 mA a výsledok je horná hodnota rozsahu (b). Pri 20,5 mA na kanáli 0–400 kPa je to 400 kPa.",
  "ck_7082e_8ch.py compute_converted",
  lambda: _close(compute_converted(20.5, 0, 400), 400.0) and _close(compute_converted(25.0, 0, 12.5), 12.5))

q(LOOP, "Ako sa prepočítajú nepoužité kanály p1 až p3?",
  "Majú zástupný rozsah a=4, b=20, takže len prepíšu mA na seba samé. Pri zapojení snímača treba nastaviť skutočný rozsah.",
  "ck_7082e_8ch.yaml conversion.channels p1–p3",
  lambda: all((CFG["conversion"]["channels"][p]["a"], CFG["conversion"]["channels"][p]["b"]) == (4.0, 20.0) for p in ("p1", "p2", "p3")))

q(LOOP, "Aké registre a mierku používa čítanie prúdových slučiek?",
  "Holding registre od adresy 96, 8 kusov, so znamienkom, mierka 0,001 (raw 12000 je 12,0 mA).",
  "ck_7082e_8ch.yaml modbus.registers",
  lambda: M["registers"]["CK-7082E_8CH"] == {"function": "holding_registers", "address": 96, "count": 8, "scale": 0.001, "signed": True})

q(LOOP, "Čo presne zapíše jedno čítanie slučiek do databázy?",
  "Najprv riadok prúdov i1–i8 do current_loop, potom riadok prepočtov p1–p8 do conversion_table s odkazom na id riadka prúdov. Nepripojené alebo príliš nízke kanály majú v p NULL.",
  "ck_7082e_8ch.py", _loop_poll)

q(LOOP, "Ktoré prúdové kanály sú pod dohľadom alarmu rozsahu?",
  "i6, i7 a i8 (p_gen_prim, p_evap_prim, p_cond_prim), podľa alarms.loop_channels. Prietoky i4 a i5 sa nekontrolujú.",
  "common.yaml alarms.loop_channels",
  lambda: CFG["alarms"]["loop_channels"] == [6, 7, 8])

q(LOOP, "Aké hranice prúdu spúšťajú alarm slučky?",
  "Pod 3,5 mA alebo nad 21,0 mA. Presne 3,5 aj presne 21,0 mA ešte sú v poriadku.",
  "common.yaml alarms, alarms/book.py",
  lambda: CFG["alarms"]["loop_low_ma"] == 3.5 and CFG["alarms"]["loop_high_ma"] == 21.0
  and has("iot_core/alarms/book.py", "outside = float(ma) < self.loop_low or float(ma) > self.loop_high"))

q(LOOP, "Ako stará môže byť vzorka slučiek, aby ju alarm ešte vyhodnotil?",
  "Najviac 10 sekúnd (alarms.loop_max_age_s). Staršiu vzorku vyhodnotenie ignoruje.",
  "common.yaml alarms.loop_max_age_s, alarms/book.py",
  lambda: CFG["alarms"]["loop_max_age_s"] == 10 and has("iot_core/alarms/book.py", "age > self.loop_max_age_s"))

q(LOOP, "Je prepočet slučky pod 3,5 mA závislý od nastavenia alarmu?",
  "Áno. Prah 3,5 mA je ten istý kľúč alarms.loop_low_ma. Master ho posiela zariadeniu, takže pod ním nepočíta tlak ani prietok na žiadnom z kanálov p1–p8.",
  "common.yaml komentár, modbus_master.py",
  lambda: has("iot_core/runners/modbus_master.py", 'low_ma=float((cfg.get("alarms") or {}).get("loop_low_ma", 3.5))')
  and _ck7082_poll([4000, 4000, 4000, 3000, 3000, 3000, 3000, 3000])[1][1][1][5] is None)
