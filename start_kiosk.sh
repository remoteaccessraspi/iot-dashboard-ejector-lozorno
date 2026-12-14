#!/usr/bin/env bash
set -u

URL="${HMI_URL:-http://localhost:8000}"
CHROMIUM_BIN="${CHROMIUM_BIN:-chromium}"
LOCK_FILE="/tmp/iot-hmi-kiosk.lock"
RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-0}"
WAYLAND_SOCK="${RUNTIME_DIR}/${WAYLAND_DISPLAY}"
CHROMIUM_LOG="${RUNTIME_DIR}/iot-hmi-chromium.log"

export XDG_RUNTIME_DIR="$RUNTIME_DIR"
export WAYLAND_DISPLAY
export XDG_SESSION_TYPE=wayland
# Pri štarte plochy create_xauth zmaže .Xauthority a Xwayland spadne.
# Chromium, ktorý sa naň stihol pripojiť, príde o sieťovú službu a stránku už nenačíta.
unset DISPLAY

exec 9>"$LOCK_FILE"
if ! flock -n 9; then
  echo "kiosk uz bezi"
  exit 0
fi

wait_for_session() {
  local i
  echo "cakam na wayland ${WAYLAND_SOCK}"
  for i in $(seq 1 60); do
    if [[ -S "$WAYLAND_SOCK" ]] && pgrep -x labwc >/dev/null 2>&1; then
      break
    fi
    sleep 1
  done
  echo "cakam na portal a koniec pripravy X"
  for i in $(seq 1 30); do
    if systemctl --user is-active --quiet xdg-desktop-portal.service \
      && ! pgrep -f '[c]reate_xauth' >/dev/null 2>&1; then
      break
    fi
    sleep 1
  done
  sleep 2
}

page_connected() {
  ss -H -tpn dst 127.0.0.1:8000 2>/dev/null | grep -q chromium
}

launch_chromium() {
  local pid i
  : >"$CHROMIUM_LOG"
  echo "spustam chromium"
  "$CHROMIUM_BIN" \
    --kiosk \
    --incognito \
    --noerrdialogs \
    --disable-infobars \
    --disable-session-crashed-bubble \
    --disable-restore-session-state \
    --check-for-update-interval=31536000 \
    --password-store=basic \
    --use-mock-keychain \
    --ozone-platform=wayland \
    --no-proxy-server \
    "$URL" >>"$CHROMIUM_LOG" 2>&1 &
  pid=$!
  for i in $(seq 1 20); do
    if ! kill -0 "$pid" 2>/dev/null; then
      wait "$pid" || true
      return
    fi
    if page_connected; then
      wait "$pid" || true
      return
    fi
    sleep 1
  done
  if grep -q "Network service crashed" "$CHROMIUM_LOG"; then
    echo "sietova sluzba chromium spadla pred nacitanim stranky, spustam znova"
    kill "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
    return
  fi
  wait "$pid" || true
}

while true; do
  wait_for_session
  echo "cakam na dashboard ${URL}"
  until curl -fsS --max-time 3 "$URL" >/dev/null 2>&1; do
    sleep 2
  done
  launch_chromium
  echo "chromium skoncil, novy start o 3 s"
  sleep 3
done
