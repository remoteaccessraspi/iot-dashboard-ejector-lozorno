import re

from iot_core.hmi.session import (
    SERVICE_COOKIE, idle_seconds, mobile_user_agent, password_matches,
    read_session, session_secret, sign_session,
)
from iot_core.service_mode import RUN_SOURCE, service_is_fresh
from iot_core import test_plans as plans

from .base import CFG, NOW, at, has, q, text, web

HMI = "HMI a servisná relácia"
API = "HTTP rozhranie"
TP = "Testovacie plány"

SERVICE_PAGES = ("/ck-3083es", "/ck-7082e", "/gd20", "/em2rs", "/test-plans", "/setup")
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Mobile/15E148"


def _with_web(callback, service=False, agent=None):

    site = web(service=service, agent=agent)

    try:
        return callback(site.client)
    finally:
        site.close()


def _post(path, body, service=True):

    return _with_web(lambda c: c.post(path, json=body), service=service)


def _status(path, body, service=True):

    return _post(path, body, service).status_code


def _detail(path, body, service=True):

    return _post(path, body, service).json().get("detail")


# --------------------------------------------------
# HMI A SERVISNÁ RELÁCIA
# --------------------------------------------------

q(HMI, "Ako často sa obnovujú údaje na HMI?",
  "Každé 2 sekundy (hmi.refresh_ms 2000).",
  "common.yaml hmi.refresh_ms",
  lambda: CFG["hmi"]["refresh_ms"] == 2000)

q(HMI, "Po akej nečinnosti sa servisná relácia sama ukončí?",
  "Po 30 minútach (hmi.service_idle_min). Neplatná alebo nulová hodnota sa berie ako 30 min, 5 minút je 300 s.",
  "common.yaml hmi.service_idle_min, hmi/session.py idle_seconds",
  lambda: CFG["hmi"]["service_idle_min"] == 30 and idle_seconds(30) == 1800 and idle_seconds(0) == 1800
  and idle_seconds("x") == 1800 and idle_seconds(5) == 300)

q(HMI, "Ako je podpísaná servisná cookie?",
  "Je to „expirácia.podpis“ s HMAC-SHA256 z tajomstva v secrets.yaml. Má názov hmi_service, je httponly a SameSite lax.",
  "hmi/session.py, app.py",
  lambda: SERVICE_COOKIE == "hmi_service" and re.fullmatch(r"\d+\.[0-9a-f]{64}", sign_session("s", 100))
  and has("app.py", "httponly=True", 'samesite="lax"'))

q(HMI, "Prijme systém cookie s podvrhnutým podpisom alebo po expirácii?",
  "Nie. Prečíta sa len platný podpis a expirácia v budúcnosti. Zmenená platnosť, iné tajomstvo alebo uplynutý čas dajú neplatnú reláciu.",
  "hmi/session.py read_session",
  lambda: (lambda tok: read_session("s", tok, 50) == 100 and read_session("s", tok, 100) is None
           and read_session("x", tok, 50) is None and read_session("s", "101." + tok.split(".")[1], 50) is None
           and read_session("s", "bad", 50) is None and read_session("", tok, 50) is None)(sign_session("s", 100)))

q(HMI, "Ako sa overuje heslo do servisného režimu?",
  "Konštantnočasovým porovnaním (hmac.compare_digest). Prázdne heslo v konfigurácii znamená prázdne heslo; chýbajúci kľúč alebo iný typ heslo nepustí.",
  "hmi/session.py password_matches",
  lambda: password_matches("a", {"service_password": "a"}) and not password_matches("b", {"service_password": "a"})
  and not password_matches("a", {}) and not password_matches(None, {"service_password": "a"}) and has("iot_core/hmi/session.py", "hmac.compare_digest"))

q(HMI, "Čo sa stane bez session_secret?",
  "Relácia sa nedá podpísať ani prečítať; prázdne alebo chýbajúce tajomstvo sa berie ako chýbajúce.",
  "hmi/session.py",
  lambda: session_secret({"session_secret": ""}) is None and session_secret({}) is None and session_secret({"session_secret": "x"}) == "x"
  and _raises(lambda: sign_session("", 1)))


def _raises(call):

    try:
        call()
    except ValueError:
        return True

    return False


q(HMI, "Ako dlho platí servisný príznak v databáze?",
  "Hodnota musí byť „1“ a vzorka nesmie byť staršia ako nečinnosť (30 min). Povolená je aj odchýlka hodín do 5 s do budúcnosti.",
  "service_mode.py service_is_fresh",
  lambda: service_is_fresh("1", at(-60), NOW, 1800) and not service_is_fresh("1", at(-1801), NOW, 1800)
  and service_is_fresh("1", at(4), NOW, 1800) and not service_is_fresh("1", at(6), NOW, 1800)
  and not service_is_fresh("0", at(0), NOW, 1800) and not service_is_fresh("1", None, NOW, 1800))

q(HMI, "Ktoré znaky v User-Agent označia mobilný prehliadač?",
  "mobile, iphone, ipod, windows phone a opera mini (bez ohľadu na veľkosť písmen). Prázdny alebo nie reťazcový agent mobil nie je.",
  "hmi/session.py _MOBILE_UA",
  lambda: mobile_user_agent(IPHONE) and mobile_user_agent("Opera Mini/9") and mobile_user_agent("Windows Phone 8")
  and not mobile_user_agent("Mozilla/5.0 (X11; Linux aarch64) Chrome/120") and not mobile_user_agent("") and not mobile_user_agent(None))

q(HMI, "Ako sa zobrazí stránka Setup na mobile?",
  "Presmeruje sa na hlavnú stránku („/“); rozhranie /api/setup/* vráti 403.",
  "app.py setup_page",
  lambda: _with_web(lambda c: (c.get("/setup").status_code, c.get("/setup").headers.get("location"),
                               c.post("/api/setup/chat", json={"message": "x"}).status_code),
                    service=True, agent=IPHONE) == (302, "/", 403))

q(HMI, "Ktoré stránky sú dostupné len po prihlásení do servisu?",
  "CK-3083ES, CK-7082E, GD20, EM2RS, Test-Plans a Setup. Bez servisu ich server presmeruje (302) na hlavnú stránku.",
  "app.py",
  lambda: all(_with_web(lambda c, p=p: (c.get(p).status_code, c.get(p).headers.get("location"))) == (302, "/") for p in SERVICE_PAGES))

q(HMI, "Ktoré akcie vyžadujú servisnú reláciu a ako odpovie server bez nej?",
  "Zápisy do ventilu a testovacích plánov, ACK alarmu, Setup a aktivita relácie. Bez servisu vrátia 401 „service session required“.",
  "app.py _service_api",
  lambda: all(_with_web(lambda c, p=p: c.post(p, json={}).status_code) == 401 for p in (
      "/api/em2rs/mode", "/api/em2rs/setpoint", "/api/em2rs/homing", "/api/em2rs/position", "/api/em2rs/alarm-reset",
      "/api/alarms/ack", "/api/gd20/setpoint", "/api/test-plans/confirm", "/api/test-plans/end", "/api/setup/chat",
      "/api/setup/apply", "/api/setup/action", "/api/setup/revert", "/api/setup/restart", "/api/hmi/activity"))
  and _detail("/api/em2rs/mode", {}, service=False) == "service session required")

q(HMI, "Kto môže spustiť čerpadlo a zastaviť ho tlačidlami na hlavnej stránke?",
  "Ktokoľvek: RUN a STOP z hlavnej stránky nevyžadujú servis. Servisný RUN (obchádza alarm aj teploty) vyžaduje servisnú reláciu, inak 401.",
  "app.py gd20_command",
  lambda: _status("/api/gd20/command", {"run": True, "service": True}, service=False) == 401
  and has("app.py", 'service_run = run and body.get("service") is True'))

q(HMI, "Ako sa prihlási a odhlási servis cez API?",
  "POST /api/hmi/service s heslom (zlé heslo 401 „wrong password“), potom GET /api/hmi/session ukazuje service true. Odhlásenie je POST /api/hmi/logout.",
  "app.py",
  lambda: _with_web(lambda c: (c.post("/api/hmi/service", json={"password": "zle"}).status_code, c.get("/api/hmi/session").json()))
  == (401, {"service": False})
  and _with_web(lambda c: c.get("/api/hmi/session").json(), service=True) == {"service": True}
  and _with_web(lambda c: (c.post("/api/hmi/logout", json={}).status_code, c.get("/api/hmi/session").json()), service=True)[1] == {"service": False})

q(HMI, "Ako často posiela HMI signál aktivity servisnej relácie?",
  "Najviac raz za 60 s pri pohybe alebo dotyku; stav relácie sa kontroluje každých 15 s a pri vypršaní sa odhlási cez /api/hmi/logout.",
  "static/js/hmi.js",
  lambda: has("static/js/hmi.js", "now - lastTouch < 60000", "}, 15000);", '"/api/hmi/activity"', '"/api/hmi/logout"'))

q(HMI, "Ako často sa obnovuje zoznam alarmov na HMI?",
  "Každé 2 sekundy.",
  "static/js/alarms.js",
  lambda: has("static/js/alarms.js", "2000"))

q(HMI, "Aké texty a tlačidlá má hlavná stránka pri chode čerpadla?",
  "Stav READY/NOT READY, RUN/STOP/UNKNOWN, EXT STOP, AUTO START a RUN HOURS; tlačidlá RUN, STOP a „RUN in service mode“.",
  "static/js/home.js",
  lambda: has("static/js/home.js", "NOT READY", "UNKNOWN", "EXT STOP", "AUTO START", "RUN HOURS", "RUN in service mode"))

q(HMI, "Aké vysvetlenia ukazuje hlavná stránka, keď RUN nejde?",
  "„Temperatures do not allow start yet.“, „External switch is open. Close it, then press RUN.“, „RUN is blocked by an alarm.“, „Automatic start is waiting. Press STOP to cancel.“ a „Drive state is unknown. Press STOP if the pump should not run.“",
  "static/js/home.js",
  lambda: has("static/js/home.js", "Temperatures do not allow start yet.", "External switch is open. Close it, then press RUN.",
              "RUN is blocked by an alarm.", "Automatic start is waiting. Press STOP to cancel.",
              "Drive state is unknown. Press STOP if the pump should not run.", "Service run ignores automatic stops. Use STOP to end it."))

q(HMI, "Ako sa otvára a zatvára postranná ponuka?",
  "Otvorí sa pohybom myši do 6 px od ľavého okraja alebo kliknutím (dotykom) na úchyt. Zatvorí sa opustením ponuky myšou, kliknutím mimo ponuky a klávesom Escape; Escape vráti fokus na úchyt.",
  "static/js/nav.js",
  lambda: has("static/js/nav.js", "const EDGE_PX = 6;", 'event.pointerType === "mouse" && event.clientX <= EDGE_PX', 'links.addEventListener("pointerleave"',
              'document.addEventListener("pointerdown"', 'event.key !== "Escape"', "handle.focus"))

q(HMI, "Ako kiosk dosiahne, že po úprave JS/CSS nezostane stará verzia?",
  "Odkazy majú ?v= s časom zmeny súboru (st_mtime_ns); ak súbor chýba, verzia je 0.",
  "app.py static_version",
  lambda: __import__("app").static_version("css/style.css") != "0" and __import__("app").static_version("css/nie-je.css") == "0")

q(HMI, "Aké názvy kariet sa zobrazia, keď alias chýba?",
  "Záložné názvy CK-3083ES_8CH, CK-7082E_8CH, INVT GD20 a EM2RS-556.",
  "app.py card_alias, templates",
  lambda: has("app.py", "CK-3083ES_8CH", "CK-7082E_8CH", "INVT GD20", "EM2RS-556"))

q(HMI, "Ako sa na HMI skryje kanál s názvom NA?",
  "Označenie NA (bez ohľadu na veľkosť písmen) sa pokladá za nepoužitý kanál a v zozname sa nezobrazí.",
  "app.py _name_is_na",
  lambda: has("app.py", "def _name_is_na") and __import__("app")._name_is_na("na") and __import__("app")._name_is_na(" NA "))

# --------------------------------------------------
# HTTP ROZHRANIE
# --------------------------------------------------

q(API, "Aký rozsah žiadaného tlaku prijme /api/gd20/setpoint?",
  "0 až 1500 kPa; nad rozsahom, záporná, text, logická hodnota a NaN sa odmietnu s kódom 400.",
  "app.py gd20_setpoint",
  lambda: _status("/api/gd20/setpoint", {"setpoint_kpa": 1500.5}) == 400 and _status("/api/gd20/setpoint", {"setpoint_kpa": -1}) == 400
  and _status("/api/gd20/setpoint", {"setpoint_kpa": True}) == 400 and _status("/api/gd20/setpoint", {"setpoint_kpa": "5"}) == 400
  and "0..1500" in _detail("/api/gd20/setpoint", {"setpoint_kpa": 1600}))

q(API, "Aký rozsah prijme zadaný tlak p7 pre ventil?",
  "0 až 220 kPa (hranice sú z prepočtu kanála p7).",
  "app.py em2rs_setpoint",
  lambda: "0..220" in _detail("/api/em2rs/setpoint", {"setpoint_kpa": 221}) and _status("/api/em2rs/setpoint", {"setpoint_kpa": -0.1}) == 400)

q(API, "Aké režimy ventilu prijme /api/em2rs/mode?",
  "Len MANUAL alebo AUTO, iné hodnoty 400.",
  "app.py em2rs_mode",
  lambda: _detail("/api/em2rs/mode", {"mode": "X"}) == "mode must be MANUAL or AUTO")

q(API, "Aká poloha ventilu sa dá zadať?",
  "0 až 100 % (position_pct). Mimo rozsahu alebo nečíslo je 400.",
  "app.py em2rs_position",
  lambda: _detail("/api/em2rs/position", {"position_pct": 101}) == "position_pct must be 0..100"
  and _detail("/api/em2rs/position", {"position_pct": "5"}) == "position_pct must be a number")

q(API, "Čo vráti /api/gd20/command pri neplatnom tele?",
  "400 „run must be boolean“, keď run nie je true/false.",
  "app.py gd20_command",
  lambda: _detail("/api/gd20/command", {"run": "yes"}, service=False) == "run must be boolean" and _status("/api/gd20/command", {}, service=False) == 400)

q(API, "Čo je limit histórie v /api/history?",
  "1 až max(24, archive_retention_days × 24) hodín, pri 90 dňoch teda 2160 h. Mimo toho 400.",
  "app.py _history_limit_hours, api_history",
  lambda: __import__("app")._history_limit_hours() == 2160 and CFG["archive_sync"]["archive_retention_days"] == 90
  and has("app.py", 'if hours < 1 or hours > limit:'))

q(API, "Čo vráti história nad 24 hodín?",
  "Iba štatistiky z archívu (stats, stats_1h, stats_24h, stats_7d) a series „omitted“; grafický rad sa nepošle.",
  "app.py api_history",
  lambda: has("app.py", 'payload["series"] = "omitted"', "_archive_temperature_stats(hours)"))

q(API, "Aké okno prijme /api/live?",
  "Minúty sa orežú na 1 až 180; predvolene 10.",
  "app.py api_live",
  lambda: has("app.py", "minutes = max(1, min(int(minutes or 10), 180))", "def api_live(minutes: int = 10)"))

q(API, "Ako sa zredí graf s tisíckami bodov?",
  "Najviac 500 bodov; vždy sa zachová prvý a posledný riadok, aby graf nekončil skôr.",
  "app.py _downsample_rows",
  lambda: (lambda rows, picked: len(picked) == 500 and picked[0] is rows[0] and picked[-1] is rows[-1])(
      *(lambda rows: (rows, __import__("app")._downsample_rows(rows)))([{"i": i, "ai2_kpa": None, "pid_feedback_kpa": None} for i in range(2000)])))

q(API, "Kedy odmietne server ručný homing alebo presun ventilu (409)?",
  "Keď je ovládač offline, beží, má alarm, je v režime AUTO, alebo je poloha platná a menič nebeží či neodpovedá.",
  "app.py _em2rs_blocks_motion",
  lambda: has("app.py", "def _em2rs_blocks_motion", "status_code=409") and has("app.py", "reason = _em2rs_blocks_motion()"))

q(API, "Kam sa uloží servisný chod meniča v databáze?",
  "Do control_state gd20_run so zdrojom „service“; zdroj sa porovná s RUN_SOURCE a master ho vyžaduje spolu s čerstvou servisnou reláciou.",
  "service_mode.py, invt_gd20.py",
  lambda: RUN_SOURCE == "service" and has("iot_core/devices/invt_gd20.py", "source == RUN_SOURCE and self._service_session_open(db_conn)"))

q(API, "Čo robí POST /api/alarms/ack?",
  "Potvrdí alarm (kód, zdroj, zariadenie) cez AlarmBook.acknowledge; vyžaduje servisnú reláciu.",
  "app.py alarms_ack",
  lambda: has("app.py", "AlarmBook(SqlRepo()).acknowledge") and _status("/api/alarms/ack", {}, service=False) == 401)

q(API, "Na akom porte a adrese beží dashboard?",
  "Na 0.0.0.0:8000 pod uvicornom (jednotka iot-dashboard).",
  "systemd/iot-dashboard.service",
  lambda: has("systemd/iot-dashboard.service", "0.0.0.0", "8000", "uvicorn"))

# --------------------------------------------------
# TESTOVACIE PLÁNY
# --------------------------------------------------

PUMP = plans.find_plan("pump_test")
VALVE_PLAN = plans.find_plan("valve_test")

q(TP, "Aké testovacie plány sú nastavené?",
  "Dva: pump_test (Pump test) a valve_test (Valve test, druh valve).",
  "config/test_plans.yaml",
  lambda: [p["id"] for p in plans.load_plans()] == ["pump_test", "valve_test"] and PUMP["name"] == "Pump test"
  and plans.is_valve_plan("valve_test") and not plans.is_valve_plan("pump_test"))

q(TP, "Aký rozsah frekvencie a krok má plán čerpadla?",
  "0 až 50 Hz s krokom 0,5 Hz a ventil na 50 %.",
  "config/test_plans.yaml",
  lambda: (PUMP["frequency_min_hz"], PUMP["frequency_max_hz"], PUMP["frequency_step_hz"], PUMP["valve_percent"]) == (0, 50, 0.5, 50))

q(TP, "Sú počas testovacieho plánu aktívne alarmy?",
  "Nie, oba plány majú alarms: false. Počas otvoreného plánu (so živou servisnou reláciou) alarmy nevznikajú a automatické stopy nezasahujú.",
  "config/test_plans.yaml, alarms/book.py",
  lambda: PUMP["alarms"] is False and VALVE_PLAN["alarms"] is False and has("iot_core/alarms/book.py", "def _test_plan_active"))

q(TP, "Koľko Hz je limit pri nastavení frekvencie?",
  "Rozsah plánu 0–50 Hz: 50 Hz prejde, 50,5 Hz nie.",
  "test_plans.py clamp_frequency",
  lambda: plans.clamp_frequency(50, 0, 50) == 50.0 and plans.clamp_frequency(50.5, 0, 50) is None and plans.clamp_frequency(-0.1, 0, 50) is None)

q(TP, "Ako sa frekvencia v Hz prepočíta na slovo pre menič?",
  "Slovo = Hz × 100 (jednotka 0,01 Hz): 30 Hz je 3000. Nad 655,35 Hz sa nezmestí do 16 bitov.",
  "test_plans.py frequency_word",
  lambda: plans.frequency_word(30) == 3000 and plans.frequency_word(655.36) is None and plans.frequency_word(-1) is None)

q(TP, "Do ktorého registra sa zapisuje testovacia frekvencia a ktorý zdroj frekvencie sa nastaví?",
  "Frekvencia do 0x2001. Zdroj frekvencie P00.06 (0x0006) sa prepne na 8 (ručne) alebo 7 (PID).",
  "test_plans.py",
  lambda: plans.FREQUENCY_ADDRESS == 0x2001 and plans.SOURCE_ADDRESS == 0x0006 and plans.MANUAL_SOURCE == 8 and plans.PID_SOURCE == 7)

q(TP, "Ako sa uloží pôvodný stav pred testom?",
  "Ako krátky text „v1|MODE|valve_pct|hold|run|zdroj|frekvencia|setpoint“; stĺpec control.value má len 64 znakov.",
  "test_plans.py snapshot_text",
  lambda: plans.snapshot_text({"em2rs_mode": "manual", "valve_pct": 50, "valve_hold": "1", "gd20_run": "1", "source": 7,
                               "frequency_hz": 30, "setpoint_kpa": 800}) == "v1|MANUAL|50|1|1|7|30|800"
  and len(plans.snapshot_text({"valve_pct": "x" * 40, "source": "y" * 40, "frequency_hz": "z" * 40, "setpoint_kpa": "w" * 40})) <= 64
  and plans.snapshot_text({"em2rs_mode": "zzz"}).startswith("v1|AUTO|"))

q(TP, "Čo urobí parse_snapshot s poškodeným záznamom?",
  "Vráti nič; starý JSON záznam ešte prečíta, nový formát v1 vyžaduje všetkých 8 polí.",
  "test_plans.py parse_snapshot",
  lambda: plans.parse_snapshot("v1|AUTO|50") is None and plans.parse_snapshot("") is None and plans.parse_snapshot("nonsense") is None
  and plans.parse_snapshot('{"a": 1}') == {"a": 1} and plans.parse_snapshot("v1|MANUAL|50|1|1|7|30|800")["frequency_hz"] == "30")

q(TP, "Kedy sa test považuje za opustený (neaktuálny)?",
  "Keď značka aktivity „seen“ je staršia ako 15 s alebo nečitateľná; master potom vráti pôvodný stav.",
  "test_plans.py seen_is_stale",
  lambda: plans.SEEN_MAX_AGE_S == 15 and plans.seen_is_stale("100", 115) and not plans.seen_is_stale("100", 114)
  and plans.seen_is_stale("zle", 1) and plans.seen_is_stale(None, 1))

q(TP, "Aké režimy má plán čerpadla a odkiaľ začína manuálny režim?",
  "manual a automatic. Manuálny režim vždy začína na 0 Hz; automatický frekvenčný príkaz zahodí. Iná hodnota je 400.",
  "app.py test_plans_mode",
  lambda: has("app.py", "mode must be manual or automatic", '"0" if mode == "manual" else ""')
  and _status("/api/test-plans/mode", {"mode": "x"}) == 400)

q(TP, "Čo spraví test ventilu pri zadaní polohy?",
  "Prepne ventil do režimu MANUAL, uloží cieľ a zapne držanie (valve hold). Poloha musí byť 0 až 100 %.",
  "app.py test_plans_valve",
  lambda: has("app.py", 'store(cur, "em2rs_mode", "MANUAL")', "store(cur, VALVE_HOLD, \"1\")")
  and _detail("/api/test-plans/valve", {"position_pct": 120}) == "position_pct must be 0..100")

q(TP, "Čo sa stane s testovacím plánom pri odhlásení z servisu?",
  "Plán sa ukončí a obnoví sa pôvodný stav (volá sa _end_test_plan).",
  "app.py hmi_logout",
  lambda: has("app.py", "_end_test_plan"))

q(TP, "Ktoré koncové body riadia testovací plán?",
  "GET /api/test-plans a POST confirm, mode, frequency, valve, valve/run, valve/stop, leave a end; všetky vyžadujú servisnú reláciu.",
  "app.py",
  lambda: all(has("app.py", f'@app.post("/api/test-plans/{name}")') for name in
              ("confirm", "mode", "frequency", "valve", "valve/run", "valve/stop", "leave", "end"))
  and _with_web(lambda c: c.get("/api/test-plans").status_code) == 401)
