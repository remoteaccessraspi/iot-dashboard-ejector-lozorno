#!/bin/bash
# Beží na počítači mimo Pi. Overí HMI na adrese, ktorú otvára prehliadač,
# a keď stránka neodpovie, cez SSH reštartuje len iot-dashboard.
# Pi vlastnú Tailscale adresu vidí lokálne, preto tento výpadok sám nespozná.
set -u

URL="${HMI_URL:-http://100.126.38.37:8000/}"
API="${HMI_API:-http://100.126.38.37:8000/api/latest}"
SSH_TARGET="${HMI_SSH:-pi@100.126.38.37}"
STATE_DIR="${HMI_WATCH_STATE:-${HOME}/.cache/hmi-external-watch}"
FAILS_BEFORE="${HMI_FAILS_BEFORE:-3}"
COOLDOWN_SEC="${HMI_RESTART_COOLDOWN_SEC:-600}"

mkdir -p "$STATE_DIR"

read_int() {
  if [[ -f "$1" ]]; then
    cat "$1" 2>/dev/null || echo 0
  else
    echo 0
  fi
}

page_ok() {
  curl -fsS --max-time 5 -o /dev/null "$URL" \
    && curl -fsS --max-time 5 -o /dev/null "$API"
}

log() {
  echo "$(date '+%Y-%m-%d %H:%M:%S') $*"
}

fails="$(read_int "$STATE_DIR/fails")"
last="$(read_int "$STATE_DIR/last_restart")"
now="$(date +%s)"

if page_ok; then
  if (( fails > 0 )); then
    log "stranka odpoveda, pocitadlo zlyhani vynulovane"
  fi
  echo 0 > "$STATE_DIR/fails"
  exit 0
fi

fails=$((fails + 1))
echo "$fails" > "$STATE_DIR/fails"
log "stranka nedostupna (${fails}/${FAILS_BEFORE}): ${URL}"

if (( fails < FAILS_BEFORE )); then
  exit 0
fi

if (( last > 0 && now - last < COOLDOWN_SEC )); then
  log "restart dashboardu odlozeny, posledny bol pred $((now - last)) s"
  exit 0
fi

log "restart iot-dashboard cez ${SSH_TARGET}"
if ssh -o BatchMode=yes -o ConnectTimeout=8 "$SSH_TARGET" \
  sudo systemctl restart iot-dashboard; then
  echo "$now" > "$STATE_DIR/last_restart"
  echo 0 > "$STATE_DIR/fails"
  log "iot-dashboard restartovany"
  exit 0
fi

log "restart iot-dashboard zlyhal"
exit 1
