#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
UNIT_DIR=/etc/systemd/system

if [[ ! -f "$UNIT_DIR/mariadb-hot.service" ]]; then
  echo "Chýba mariadb-hot. Najprv spusti: sudo $ROOT/scripts/install_mariadb_hot.sh" >&2
  exit 1
fi

echo "Installing systemd units from $ROOT/systemd ..."

sudo cp "$ROOT/systemd/iot-master.service" "$UNIT_DIR/"
sudo cp "$ROOT/systemd/iot-converter.service" "$UNIT_DIR/"
sudo cp "$ROOT/systemd/iot-dashboard.service" "$UNIT_DIR/"
sudo cp "$ROOT/systemd/iot-kiosk-watchdog.service" "$UNIT_DIR/"
sudo cp "$ROOT/systemd/iot-db-archive.service" "$UNIT_DIR/"
sudo cp "$ROOT/systemd/iot-db-warm.service" "$UNIT_DIR/"

sudo systemctl daemon-reload
sudo systemctl enable iot-db-warm
sudo systemctl disable --now relay-engine || true
# Archív v tej istej transakcii, aby štartoval až po warm backfille.
sudo systemctl enable --now iot-dashboard iot-master iot-db-archive iot-kiosk-watchdog
sudo systemctl disable --now iot-converter || true

echo
echo "Status:"
systemctl --no-pager --full status mariadb-hot iot-db-warm iot-db-archive iot-dashboard iot-master iot-kiosk-watchdog iot-converter || true
