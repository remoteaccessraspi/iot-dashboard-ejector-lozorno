import tempfile
from pathlib import Path

from iot_core.runners import archive_sync
from iot_core.setup import agent as setup_agent
from iot_core.setup import actions, code_lookup, keys, yaml_edit
from iot_core.manual_info import agent as manual_agent
from iot_core.billing import costs
from iot_core import hostinfo

from .base import CFG, has, q, text

AG = "Agenti Setup a Assistant"
PL = "Databáza, archív a služby"
CF = "Konfigurácia"

CURRENT = keys.read_values()


def _check(*changes):

    return keys.check([{"key": k, "new": v} for k, v in changes], CURRENT)


def _err(*changes):

    return _check(*changes)[1]


def _ok(*changes):

    return _check(*changes)[0]


def _confirm(*changes):

    return _check(*changes)[2]


def _usage_after(module, calls):

    with tempfile.TemporaryDirectory() as folder:
        opts = {"daily_limit": 2}
        outcome = []

        for _ in range(calls):
            try:
                module._reserve(folder, opts)
                outcome.append("ok")
            except module.AgentError:
                outcome.append("limit")

        return outcome


# --------------------------------------------------
# AGENTI
# --------------------------------------------------

q(AG, "Aký model a limity majú agenti Setup a Assistant?",
  "Model gpt-4.1-mini, timeout 30 s, najviac 800 výstupných tokenov, 100 otázok za deň a čítanie kódu v troch krokoch.",
  "config/common.yaml setup_agent, manual_info_agent",
  lambda: all((CFG[name]["model"], CFG[name]["timeout_s"], CFG[name]["max_output_tokens"], CFG[name]["daily_limit"],
               CFG[name]["code_lookup"], CFG[name]["code_lookup_steps"]) == ("gpt-4.1-mini", 30, 800, 100, True, 3)
              for name in ("setup_agent", "manual_info_agent")))

q(AG, "Ako sa počítajú denné otázky a kde sa ukladajú?",
  "Samostatne pre Setup (var/setup-usage.json) a Assistant (var/manual-info-usage.json). Po vyčerpaní limitu agent odmietne ďalšie otázky.",
  "setup/agent.py, manual_info/agent.py _reserve",
  lambda: _usage_after(setup_agent, 3) == ["ok", "ok", "limit"] and _usage_after(manual_agent, 3) == ["ok", "ok", "limit"]
  and has("iot_core/setup/agent.py", "setup-usage.json") and has("iot_core/manual_info/agent.py", "manual-info-usage.json"))

q(AG, "Aké najväčšie dĺžky vstupu a histórie agenti prijmú?",
  "Otázka najviac 1000 znakov a história najviac 20 správ; platí pre oboch agentov.",
  "setup/agent.py, manual_info/agent.py",
  lambda: (setup_agent.MAX_TEXT, setup_agent.MAX_HISTORY, manual_agent.MAX_TEXT, manual_agent.MAX_HISTORY) == (1000, 20, 1000, 20))

q(AG, "Koľko krokov čítania kódu smie agent urobiť naraz?",
  "Podľa code_lookup_steps, najviac 5 (min(steps, 5)); pri vypnutom čítaní nula, pri zápornom nula, pri neplatnom texte 3.",
  "setup/agent.py _lookup_steps",
  lambda: setup_agent._lookup_steps({"code_lookup": True, "code_lookup_steps": 9}) == 5
  and setup_agent._lookup_steps({"code_lookup": False}) == 0 and setup_agent._lookup_steps({"code_lookup": True, "code_lookup_steps": -2}) == 0
  and setup_agent._lookup_steps({"code_lookup": True, "code_lookup_steps": "x"}) == 3
  and setup_agent._lookup_steps({"code_lookup": True, "code_lookup_steps": 3}) == 3)

q(AG, "Aké nástroje na čítanie kódu má agent?",
  "Dva: search_code (hľadá doslovný text) a read_file (výrez súboru okolo riadku).",
  "setup/code_lookup.py TOOLS",
  lambda: [tool["function"]["name"] for tool in code_lookup.TOOLS] == ["search_code", "read_file"])

q(AG, "Môže agent prečítať secrets.yaml?",
  "Nie. Súbory secrets.yaml a .env sú zakázané; nástroj odpovie „Tento súbor sa čítať nesmie.“",
  "setup/code_lookup.py _DENY",
  lambda: code_lookup.run("read_file", {"path": "config/secrets.yaml"}) == "Tento súbor sa čítať nesmie."
  and code_lookup._DENY == {"secrets.yaml", ".env"})

q(AG, "Ktoré adresáre a prípony agent smie čítať?",
  "iot_core, tests, config/devices, docs/agent, static/js a templates, plus config/common.yaml a LaTeX opis. Prípony .py .yaml .yml .md .tex .js .html.",
  "setup/code_lookup.py",
  lambda: code_lookup._DIRS == ("iot_core", "tests", "config/devices", "docs/agent", "static/js", "templates")
  and code_lookup._SUFFIXES == {".py", ".yaml", ".yml", ".md", ".tex", ".js", ".html"}
  and "config/common.yaml" in code_lookup._FILES)

q(AG, "Aké limity má jedno čítanie kódu?",
  "Najviac 12 zhôd, riadok do 180 znakov, výrez 80 riadkov (40 pred zadaným) a odpoveď najviac 6000 znakov.",
  "setup/code_lookup.py",
  lambda: (code_lookup.MAX_MATCHES, code_lookup.MAX_LINE, code_lookup.READ_LINES, code_lookup.READ_BEFORE, code_lookup.MAX_CHARS)
  == (12, 180, 80, 40, 6000))

q(AG, "Čo uvidí agent z adries registrov a komunikačných parametrov?",
  "Hexadecimálne adresy, slave ID, baud, paritu a stop bity sa v odpovediach nahrádzajú, aby sa neukázali v texte.",
  "setup/code_lookup.py _HEX, _MODBUS",
  lambda: code_lookup._HEX.search("addr 0x2000") is not None and code_lookup._MODBUS.match("  slave_id: 100") is not None
  and code_lookup._MODBUS.match("  baudrate: 9600") is not None and code_lookup._SECRET.search("password: abc") is not None)

q(AG, "Čo je Setup-Agent a čo smie meniť?",
  "Agent, ktorý navrhne zmenu vybraných kľúčov; zápis sa vykoná až po potvrdení a vie ho vrátiť (Revert). Môže meniť len kľúče zo zoznamu KEYS.",
  "setup/keys.py KEYS, setup/yaml_edit.py",
  lambda: "Setup does not change key 'modbus.baudrate'." in _err(("modbus.baudrate", 19200))
  and "Setup does not change key 'pid.kp'." in _err(("pid.kp", 2)))

q(AG, "Koľko nastaviteľných kľúčov Setup pozná?",
  "56: 32 základných (časy, teploty, kavitácia, alarmy, ventil, príjemcovia, názvy kariet, ručný prietok generátora) a 24 popisov kanálov t1–t8, i1–i8, p1–p8.",
  "setup/keys.py",
  lambda: len(keys.KEYS) == 56 and len([k for k in keys.KEYS if k.endswith(".label")]) == 24 and len(keys.CARD_KEYS) == 4)

q(AG, "Ktoré kľúče po zmene nevyžadujú reštart služieb?",
  "Príjemcovia mailov (emails.yaml) a ručný prietok generátora thermal.generator_flow_ls (informatívny odhad výkonu; súbor sa číta znova). Všetky ostatné kľúče po zápise vyžadujú reštart.",
  "setup/keys.py Key.restart, Key.live",
  lambda: [k for k, item in keys.KEYS.items() if not item.restart] == ["thermal.generator_flow_ls", "recipients"])

q(AG, "V akom poradí sa služby reštartujú po zmene?",
  "Najprv iot-master, potom iot-db-archive a nakoniec iot-dashboard, ktorý sa reštartuje vo vlákne po 1 s, aby stihol odpovedať.",
  "setup/services.py",
  lambda: all(has("iot_core/setup/services.py", name) for name in ("iot-master", "iot-db-archive", "iot-dashboard")))

q(AG, "Ako ďaleko smie Setup zmeniť dobu štartu (start.hold_s)?",
  "Rozumný rozsah 30 až 600 s (mimo neho treba potvrdenie), tvrdý rozsah 5 až 3600 s (mimo neho zamietnutie).",
  "setup/keys.py",
  lambda: keys.KEYS["start.hold_s"].soft == (30, 600) and keys.KEYS["start.hold_s"].hard == (5, 3600)
  and _confirm(("start.hold_s", 20)) == ["start.hold_s"] and "start.hold_s: 4 is outside 5 to 3600." in _err(("start.hold_s", 4)))

q(AG, "Prečo Setup odmietne zadať stop_hold_s dlhší ako hold_s?",
  "Relácia: stop_hold_s musí byť kratší ako hold_s, inak by sa stroj zastavoval pomalšie, než sa spúšťa.",
  "setup/keys.py _relations",
  lambda: "start.stop_hold_s must be shorter than start.hold_s." in _err(("start.stop_hold_s", 130)))

q(AG, "Čo hovorí relácia pre ready_max_stable?",
  "Musí byť vyššia ako ready_max kondenzátora (teraz 28 °C), inak by stabilný režim nič nepovolil.",
  "setup/keys.py _relations",
  lambda: "channels.t6.ready_max_stable must be above channels.t6.ready_max." in _err(("channels.t6.ready_max_stable", 27)))

q(AG, "Aký vzťah musia mať hranice prúdu slučky?",
  "loop_low_ma musí byť pod loop_high_ma; navyše loop_low v rozsahu 0–4 mA a loop_high v rozsahu 15–25 mA.",
  "setup/keys.py",
  lambda: keys.KEYS["alarms.loop_low_ma"].hard == (0, 4) and keys.KEYS["alarms.loop_high_ma"].hard == (15, 25)
  and "alarms.loop_low_ma: 5.0 is outside 0 to 4." in _err(("alarms.loop_low_ma", 5)))

q(AG, "Čo sa stane, keď agent navrhne hodnotu, ktorú systém už má?",
  "Zamietne sa s hláškou, že hodnota už platí; nič sa nezapíše.",
  "setup/keys.py check",
  lambda: "start.hold_s: value is already 120." in _err(("start.hold_s", 120)))

q(AG, "Aké pravidlá platia pre názvy kariet?",
  "Najviac 24 znakov, nesmie byť prázdny ani NA, nesmie obsahovať #, ani riadiaci znak; dve karty nemôžu mať rovnaké meno.",
  "setup/keys.py normalize, _relations",
  lambda: keys.CARD_NAME_MAX == 24 and _err(("card.invt_gd20", "x" * 25)) and _err(("card.invt_gd20", "NA"))
  and _err(("card.invt_gd20", "a#b")) and _err(("card.invt_gd20", "Temp"))
  and "Two cards must not have the same name." in _err(("card.invt_gd20", "Temp")))

q(AG, "Čo sa stane s popiskom kanála zadaným ako „na“?",
  "Uloží sa ako NA a kanál sa skryje. Pri kanáloch na jednej karte sa NA do kontroly duplicít nepočíta.",
  "setup/keys.py normalize",
  lambda: keys.normalize(keys.KEYS["channels.t1.label"], "na") == "NA" and keys.normalize(keys.KEYS["channels.t1.label"], " Water  in ") == "Water in")

q(AG, "Koľko príjemcov mailu je povolených a čo sa s nimi stane?",
  "Najviac 20 platných adries, duplicity sa zlúčia, prázdny zoznam sa odmietne.",
  "setup/keys.py normalize",
  lambda: keys.normalize(keys.KEYS["recipients"], ["a@b.sk", "a@b.sk", "c@d.sk"]) == ["a@b.sk", "c@d.sk"]
  and _raises_invalid(lambda: keys.normalize(keys.KEYS["recipients"], [])) and _raises_invalid(lambda: keys.normalize(keys.KEYS["recipients"], ["zle"]))
  and _raises_invalid(lambda: keys.normalize(keys.KEYS["recipients"], [f"u{i}@x.sk" for i in range(21)])))


def _raises_invalid(call):

    try:
        call()
    except keys.InvalidValue:
        return True

    return False


q(AG, "Čo vypíše Setup po zmene teplotných hrán?",
  "Prepočítané hrany: generátor štart od 81 °C a stop pod 79 °C; kondenzátor štart pod 27, stop nad 29, so stabilným INVT nad 31; výparník stop pod 17, obnova nad 19.",
  "setup/keys.py edges",
  lambda: keys.edges(CURRENT, ["channels.t3.ready_min", "channels.t6.ready_max", "channels.t1.ready_min"]) == [
      "Generator t_gen_in: start from 81 °C, stop below 79 °C.",
      "Condenser t_cond_in: start below 27 °C, stop above 29 °C, with stable INVT stop above 31 °C.",
      "Evaporator t_evap_in: stop below 17 °C, recovery above 19 °C."])

q(AG, "Koľko záloh konfigurácie sa drží a kam sa píše zmena?",
  "50 záloh (BACKUP_KEEP) v var/setup-backup/ a každá zmena do var/setup-changes.jsonl.",
  "setup/yaml_edit.py",
  lambda: yaml_edit.BACKUP_KEEP == 50 and has("iot_core/setup/yaml_edit.py", "setup-backup", "setup-changes.jsonl"))

q(AG, "Zmení úprava YAML okolité komentáre a formát súboru?",
  "Nie. Editor mení len hodnotu na riadku a zachová komentáre, odsadenie a štýl (napr. inline zoznamy).",
  "setup/yaml_edit.py set_value",
  lambda: yaml_edit.edit_text("a:\n  b: 1  # note\n  c: 2\n", ("a", "b"), 5) == "a:\n  b: 5  # note\n  c: 2\n")

q(AG, "Čo odpovie Assistant a v čom sa líši od Setup-Agenta?",
  "Je to poradňa pre obsluhu: vysvetľuje systém, no nenavrhuje a nezapisuje zmeny parametrov. Má vlastný limit a vlastný súbor využitia.",
  "config/common.yaml, manual_info/agent.py",
  lambda: has("config/common.yaml", "Len poradňa pre obsluhu, bez zápisu parametrov.") and manual_agent.MANUAL_PATH.name == "manual_info.md"
  and setup_agent.MANUAL_PATH.name == "pravidla.md")

q(AG, "Dá sa cez Setup vynulovať RUN HOURS, napríklad po výmene čerpadla?",
  "Áno, vetou „Vynuluj run hours“. Nie je to kľúč v YAML, ale akcia: počítadlo run_seconds v invt_gd20_state sa nastaví na 0 v RAM databáze aj na karte SD. Ide len pri stojacom meniči a chce dvakrát Accept. Stará hodnota ostane v zozname zmien a Revert ju pripočíta späť (len raz). Reštart netreba.",
  "setup/actions.py, app.py setup_action",
  lambda: actions.intent("Vynuluj run hours, vymenili sme čerpadlo") == "reset" and actions.intent("Ako vynulujem run hours?") == "how"
  and actions.ACTIONS == ("run_hours_reset", "run_hours_restore")
  and not any("run_hours" in key for key in keys.KEYS)
  and actions.reset_proposal(7200)["actions"][0]["old"] == 2.0 and actions.reset_proposal(7200)["actions"][0]["new"] == 0.0
  and has("app.py", "RUN HOURS can be changed only while the drive is stopped", "The action needs a second confirmation.",
          "This reset was already undone.")
  and has("iot_core/setup/actions.py", "updated_ts = updated_ts", "mirror_archive"))

# --------------------------------------------------
# DATABÁZA, ARCHÍV, SLUŽBY
# --------------------------------------------------

q(PL, "Na akých portoch bežia databázy?",
  "RAM databáza (rýchla, horúca) na 3307 a archív na SD karte na 3306, obe na 127.0.0.1, schéma ejector.",
  "config/common.yaml database*",
  lambda: (CFG["database"]["port"], CFG["database_hot"]["port"], CFG["database_archive"]["port"]) == (3307, 3307, 3306)
  and CFG["database"]["name"] == "ejector" and CFG["database_archive"]["host"] == "127.0.0.1")

q(PL, "Ako často sa synchronizuje RAM s archívom a koľko sa drží?",
  "Každých 200 s po dávkach do 5000 riadkov. V RAM 24 h, v archíve 90 dní; staršie riadky archívu sa mažú.",
  "common.yaml archive_sync",
  lambda: all(CFG["archive_sync"][k] == v for k, v in dict(
      interval_s=200, batch_rows=5000, sync_state=True, hot_retention_hours=24, archive_retention_days=90, purge_archive=True).items()))

q(PL, "Ktoré tabuľky sa kopírujú ako história a ktoré ako stav?",
  "História: temperature, current_loop, conversion_table, invt_gd20, em2rs_556, control, alarm_event. Stav: control_state, invt_gd20_state, em2rs_556_state, alarm_state, device_link.",
  "runners/archive_sync.py",
  lambda: archive_sync.HISTORY_TABLES == ("temperature", "current_loop", "conversion_table", "invt_gd20", "em2rs_556", "control", "alarm_event")
  and archive_sync.STATE_TABLES == ("control_state", "invt_gd20_state", "em2rs_556_state", "alarm_state", "device_link"))

q(PL, "Prečo sa alarm_state na karte nahrádza celý?",
  "Zatvorený alarm z RAM zmizne; keby sa len pridával, po obnove RAM zo SD by sa vrátil a znova zablokoval RUN. Preto je to snapshotová tabuľka.",
  "runners/archive_sync.py SNAPSHOT_TABLES",
  lambda: archive_sync.SNAPSHOT_TABLES == ("alarm_state",))

q(PL, "Aké systémové služby tvoria produkt a kto ich reštartuje?",
  "iot-master, iot-dashboard, iot-db-archive, iot-db-warm, iot-kiosk-watchdog a mariadb-hot; iot-converter je vypnutý. Dashboard a master majú Restart=always s 5 s odstupom.",
  "systemd/*.service",
  lambda: all((Path("systemd") / f"{name}.service").exists() or (Path(__file__).resolve().parents[2] / "systemd" / f"{name}.service").exists()
              for name in ("iot-master", "iot-dashboard", "iot-db-archive", "iot-db-warm", "iot-kiosk-watchdog", "mariadb-hot", "iot-converter"))
  and has("systemd/iot-master.service", "Restart=always", "RestartSec=5") and has("systemd/iot-dashboard.service", "Restart=always", "RestartSec=5")
  and CFG["features"]["converter"] is False)

q(PL, "Od čoho závisí štart dashboardu a mastera?",
  "Od RAM databázy mariadb-hot a od jej obnovy iot-db-warm; bez nich sa nespustia.",
  "systemd/iot-dashboard.service, iot-master.service",
  lambda: has("systemd/iot-dashboard.service", "Requires=mariadb-hot.service iot-db-warm.service")
  and has("systemd/iot-master.service", "After=network.target mariadb-hot.service iot-db-warm.service"))

q(PL, "Čo robí iot-kiosk-watchdog?",
  "Každých 30 s kontroluje dashboard (HTTP), Modbus master a kiosk Chromium; najprv reštartuje len to, čo nebeží (3 zlyhania HTTP, 2 zlyhania kiosku). Reštart celého počítača je posledný krok: najviac 2 reštarty s 15 min odstupom. Po štarte má 120 s odklad.",
  "kiosk_watchdog.sh, systemd/iot-kiosk-watchdog.service",
  lambda: has("kiosk_watchdog.sh", "GRACE_SEC=120", "CHECK_SEC=30", "HTTP_FAILS_BEFORE_RESTART=3", "KIOSK_FAILS_BEFORE_RELAUNCH=2",
              "MAX_REBOOTS=2", "REBOOT_COOLDOWN_SEC=900") and has("systemd/iot-kiosk-watchdog.service", "Restart=always"))

q(PL, "Kde sa berú prihlasovacie údaje databázy?",
  "Z prostredia (EJECTOR_DB_*), potom z config/secrets.yaml, až naposledy zo settings; nie sú vo verzovanom YAML.",
  "core/config.py",
  lambda: has("iot_core/core/config.py", "EJECTOR_DB_USER", "EJECTOR_DB_PASSWORD", "Prednosť má prostredie, potom secrets.yaml"))

q(PL, "Ako sa zloží konfigurácia z viacerých súborov?",
  "settings.yaml obsahuje len zoznam include (common.yaml a štyri súbory zariadení); súbory sa zlúčia a rovnaký kľúč s odlišnou hodnotou vyvolá chybu „Konflikt nastavenia“. Výsledok sa načíta raz za proces.",
  "core/config.py load_settings, config/settings.yaml",
  lambda: [Path(item).name for item in __import__("yaml").safe_load(text("config/settings.yaml"))["include"]]
  == ["common.yaml", "ck_3083es_8ch.yaml", "ck_7082e_8ch.yaml", "invt_gd20.yaml", "em2rs_556.yaml"]
  and _conflict_raises())


def _conflict_raises():

    from iot_core.core import config

    try:
        config._merge({"a": 1}, {"a": 2}, "test")
    except RuntimeError as error:
        return "Konflikt nastavenia" in str(error)

    return False

q(PL, "Ako sa počítajú náklady OpenAI?",
  "Modul billing číta organizačné náklady po 31-dňových oknách, do 20 strán, 4 pokusy; mena USD, sledovanie od 2026-11-01, kontrola každých 600 s.",
  "billing/costs.py, common.yaml openai_billing",
  lambda: (costs.WINDOW_DAYS, costs.PAGE_CAP, costs.ATTEMPTS) == (31, 20, 4)
  and CFG["openai_billing"]["currency"] == "USD" and CFG["openai_billing"]["tracking_start_utc"] == "2026-11-01T00:00:00Z"
  and CFG["openai_billing"]["poll_interval_seconds"] == 600)

q(PL, "Odkiaľ berie billing kľúč a smie sa uložiť do common.yaml?",
  "Admin kľúč patrí do OPENAI_ADMIN_KEY alebo secrets.yaml (openai.admin_key); do common.yaml nepatrí.",
  "core/config.py, common.yaml",
  lambda: has("iot_core/core/config.py", "OPENAI_ADMIN_KEY") and has("config/common.yaml", "Admin key sem nepatrí"))

q(PL, "Ako často sa obnovujú informácie o hostiteľovi (Raspberry, Tailscale)?",
  "Každých 15 minút; po štarte sa 120 s po boote skúša znova každých 20 s. Súbor var/info.yaml a súbor secrets.yaml sa v ňom nevypisuje.",
  "hostinfo.py",
  lambda: hostinfo.POLL_S == 900 and hostinfo.BOOT_WINDOW_S == 120 and hostinfo.BOOT_RETRY_S == 20 and hostinfo.INFO == "var/info.yaml"
  and hostinfo._SKIP == {"secrets.yaml"})

q(PL, "Čo je secrets.yaml.example?",
  "Vzor tajného súboru bez hesiel: hmi (service_password, session_secret), database, smtp a openai. Skutočný secrets.yaml nie je v gite.",
  "config/secrets.yaml.example, .gitignore",
  lambda: all(word in text("config/secrets.yaml.example") for word in ("smtp", "openai", "hmi", "service_password", "session_secret"))
  and has(".gitignore", "secrets.yaml"))

q(PL, "Aké tabuľky vytvára schéma databázy?",
  "control, control_state, conversion_table, current_loop, fault_log, system, system_info, temperature, device_link, alarm_state, alarm_event, em2rs_556 (+_state) a invt_gd20 (+_state).",
  "sql/ schéma a migrácie",
  lambda: _schema_has(("control", "control_state", "conversion_table", "current_loop", "fault_log", "system_info", "temperature",
                       "device_link", "alarm_state", "alarm_event", "em2rs_556", "em2rs_556_state", "invt_gd20", "invt_gd20_state")))


def _schema_has(names):

    root = Path(__file__).resolve().parents[2]
    body = "\n".join(
        path.read_text(encoding="utf-8", errors="ignore").lower()
        for path in list((root / "sql").rglob("*.sql")) + list((root / "db").rglob("*.sql"))
        if path.is_file()
    ) if (root / "sql").exists() or (root / "db").exists() else ""

    if not body:
        body = "\n".join(p.read_text(encoding="utf-8", errors="ignore").lower() for p in root.rglob("*.sql") if ".venv" not in str(p))

    return all(name in body for name in names)


# --------------------------------------------------
# KONFIGURÁCIA
# --------------------------------------------------

q(CF, "Ktoré funkcie systému sa dajú zapnúť alebo vypnúť v YAML?",
  "Converter (vypnutý), AI agenti Setup a Assistant (enabled), kavitačný dohľad (cavitation.enabled), setup meniča (setup.enabled), p7 trim (p7_trim.enabled), billing a externý stop meniča.",
  "common.yaml, devices/*.yaml",
  lambda: CFG["features"]["converter"] is False and CFG["setup_agent"]["enabled"] and CFG["manual_info_agent"]["enabled"]
  and CFG["invt_gd20"]["cavitation"]["enabled"] and CFG["invt_gd20"]["setup"]["enabled"]
  and CFG["em2rs_556"]["valve"]["p7_trim"]["enabled"] and CFG["openai_billing"]["enabled"] and CFG["invt_gd20"]["external_stop"]["enabled"])

q(CF, "Ktoré kľúče sú v YAML označené ako neaktívne?",
  "modbus.method, pressure.feedback_input, pid_defaults, commands.pid_feedback_command, monitoring.ai1 a celý blok valve.pressure_interlock (plán poistky). Python ich nečíta, zmena nemá účinok.",
  "komentáre NEAKTÍVNE v config",
  lambda: all(text(path).count("NEAKTÍVNE") >= n for path, n in (
      ("config/common.yaml", 1), ("config/devices/invt_gd20.yaml", 4), ("config/devices/em2rs_556.yaml", 1)))
  and has("config/devices/em2rs_556.yaml", "NEAKTÍVNE: celý pressure_interlock Python zatiaľ nečíta"))

q(CF, "Čo sa nedá meniť cez Setup-Agenta?",
  "Modbus parametre, PID konštanty P09.xx, slave ID, periódu poll cyklu, tajomstvá a ľubovoľný kľúč mimo zoznamu KEYS.",
  "setup/keys.py KEYS",
  lambda: not any(key.startswith(("modbus", "pid", "slave", "poll")) for key in keys.KEYS))

q(CF, "Aké prístupové práva má Assistant k súborom?",
  "Rovnaké čítanie kódu ako Setup-Agent, ale bez zápisu a bez návrhu zmien.",
  "common.yaml manual_info_agent",
  lambda: has("config/common.yaml", "code_lookup je to isté čítanie kódu ako pri Setup-Agent. Návrh zmien ostáva vypnutý."))

q(CF, "Čo sa stane po zmene YAML bez reštartu služieb?",
  "Nič: konfigurácia sa číta raz pri štarte procesu. Zmena sa prejaví až po reštarte iot-master a iot-dashboard.",
  "core/config.py load_settings cache",
  lambda: has("iot_core/core/config.py", "Veľké YAML zariadení sa čítajú raz. Zmena súboru vyžaduje reštart.", "if _settings is None:"))
