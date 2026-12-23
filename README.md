# iot-dashboard-ejector-lozorno

Ejector monitoring and control for the Lozorno deployment. Raspberry Pi acts as
Modbus RTU master on a single RS485 bus and serves the HMI over HTTP.

## Bus layout

| Slave ID | Device                                      |
|----------|---------------------------------------------|
| 2        | CK-3083ES_8CH PT100 (t1-t8)                 |
| 3        | CK-7082E_8CH current loop 4-20 mA (i1-i8)   |
| 31       | EM2RS-556 stepper (ETS valve)               |
| 100      | INVT GD20-EU inverter (pressure regulation) |

`Ck7082e8chDevice` converts each current loop into the matching `p` channel.
i4 and i5 are flow: condenser and evaporator. i6, i7 and i8 are pressure:
`p_gen_prim`, `p_evap_prim` and `p_cond_prim`. The span of each `p` channel is
`conversion.channels.<p>.a` at 4 mA and `b` at 20 mA. i1–i3 are unused. Loop
alarms watch the inputs in `alarms.loop_channels`.

The GD20 regulates with its own internal PID; the feedback comes from the
inverter's AI2 input, not from the Raspberry Pi.

## Services

```bash
sudo ./install_services.sh     # install, enable and start systemd units
sudo systemctl status iot-master iot-dashboard
./restart_all.sh               # restart master, dashboard and archive
./update.sh                    # git pull, pip install, restart
```

`iot-db-warm` loads the last 24 h and device state into RAM before the master
and dashboard start. `iot-master` polls the bus and writes to the RAM MariaDB
on port 3307. `iot-dashboard` serves the HMI on port 8000 and reads the same
instance. `iot-db-archive` copies new history to the SD MariaDB on port 3306.
`iot-kiosk-watchdog` restarts a dead master, a silent dashboard, or a lost
kiosk session. The Pi cannot see a Tailscale-only outage of its own address,
so `scripts/hmi-external-watch.sh` (Linux/macOS) or
`scripts/hmi-external-watch.ps1` (Windows) is meant to run on another machine
in the tailnet: it checks the HMI URL and `/api/latest`, then restarts
`iot-dashboard` over SSH after repeated failures. That needs key-based SSH and
the same sudoers rule for `systemctl restart iot-dashboard`. Cron or Task
Scheduler every minute is enough; the script itself is not a systemd unit on
the Pi. `sudo ./scripts/install_mariadb_hot.sh` installs the RAM
instance; it is separate from `install_services.sh`. Run it first: master,
dashboard and `iot-db-warm` require `mariadb-hot`, so `install_services.sh`
stops with a message on a Pi without it. `install_services.sh` does not install
`systemd/sudoers-iot-ejector`. That file lets `pi` start, stop and read the
logs of these units without a password. Install it with
`sudo visudo -cf systemd/sudoers-iot-ejector && sudo install -m 440 systemd/sudoers-iot-ejector /etc/sudoers.d/iot-ejector`.

`iot-converter` stays disabled. The master always writes `conversion_table`
itself; it does not read `features.converter`. Do not enable the converter
unit: it starts from id 0, hits the unique `current_loop_id` on rows the
master already wrote, and that error is not caught.

## Temperatures

Start and stop limits are in `config/devices/ck_3083es_8ch.yaml`. The hold is
`start.hold_s` and the stop dwell is `start.stop_hold_s`. A `ready_hyst` of 0
puts both edges on the centre.

| Channel | Centre | Running drive stops | Automatic recovery |
|---------|--------|---------------------|--------------------|
| `t_gen_in` (t3) | `channels.t3.ready_min`, `ready_hyst` | below `ready_min - ready_hyst` for `stop_hold_s` | at or above `ready_min + ready_hyst` |
| `t_cond_in` (t6) | `ready_max`, `ready_max_stable`, `ready_hyst` | above `ready_max + ready_hyst` for `stop_hold_s`; above `ready_max_stable + ready_hyst` when INVT is stable | below `ready_max - ready_hyst` |
| `t_evap_in` (t1) | `channels.t1.ready_min`, `ready_hyst` | below `ready_min - ready_hyst` for `stop_hold_s` | above `ready_min + ready_hyst` |

The ordinary RUN button uses only `t_gen_in` and `t_cond_in`. Both must hold
for the whole `start.hold_s`, with a fresh sample. `t_evap_in` does not grey
out that button. Between `ready_min - ready_hyst` and `ready_min + ready_hyst`
the evaporator keeps its last side: that band does not start a new stop and
does not open the recovery window.

For `t_cond_in` in ordinary RUN (not service), the stop edge depends on INVT
stability. Unstable or missing PID samples use `ready_max + ready_hyst`. When
the drive is online, running, the sample is fresh, and
`|pid_feedback − setpoint| ≤ p7_trim.invt_tolerance_kpa`, the stop moves to
`ready_max_stable + ready_hyst`. Losing stability returns to
`ready_max + ready_hyst`. Start recovery stays below `ready_max - ready_hyst`.

Outside a service run, each of those stops raises a warning and arms a
temperature restart. A service run shows the warning and leaves the drive
running; these limits do not apply to service RUN. Open S4 and a drive fault
do not arm the restart. After the service session ends, the normal stop
applies again.

Temperature recovery runs only after an automatic temperature stop. It still
needs `t_gen_in` and `t_cond_in` inside their start edges for `start.hold_s`.
After an evaporator stop it also needs `t_evap_in` above
`ready_min + ready_hyst` for that same hold.
A missing or invalid evaporator sample blocks the automatic start. A manual
STOP, open S4, or a drive fault cancels it.

## Expansion valve

0 % means the valve is fully closed; 100 % is fully open. Saying "close the
valve" means 0 %. After STOP, a drive fault, or power loss the valve moves to
`valve.park_percent`. Power loss means the drive has not answered for
`alarms.comm_fail_cycles` polls; the valve then parks the same way, even
if only the RS485 cable is cut and the drive still runs. Parking needs a valid
position after homing, no valve alarm and no move in progress. With a valid
position, Manual moves run only while the drive is confirmed running. While the
drive is stopped or unknown (offline or sample older than
`invt_gd20.stability.max_age_s`), the master marks a pending position or repeat
homing as seen and does not start it. The first homing with no valid position
still runs.

`valve.closed_stop_percent` in `config/devices/em2rs_556.yaml` is the automatic
STOP threshold on actual opening. Default is `0`. While the drive is running,
a fresh valid position at or below that value stops the drive. Set the key to
`na` (any case) to disable this stop. The park move to `valve.park_percent`
does not start the drive again. Restart waits until `t_cond_in` rises above
`ready_max + ready_hyst` and the normal start window is true again. Manual STOP, open S4, a drive fault, and red
cavitation cancel that recovery. A blocking alarm only holds it: after Ack and
once the cause has cleared, the drive starts on its own when the start window
holds. A service run does not stop for a closed valve.

The operator sheet is `docs/manuals/prevadzka-teploty-tlaky-alarmy.pdf`.
Rebuild it with `.venv/bin/python docs/manuals/prevadzka-teploty-tlaky-alarmy.py`.
That script imports `reportlab` and the DejaVu fonts in
`/usr/share/fonts/truetype/dejavu/`. The services do not import `reportlab`.

## Config notes

Some keys in device YAML are comments for later work, marked NEAKTÍVNE. Python
does not read them: `modbus.method`, `em2rs_556.polling.interval_s`,
`invt_gd20.pid_defaults`, `invt_gd20.pressure.feedback_input`,
`invt_gd20.monitoring.ai1`, `invt_gd20.commands.pid_feedback_command`,
`em2rs_556.valve.pressure_interlock`,
`valve.full_travel_revolutions`, `valve.homing_limit_switches`,
`valve.homing_method`, `valve.homing_pulses_continue_at_end`,
`valve.reference_method`, the reference-only EM2RS registers named in the
comment above `em2rs_556.modbus.registers`, `safety.scaling_confirmed`, `manual.max_steps`. Only the
GD20 parameters in `setup.parameters` are written by the master, and only when
the drive differs. That list includes acceleration `P00.11` (ramp up) and deceleration
`P00.12`. The drive manual allows 0.0–3600.0 s in steps of 0.1 s. The written
value is `required_value` in the YAML, not the upper limit. Setup-Agent can change
them with `drive.acceleration_s` and `drive.deceleration_s`. The drive receives
the new time after the master restarts. The register word is the number of
tenths of a second. Each time is from 0 Hz to maximum frequency `P00.03` and back,
and the master may write both while the drive is running. `P00.03` itself is
not written. The other
`required_value` entries are compared only by `scripts/test_gd20_pid.py`.
`p7_trim` has no YAML
setpoint (HMI writes `control_state.em2rs_p7_setpoint_kpa`), and the master
never reads `conversion.interval_sec`. Temperature and cavitation sample ages
are in `config/common.yaml` under `alarms` (`ready_max_age_s`,
`ready_max_gap_s`, `cavitation_max_age_s`, `cavitation_arm_lookback_s`).
`ready_max_age_s` is also the age limit for the valve position in the closed
valve stop. `invt_gd20.stability.max_age_s` decides INVT stability, so it also
moves the `t_cond_in` stop edge. The 0.02 Hz frequency tolerance stays in code.

## HMI look

Every page uses one navy and cyan theme (`body.hmi-theme`, plus `hmi-service`
in service). The theme is CSS only: `static/css/style.css`, the local
`static/img/wave.svg`, and `static/js/nav.js` for the menu. It adds no font,
CDN file or animation, and it does not change an endpoint, register, limit or
handler. The design notes are in `docs/HMI_DESIGN_SYSTEM.md`.

- The page menu is a left panel. It opens with the handle on the left edge
  (touch or click), or when a mouse touches the left screen edge. It closes
  with a tap outside, Escape, or when the mouse leaves the panel. Escape
  returns focus to the handle. The panel holds Main and Graph, Assistant outside
  service, and in service Temp, Loop, INVT GD20, Step-Driver, Test-Plans and
  Setup-Agent (not on a phone). Card names come from `card.*` aliases.
- The status line (Auto refresh, Last update, DB, Last DB write) sits on the
  left of the top row. Close service and the Alt+F4 note sit on the right. No
  card shows a connection indicator. Main shows the Pi CPU temperature and CPU
  load (`CPU 48.0 °C USE 5 %`) on the right of the top row, from `host` in
  `/api/latest`. On a narrow screen the row wraps.
- Service is marked by an orange line under the status row. Card frames stay
  cyan on every page.
- Colours mean one thing: green is a normal state or an available action, red
  is STOP or a critical state, yellow is a warning, grey is inactive. A
  disabled control stays disabled.
- The kiosk is 1024×600. Content must fit the width (1009 px after the
  scrollbar); only the height may scroll.

## Test-Plans

The service menu includes a card named Test-Plans. It is hidden outside
service and it stays in the menu on a phone, unlike Setup-Agent. Plans come
from `config/test_plans.yaml`. The plans are Pump test and Valve test.

Below the settings and the System panel the card shows three live columns,
Temperatures, Pressures and Flows, so the service sees every sensor while a
test runs. They read `/api/latest` on the normal refresh. Pressures and flows
are shown only as scaled values (kPa, l/s from the `a`/`b` range of the channel),
never as raw mA; a loop below `alarms.loop_low_ma` shows `-`. Pressures include
the drive AI2 reading. Channels named NA are hidden.

Confirm opens a plan. Switching to the other plan keeps the valve position and
the pump frequency. Pump test does not command a valve position. Valve test
stores 0–100 % with SET. That SET, or − / + in this opening, unlocks RUN.
Until then RUN stays disabled and the move does not start. After it, RUN
starts the move even while the pump is stopped, and STOP stops it. STOP stays
enabled. Switching plans greys RUN again. The move still needs a valid homing, and a valve alarm
does not block it. While Valve test holds the position, a stopped pump does
not park the valve. The first Confirm stores the
valve mode and position, pump run, frequency source, frequency and pressure
setpoint. End test, leaving the card, or leaving service writes that state
back. The pump stops only when it was stopped before the card was opened.
Leaving is detected when the card stops polling, after about 15 seconds.
End test does the same restore immediately. A page refresh does
not restore. Pump test opens in manual frequency. Set the frequency with
SET and then press RUN. RUN stays disabled until SET or − / + in this
opening stores the value. Confirm does not unlock it. Press RUN only after
Set frequency shows that Hz. A later SET while the drive is running changes
the Hz without another RUN. The control is − / + and
SET, currently 0–50 Hz in steps of 0.5 Hz. RUN does not change the frequency
source. With no frequency stored yet it
selects manual frequency, parameter P00.06 = 8. While the drive is
running, the frequency is written first so the drive does not keep an old
frequency. While it is stopped and it rejects that write, P00.06 is set to
8 and the frequency is written again immediately. A frequency already
set on the card stays when the plan is opened again. Valve test switches the
valve to Manual. Setup-Agent does not write
P00.06, and startup does not write it either.

While a plan is open and the service session is still fresh, the master
raises no new alarm, sends no mail, and does not auto-stop for temperature, a
closed valve, or cavitation. Open S4 still stops the drive. Alarms that are
already latched stay latched and are not acknowledged. Pump test shows
`p_gen_prim_from_frq` in the System panel, plus drive, frequency and
frequency source. That pressure is inverter AI2, not the current-loop channel
`p_gen_prim`. Valve test keeps the 0–100 % control in the Settings panel. Both plans show the same System panel on the right: the readings table, then a ring with the actual position, the set position, and Idle, Active, or Alarm. Frequency and the pressure setpoint stay on Pump test.

Red alarms stay at the top, under the status line. Yellow warnings sit at the
bottom of the card. Ack is only on alarms, and only in service.

## Cavitation

Limits are in `config/devices/invt_gd20.yaml` under `cavitation`. The signal is
`p_gen_prim_from_frq`, the inverter AI2 input. Loop pressure `p_gen_prim` on
i6 does not raise this alarm. `p_evap_prim` and `p_cond_prim` are measured and
are not used for cavitation.

The keys are `cavitation.min_kpa`, `cavitation.frequency_limit_hz` and
`cavitation.confirm_s`. A red Cavitation alarm is raised only when all of
this holds:

- The drive is running, online, and not in its own fault. The sample is at
  most `alarms.cavitation_max_age_s` old.
- AI2 has already reached `cavitation.min_kpa` in this run, or in the history
  of the last `alarms.cavitation_arm_lookback_s`.
- AI2 then falls below `cavitation.min_kpa` and the frequency reaches
  `cavitation.frequency_limit_hz`. The register step is 0.01 Hz, so
  `frequency_limit_hz - 0.02` already counts.
- Both last for `cavitation.confirm_s`.
- `t_gen_in` is at least `channels.t3.ready_min`. Hysteresis does not move
  this edge. A missing temperature is treated as an alarm for the operator.

Outside a service run the drive gets STOP. The bar stays until service presses
Ack and the condition has cleared. Ordinary RUN then also waits for the
temperature window. During a service run the red alarm and the mail remain,
and the drive keeps running.

If `t_gen_in` is below `channels.t3.ready_min` at that moment, no red alarm is
raised. Outside service the drive stops and restarts itself after both start
temperatures hold for `start.hold_s`. A service run does not stop.

A ramp below `cavitation.min_kpa` before the frequency reaches
`cavitation.frequency_limit_hz` is not cavitation. The pressure drop after a
stop is not cavitation either.

## Running the master manually

Stop the service first, otherwise the serial port is busy.

```bash
cd /home/pi/iot-dashboard-ejector-lozorno
sudo systemctl stop iot-master
PYTHONPATH=. .venv/bin/python -u iot_core/runners/modbus_master.py
```

`PYTHONPATH` must point at the repository root, not at `iot_core`.

## GD20 diagnostic

Read-only, never writes a Modbus register. Requires a free serial port.

```bash
sudo systemctl stop iot-master
PYTHONPATH=. .venv/bin/python scripts/test_gd20_pid.py
sudo systemctl start iot-master
```

## Credentials

Database user and password live in `config/secrets.yaml`, which is not tracked.
`config/settings.yaml` lists the partial files. Non-secret values live in
`config/common.yaml` and `config/devices/` (host, port, database name, devices).

```bash
cp config/secrets.yaml.example config/secrets.yaml
chmod 600 config/secrets.yaml
```

Environment variables take precedence over both files, which is the simplest way
to inject credentials from a systemd `EnvironmentFile`:
`EJECTOR_DB_HOST`, `EJECTOR_DB_PORT`, `EJECTOR_DB_USER`, `EJECTOR_DB_PASSWORD`,
`EJECTOR_DB_NAME`. Alarm mail reads `smtp` from the same secrets file.
Recipients live in `config/emails.yaml`. `openai.api_key` in the same secrets
file is used by the Setup-Agent and Assistant cards in the HMI. The master does not
import `openai`.
`docs/OPENAI.md` describes the Platform account and does not hold the key.

The `EJECTOR_DB_*` variables apply in full to `database`. `database_hot` and
`database_archive`, used by archive sync, take only `EJECTOR_DB_USER` and
`EJECTOR_DB_PASSWORD` from the environment.

Services read `secrets.yaml` on every connection, but the database account is
not updated by that. `scripts/mariadb-hot-schema.sh` sets the RAM password
only when `mariadb-hot` starts, from `database.user` and `database.password`
in `secrets.yaml`. To change the password:

1. Edit `config/secrets.yaml`.
2. Run `ALTER USER` for that account on the SD instance (`sudo mysql`).
3. With the drive stopped, run `sudo systemctl restart mariadb-hot`.
   `iot-db-warm`, `iot-master` and `iot-dashboard` restart with it through
   `Requires=`, `iot-db-archive` through `PartOf=`. `iot-db-warm` refuses to
   load RAM while the archive runs, so the archive must stop too, otherwise
   the master and dashboard do not start. `iot-db-warm` reloads RAM from the
   SD card. On an orderly stop the archive writes one last pass (history and
   state) before it exits. A hard power loss can still lose up to
   `archive_sync.interval_s` of history and state from the SD copy.

`config/common.yaml` and the device files are read once per process. A change
there needs `./restart_all.sh`, which restarts `iot-master`, `iot-dashboard`
and `iot-db-archive`. `config/emails.yaml` is read when a mail is sent.

## Dependencies

Pins for this Pi (Python 3.13) are in `requirements.txt`. `update.sh` installs
`requirements_pi.txt`, which includes that file, so the two lists stay one list.
`reportlab`, `pillow` and `charset-normalizer` are there for the operator PDF.
`openai` and its `httpx2` stack are there for the Setup-Agent and Assistant cards.

## Assistant card

`/manual-info` is the Assistant entry in the operator menu. The menu hides it
while service is open; the page itself still answers. The customer
asks in Slovak how the system works. An OpenAI model (`manual_info_agent` in
`config/common.yaml`, default `gpt-4.1-mini`) answers by
`docs/agent/manual_info.md` and may use device manuals plus the system
description. It never writes YAML, never restarts services, and never sends
Modbus. `manual_info_agent.code_lookup` (default on) lets it read the program
the same way as Setup-Agent before it answers how the machine behaves: the
first round must call `search_code` or `read_file`, a card item is found by
its label, and at most `code_lookup_steps` rounds follow (default 3, cap 5).
The same paths, redaction and refusal of `secrets.yaml` apply. Reading still
does not propose a change. Parameter changes belong on
Setup-Agent in service mode. The daily
question count is separate from Setup-Agent (`var/manual-info-usage.json`).
The card shows that count. OpenAI costs stay on Setup-Agent in service mode.
Spec:
`docs/agent/manual_info.md`.

## Setup-Agent card

`/setup` is the Setup-Agent service page. The customer writes in Slovak what should change. An
OpenAI model (`setup_agent` in `config/common.yaml`, default `gpt-4.1-mini`)
answers by the manual `docs/agent/pravidla.md` and may propose new values for
whitelisted keys only. The whitelist, ranges and key relations are in
`iot_core/setup/keys.py`; the model's output goes through it before the card
shows anything. Nothing is written until the customer clicks Accept. A value
outside the reasonable range needs a second click.

`setup_agent.code_lookup` (default on) lets that same card read the program
before it answers how the machine behaves. The first round must call
`search_code` or `read_file`. A question about what a card item means does
too, and the search looks for that label in `static/js` and `templates`,
not only the card name. A plain key change does not have to. At most
`code_lookup_steps` rounds follow (default 3, cap 5). Reading stays inside
`iot_core`, `tests`, `config/devices`, `config/common.yaml`, `docs/agent`,
`static/js`, `templates`, and the system description. A whole word on a
card outranks the same letters inside a longer name. `secrets.yaml`, `.env`, and any path outside
that tree are refused. Register addresses, slave id, baud, and password
lines are stripped before the model sees them. The reading does not write
a file, restart a service, or send Modbus. The Assistant card uses the same
two tools and still never proposes a change.

The write in `iot_core/setup/yaml_edit.py` replaces the value on its line only,
keeps comments, checks that no other key changed and replaces the file
atomically. The previous file goes to `var/setup-backup/` (last 50), the change
to `var/setup-changes.jsonl`. Revert builds a new proposal from that log.

Keys from device files and `common.yaml` need a restart. The card shows a
Restart button, enabled only while a fresh GD20 sample says the drive is
stopped. It restarts `iot-master`, `iot-db-archive` and then `iot-dashboard`
through the sudoers rule. `emails.yaml` applies without restart.

Under the chat the card shows how many questions were sent today against
`daily_limit`. The count lives in `var/setup-usage.json`. Apply and Revert do
not count. The card does not estimate the cost of a single question.

Under Recent changes the same card shows OpenAI costs for this Pi: today,
this month, and the total since `tracking_start_utc`, from the Costs API.
Settings are `openai_billing` in `config/common.yaml`. The admin key is
`OPENAI_ADMIN_KEY` or `openai.admin_key` in `config/secrets.yaml`, never the
project `api_key`. The poll runs inside `iot-dashboard`. A failed poll keeps
the last figures and marks them stale. See `docs/OPENAI.md`.

Card changes stay uncommitted in git. `update.sh` stops before `git pull` while
`config/` has local changes. `git_commit.sh` and `git_update.sh` refuse the same
way before `git add`. The spec is `docs/agent/zadanie.md`.

On Main and the GD20 card, a stale or offline drive sample shows UNKNOWN for
run and fault instead of STOP / NO FAULT. The single Main button then stays in
STOP mode so the kiosk can still queue a stop. A fresh sample with
`running = 0` shows STOP and offers RUN as before. Two setpoints written in the
same second both reach the drive; the command key includes the value, not only
`updated_ts`.

## Database

Master and HMI use port 3307. `sudo mysql` without a defaults file reaches the
SD instance on port 3306, not the RAM one.

The RAM schema is loaded by `scripts/mariadb-hot-schema.sh` when the tmpfs
datadir is empty. It applies `db/schema_v1.0.0.sql` and then the migrations.
`db/schema_v1.0.0.sql` drops the base tables, so never run it against the SD
archive.

The migrations are idempotent. Apply them to the archive when a column is added.
Archive sync skips columns the SD tables do not have, but a missing table
stops the sync. Apply all three before `iot-db-archive` runs on a new SD
database. `db/init.sql` lists the same order:

```bash
sudo mysql ejector < db/migrate_invt_gd20.sql
sudo mysql ejector < db/migrate_em2rs_556.sql
sudo mysql ejector < db/migrate_alarms.sql
```

`db/ejector-structure.sql` is a structure dump of the RAM database after those
files. It drops every table. Never run it against a live database.

## Opta

`PWM_PID/` holds the Arduino Opta firmware (Modbus RTU server, slave ID 1) from
the parent project. The Opta is **not** part of this deployment and is not in the
poll cycle; the directory is kept as a reference.
