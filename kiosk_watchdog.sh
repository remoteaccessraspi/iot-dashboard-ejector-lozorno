#!/usr/bin/env bash
# Po výpadku napätia skontroluje dashboard, Modbus master a Chromium kiosk.
# Najprv reštartuje len to, čo nebeží. Reštart celého počítača je až posledný krok
# a je obmedzený, aby sa stroj nezacyklil.
# Bežiaci kiosk s prázdnym obrazom (stránka sa nenakreslila) sa tiež spúšťa znova.
set -u

ROOT="/home/pi/iot-dashboard-ejector-lozorno"
KIOSK_SCRIPT="${ROOT}/start_kiosk.sh"
URL="${HMI_URL:-http://127.0.0.1:8000/}"
STATE_DIR="/var/lib/iot-kiosk-watchdog"
RUNTIME_DIR="/run/user/1000"
WAYLAND_SOCK="${RUNTIME_DIR}/wayland-0"

GRACE_SEC=120
CHECK_SEC=30
HEARTBEAT_SEC=600
HTTP_FAILS_BEFORE_RESTART=3
KIOSK_FAILS_BEFORE_RELAUNCH=2
RELAUNCH_FAILS_BEFORE_REBOOT=3
WAYLAND_FAILS_BEFORE_LIGHTDM=3
WAYLAND_FAILS_BEFORE_REBOOT=6
MAX_REBOOTS=2
REBOOT_COOLDOWN_SEC=900
HEALTHY_RESET_SEC=600

ONCE=0
if [[ "${1:-}" == "--once" ]]; then
  ONCE=1
fi

mkdir -p "$STATE_DIR"

log() {
  echo "$(date '+%Y-%m-%d %H:%M:%S') $*"
}

read_int() {
  local file="$1"
  if [[ -f "$file" ]]; then
    cat "$file" 2>/dev/null || echo 0
  else
    echo 0
  fi
}

write_int() {
  printf '%s\n' "$2" > "$1"
}

proc_cmdline() {
  local pid="$1" cmd
  cmd="$(tr '\0' ' ' < "/proc/${pid}/cmdline" 2>/dev/null || true)"
  cmd="${cmd%"${cmd##*[![:space:]]}"}"
  printf '%s' "$cmd"
}

kiosk_browser_running() {
  local pid cmd
  for pid in $(pgrep -x chromium 2>/dev/null || true); do
    cmd="$(proc_cmdline "$pid")"
    case "$cmd" in
      *"--headless"*|*"--type="*) continue ;;
    esac
    case "$cmd" in
      *"--kiosk"*) return 0 ;;
    esac
  done
  return 1
}

# 0 = na HDMI je stránka, 1 = celý obraz je jedna farba, 2 = snímka sa nedá spraviť
kiosk_frame_state() {
  local shot err rc
  shot="$(mktemp /tmp/iot-kiosk-frame.XXXXXX.ppm 2>/dev/null)" || return 2
  err="$(XDG_RUNTIME_DIR="$RUNTIME_DIR" WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-0}" \
    grim -t ppm "$shot" 2>&1)" || {
    log "snimka obrazu zlyhala: ${err}"
    rm -f "$shot"
    return 2
  }
  python3 - "$shot" << 'PY'
import sys
data = open(sys.argv[1], "rb").read()
if not data.startswith(b"P6"):
    sys.exit(2)
i = 0
n = len(data)
tokens = []
while len(tokens) < 4 and i < n:
    c = data[i]
    if c in (9, 10, 13, 32):
        i += 1
        continue
    if c == ord("#"):
        while i < n and data[i] != 10:
            i += 1
        continue
    start = i
    while i < n and data[i] not in (9, 10, 13, 32):
        i += 1
    tokens.append(data[start:i])
if len(tokens) < 4 or tokens[0] != b"P6":
    sys.exit(2)
try:
    width = int(tokens[1])
    height = int(tokens[2])
    depth = int(tokens[3])
except ValueError:
    sys.exit(2)
if depth != 255 or width < 1 or height < 1:
    sys.exit(2)
if i < n and data[i] in (9, 10, 13, 32):
    i += 1
need = width * height * 3
if len(data) < i + need:
    sys.exit(2)
body = data[i:i + need]
first = body[:3]
step = 16 * 3
for off in range(0, need, step):
    if body[off:off + 3] != first:
        sys.exit(1)
sys.exit(0)
PY
  rc=$?
  rm -f "$shot"
  if (( rc == 0 )); then
    return 1
  elif (( rc == 1 )); then
    return 0
  fi
  return 2
}

kiosk_script_running() {
  local pid cmd
  for pid in $(pgrep -x bash 2>/dev/null || true); do
    cmd="$(proc_cmdline "$pid")"
    case "$cmd" in
      "$KIOSK_SCRIPT"|bash" $KIOSK_SCRIPT"|*/bash" $KIOSK_SCRIPT")
        return 0
        ;;
    esac
  done
  return 1
}

http_ok() {
  curl -fsS --max-time 5 -o /dev/null "$URL"
}

service_active() {
  systemctl is-active --quiet "$1"
}

# Reštart zvonka (restart_all.sh, update.sh) nechá jednotku na chvíľu neaktívnu.
service_down() {
  service_active "$1" && return 1
  sleep 5
  ! service_active "$1"
}

wayland_ok() {
  [[ -S "$WAYLAND_SOCK" ]] && pgrep -x labwc >/dev/null 2>&1
}

maybe_reboot() {
  local reason="$1"
  local now count last
  now="$(date +%s)"
  count="$(read_int "$STATE_DIR/reboot_count")"
  last="$(read_int "$STATE_DIR/last_reboot")"
  if (( count >= MAX_REBOOTS )); then
    log "restart pocitaca preskoceny (${count}/${MAX_REBOOTS}): ${reason}"
    return 0
  fi
  if (( last > 0 && now - last < REBOOT_COOLDOWN_SEC )); then
    log "restart pocitaca odlozeny (cooldown): ${reason}"
    return 0
  fi
  write_int "$STATE_DIR/reboot_count" "$((count + 1))"
  write_int "$STATE_DIR/last_reboot" "$now"
  sync
  log "RESTART pocitaca: ${reason}"
  systemctl reboot
}

kill_kiosk_browser() {
  local pid cmd
  for pid in $(pgrep -x chromium 2>/dev/null || true); do
    cmd="$(proc_cmdline "$pid")"
    case "$cmd" in
      *"--headless"*|*"--type="*) continue ;;
    esac
    case "$cmd" in
      *"--kiosk"*) kill "$pid" 2>/dev/null || true ;;
    esac
  done
}

# 0 = spusteny novy kiosk, 2 = uz bezi start, 1 = chyba
relaunch_kiosk() {
  if kiosk_script_running; then
    log "start_kiosk.sh uz caka, dalsi start nespustam"
    return 2
  fi
  if systemctl is-active --quiet iot-kiosk-launch.service; then
    log "iot-kiosk-launch uz bezi"
    return 2
  fi
  systemctl reset-failed iot-kiosk-launch.service >/dev/null 2>&1 || true
  log "spustam kiosk"
  systemd-run --collect --quiet \
    --unit=iot-kiosk-launch \
    --uid=pi --gid=pi \
    --working-directory=/home/pi \
    --setenv=HOME=/home/pi \
    --setenv=XDG_RUNTIME_DIR="$RUNTIME_DIR" \
    --setenv=WAYLAND_DISPLAY=wayland-0 \
    --setenv=XDG_SESSION_TYPE=wayland \
    "$KIOSK_SCRIPT"
}

REFUSED_LOG_READY=0

ensure_refused_log() {
  local err
  if (( REFUSED_LOG_READY == 1 )); then
    return 0
  fi
  nft delete table inet hmi >/dev/null 2>&1 || true
  if ! iptables -N HMIREFUSE >/dev/null 2>&1; then
    iptables -F HMIREFUSE >/dev/null 2>&1 || true
  fi
  if ! err="$(iptables -A HMIREFUSE -m socket --nowildcard -j RETURN 2>&1)"; then
    log "kernelovy zapis: ${err}"
    return 1
  fi
  if ! err="$(iptables -A HMIREFUSE -m limit --limit 6/minute --limit-burst 6 -j LOG --log-prefix "HMI-REFUSED " --log-level 4 2>&1)"; then
    log "kernelovy zapis: ${err}"
    return 1
  fi
  local jump
  while IFS= read -r jump; do
    [[ -n "$jump" ]] || continue
    iptables ${jump/-A/-D} >/dev/null 2>&1 || true
  done < <(iptables -S INPUT | grep -- '-j HMIREFUSE' || true)
  if ! err="$(iptables -I INPUT 1 -p tcp --syn -m multiport --dports 80,8000 -j HMIREFUSE 2>&1)"; then
    log "kernelovy zapis: ${err}"
    return 1
  fi
  REFUSED_LOG_READY=1
  log "kernel zapisuje zamietnute spojenia na portoch 80 a 8000"
  return 0
}

ensure_port80() {
  if pgrep -f "$ROOT/scripts/hmi_port80_redirect.py" >/dev/null 2>&1; then
    return 0
  fi
  log "spustam presmerovanie portu 80 na 8000"
  PYTHONUNBUFFERED=1 python3 "$ROOT/scripts/hmi_port80_redirect.py" &
}

check_once() {
  local now uptime_sec http_fails kiosk_fails blank_fails relaunch_fails wayland_fails healthy_since
  now="$(date +%s)"
  uptime_sec="${now}"
  if [[ -r /proc/uptime ]]; then
    uptime_sec="$(awk '{print int($1)}' /proc/uptime)"
  fi

  ensure_refused_log || true
  ensure_port80

  if (( uptime_sec < GRACE_SEC )); then
    log "ochranna doba po starte (${uptime_sec}s < ${GRACE_SEC}s), zatial bez zasahu"
    return 0
  fi

  http_fails="$(read_int "$STATE_DIR/http_fails")"
  kiosk_fails="$(read_int "$STATE_DIR/kiosk_fails")"
  blank_fails="$(read_int "$STATE_DIR/blank_fails")"
  relaunch_fails="$(read_int "$STATE_DIR/relaunch_fails")"
  wayland_fails="$(read_int "$STATE_DIR/wayland_fails")"
  healthy_since="$(read_int "$STATE_DIR/healthy_since")"

  local dashboard_http=0 master_ok=0 session_ok=0 kiosk_ok=0 healthy=1

  if ! service_down iot-master; then
    master_ok=1
  else
    healthy=0
    log "iot-master nebezi, restart sluzby"
    systemctl restart iot-master || log "restart iot-master zlyhal"
  fi

  if service_active iot-dashboard && http_ok; then
    dashboard_http=1
    http_fails=0
  else
    healthy=0
    http_fails=$((http_fails + 1))
    log "dashboard neodpoveda (${http_fails}/${HTTP_FAILS_BEFORE_RESTART})"
    if (( http_fails >= HTTP_FAILS_BEFORE_RESTART )); then
      if service_down mariadb-hot; then
        log "mariadb-hot nebezi, restart sluzby"
        systemctl restart mariadb-hot || log "restart mariadb-hot zlyhal"
        sleep 3
      fi
      log "restart iot-dashboard"
      systemctl restart iot-dashboard || log "restart iot-dashboard zlyhal"
      http_fails=0
      if kiosk_browser_running; then
        log "dashboard bol restartovany, kiosk sa nacita znova"
        kill_kiosk_browser
      fi
    fi
  fi

  if wayland_ok; then
    session_ok=1
    wayland_fails=0
  else
    healthy=0
    wayland_fails=$((wayland_fails + 1))
    log "graficka session nebezi (${wayland_fails})"
    if (( wayland_fails == WAYLAND_FAILS_BEFORE_LIGHTDM )); then
      log "restart lightdm"
      systemctl restart lightdm || log "restart lightdm zlyhal"
    elif (( wayland_fails >= WAYLAND_FAILS_BEFORE_REBOOT )); then
      maybe_reboot "graficka session nenabehla"
      wayland_fails=0
    fi
  fi

  if (( session_ok == 1 )); then
    if kiosk_browser_running; then
      local frame=0
      kiosk_frame_state
      frame=$?
      if (( frame == 0 )); then
        kiosk_ok=1
        kiosk_fails=0
        blank_fails=0
        relaunch_fails=0
      elif (( frame == 1 )); then
        healthy=0
        blank_fails=$((blank_fails + 1))
        log "obraz kiosku je prazdny (${blank_fails}/${KIOSK_FAILS_BEFORE_RELAUNCH})"
        if (( blank_fails >= KIOSK_FAILS_BEFORE_RELAUNCH )); then
          log "kiosk ma prazdny obraz, ukončujem chromium"
          kill_kiosk_browser
          blank_fails=0
          relaunch_fails=$((relaunch_fails + 1))
          if (( relaunch_fails >= RELAUNCH_FAILS_BEFORE_REBOOT )); then
            maybe_reboot "kiosk ostava bez obrazu"
            relaunch_fails=0
          fi
        fi
      else
        log "obraz kiosku sa neda precitat, rozhodujem podla procesu"
        kiosk_ok=1
        kiosk_fails=0
        relaunch_fails=0
      fi
    else
      healthy=0
      kiosk_fails=$((kiosk_fails + 1))
      log "kiosk nebezi (${kiosk_fails}/${KIOSK_FAILS_BEFORE_RELAUNCH})"
      if (( kiosk_fails >= KIOSK_FAILS_BEFORE_RELAUNCH )); then
        relaunch_kiosk
        local relaunch_rc=$?
        kiosk_fails=0
        if (( relaunch_rc != 2 )); then
          if (( relaunch_rc != 0 )); then
            log "spustenie kiosku zlyhalo"
          fi
          relaunch_fails=$((relaunch_fails + 1))
          if (( relaunch_fails >= RELAUNCH_FAILS_BEFORE_REBOOT )); then
            maybe_reboot "kiosk sa po opakovanych pokusoch nespustil"
            relaunch_fails=0
          fi
        fi
      fi
    fi
  fi

  if (( healthy == 1 )); then
    if (( healthy_since == 0 )); then
      healthy_since="$now"
    elif (( now - healthy_since >= HEALTHY_RESET_SEC )); then
      if (( $(read_int "$STATE_DIR/reboot_count") > 0 )); then
        log "system je v poriadku, pocitadlo restartov vynulovane"
      fi
      write_int "$STATE_DIR/reboot_count" 0
    fi
    local last_beat
    last_beat="$(read_int "$STATE_DIR/last_heartbeat")"
    if (( last_beat == 0 || now - last_beat >= HEARTBEAT_SEC )); then
      log "ok: dashboard, master aj kiosk bezia"
      write_int "$STATE_DIR/last_heartbeat" "$now"
    fi
  else
    healthy_since=0
  fi

  write_int "$STATE_DIR/http_fails" "$http_fails"
  write_int "$STATE_DIR/kiosk_fails" "$kiosk_fails"
  write_int "$STATE_DIR/blank_fails" "$blank_fails"
  write_int "$STATE_DIR/relaunch_fails" "$relaunch_fails"
  write_int "$STATE_DIR/wayland_fails" "$wayland_fails"
  write_int "$STATE_DIR/healthy_since" "$healthy_since"
}

if (( ONCE == 1 )); then
  check_once
  exit 0
fi

log "watchdog spusteny"
while true; do
  check_once || log "kontrola skoncila chybou"
  sleep "$CHECK_SEC"
done
