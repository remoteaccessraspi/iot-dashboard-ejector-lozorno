import sys
import time
from datetime import datetime

from iot_core.alarms.book import AlarmBook, SqlRepo
from iot_core.core.config import load_config
from iot_core.hmi.session import idle_seconds
from iot_core.mail.alarm_mail import schedule_alarm_mail
from iot_core.db.connection import get_connection
from iot_core.modbus.client import timeout_sec, wait_for_client

from iot_core.devices.base_device import DB_WRITE_FAILED
from iot_core.devices.ck_3083es_8ch import Ck3083es8chDevice
from iot_core.devices.ck_7082e_8ch import Ck7082e8chDevice
from iot_core.devices.invt_gd20 import InvtGd20Device
from iot_core.devices.em2rs_556 import Em2rs556Device, attach_boot


# --------------------------------------------------
# CONNECTION HELPERS
# --------------------------------------------------

# Výpadok týchto dvoch zakáže štart meniča: bez INVT sa nedá zastaviť,
# bez prúdovej slučky nie je vidno p_gen_prim.
_LINK = {
    "CK-3083ES_8CH": ("ck_3083es", False),
    "CK-7082E_8CH": ("ck_7082e", True),
    "INVT GD20": ("invt_gd20", True),
    "EM2RS-556": ("em2rs_556", False),
}


def alarm_book(cfg):

    alarms = cfg.get("alarms") or {}
    channels = alarms.get("loop_channels") or (6, 7, 8)
    gd20_cfg = cfg.get("invt_gd20") or {}
    em2rs_cfg = cfg.get("em2rs_556") or {}
    trim = ((em2rs_cfg.get("valve") or {}).get("p7_trim") or {})
    stability = gd20_cfg.get("stability") or {}

    return AlarmBook(
        SqlRepo(
            gd20_id=gd20_cfg.get("slave_id", 100),
            em2rs_id=em2rs_cfg.get("slave_id", 31),
        ),
        comm_fails=int(alarms.get("comm_fail_cycles", 3)),
        loop_low=float(alarms.get("loop_low_ma", 3.5)),
        loop_high=float(alarms.get("loop_high_ma", 21.0)),
        channels=tuple(int(channel) for channel in channels),
        loop_max_age_s=float(alarms.get("loop_max_age_s", 10)),
        ready_max_age_s=float(alarms.get("ready_max_age_s", 10)),
        cavitation_max_age_s=float(alarms.get("cavitation_max_age_s", 15)),
        cavitation_arm_lookback_s=float(alarms.get("cavitation_arm_lookback_s", 3 * 3600)),
        cavitation=gd20_cfg.get("cavitation"),
        notifier=schedule_alarm_mail,
        temperature={
            "enabled": True,
            "stop_hold_s": ((cfg.get("ck_3083es_8ch") or {}).get("start") or {}).get("stop_hold_s", 15),
            "start_hold_s": ((cfg.get("ck_3083es_8ch") or {}).get("start") or {}).get("hold_s", 120),
            "channels": cfg.get("channels") or {},
        },
        valve=em2rs_cfg.get("valve"),
        invt_tolerance_kpa=float(trim.get("invt_tolerance_kpa", 50)),
        invt_stability_max_age_s=float(stability.get("max_age_s", 10)),
        service_idle_s=idle_seconds((cfg.get("hmi") or {}).get("service_idle_min", 30)),
    )


def note_link(book, db_conn, device, ok, ts):

    spec = _LINK.get(getattr(device, "model", None))

    if spec is None:
        return

    source, inhibit = spec

    try:
        book.note_link(db_conn, source, device.slave_id, ok, inhibit, ts)
    except Exception as e:
        print("alarm link:", e)


def reconnect_client(client):

    for attempt in range(3):

        try:

            print(f"Modbus reconnect attempt {attempt+1}")

            client.close()
            time.sleep(0.3)

            if client.connect():

                print("Modbus reconnect OK")
                return True

        except Exception as e:

            print("Reconnect error:", e)

        time.sleep(0.5)

    print("Modbus reconnect FAILED")
    return False


def reopen_db(db_conn):

    try:
        db_conn.ping(reconnect=True)
        return db_conn
    except Exception:
        print("Database reconnect")

    try:
        return get_connection()
    except Exception as e:
        print("Database reconnect failed:", e)
        return None


def service_cycle(devices, client, db_conn, book, ts, frame_delay_s=0.03):

    db_conn = reopen_db(db_conn)

    if db_conn is None:
        return None

    for device in devices:

        name = getattr(device, "model", device.__class__.__name__)

        start = time.monotonic()

        try:

            print(f"Polling {name}")

            result = device.execute(client, db_conn, ts)
            latency = (time.monotonic() - start) * 1000

            # Chyba zápisu do DB nie je výpadok zbernice: COMM_LOSS by klámalo.
            if result is DB_WRITE_FAILED:
                print(f"{name} DB WRITE FAILED {latency:.1f} ms")
            elif result is True:
                note_link(book, db_conn, device, True, ts)
                print(f"{name} OK {latency:.1f} ms")
            else:
                note_link(book, db_conn, device, False, ts)
                print(f"{name} FAIL {latency:.1f} ms")

        except Exception as e:

            latency = (time.monotonic() - start) * 1000

            print(f"{name} ERROR {latency:.1f} ms -> {e}")
            note_link(book, db_conn, device, False, ts)

            reconnect_client(client)

        time.sleep(frame_delay_s)

    try:
        book.observe(db_conn, ts)
    except Exception as e:
        print("alarm observe:", e)

    return db_conn


# --------------------------------------------------
# MAIN
# --------------------------------------------------

def main():

    cfg = load_config()

    modbus_cfg = cfg["modbus"]

    db_conn = get_connection()

    client = wait_for_client(retry_sec=5.0)

    timeout = timeout_sec(modbus_cfg)

    if hasattr(client, "timeout"):
        client.timeout = timeout

    print("Modbus timeout:", timeout)

    # --------------------------------------------------
    # DEVICE CONFIG
    # --------------------------------------------------

    slaves_cfg = modbus_cfg["slaves"]

    ck_3083es = Ck3083es8chDevice(
        slave_id=slaves_cfg[Ck3083es8chDevice.model],
        reg_cfg=modbus_cfg["registers"][Ck3083es8chDevice.model]
    )

    ck_7082e = Ck7082e8chDevice(
        slave_id=slaves_cfg[Ck7082e8chDevice.model],
        reg_cfg=modbus_cfg["registers"][Ck7082e8chDevice.model],
        conversion_cfg=cfg["conversion"],
        low_ma=float((cfg.get("alarms") or {}).get("loop_low_ma", 3.5)),
    )

    # --------------------------------------------------
    # POLL ORDER
    # --------------------------------------------------

    devices = [
        ck_3083es,
        ck_7082e,
    ]

    gd20_cfg = cfg.get("invt_gd20") or {}

    if gd20_cfg.get("enabled"):
        devices.append(
            InvtGd20Device(
                slave_id=int(gd20_cfg["slave_id"]),
                device_cfg=gd20_cfg,
            )
        )

    em2rs_cfg = cfg.get("em2rs_556") or {}

    if em2rs_cfg.get("enabled"):
        em2rs = Em2rs556Device(
            slave_id=int(em2rs_cfg["slave_id"]),
            device_cfg=em2rs_cfg,
        )
        attach_boot(em2rs)
        stability = (gd20_cfg.get("stability") or {})
        trim = ((em2rs_cfg.get("valve") or {}).get("p7_trim") or {})
        if gd20_cfg.get("enabled"):
            em2rs.note_gd20(
                int(gd20_cfg.get("slave_id", 100)),
                trim.get("invt_tolerance_kpa"),
                stability.get("max_age_s", 10),
                lost_after_s=int((cfg.get("alarms") or {}).get("comm_fail_cycles", 3))
                * float(modbus_cfg["poll_period_s"]),
                running_values=(
                    ((gd20_cfg.get("monitoring") or {}).get("status_word") or {}).get(
                        "running_values"
                    )
                    or (1, 2)
                ),
            )
        devices.append(em2rs)

    print(
        f"Modbus Master started "
        f"({Ck3083es8chDevice.model}={slaves_cfg[Ck3083es8chDevice.model]}, "
        f"{Ck7082e8chDevice.model}={slaves_cfg[Ck7082e8chDevice.model]}, "
        f"GD20={gd20_cfg.get('slave_id') if gd20_cfg.get('enabled') else 'off'}, "
        f"EM2RS={em2rs_cfg.get('slave_id') if em2rs_cfg.get('enabled') else 'off'})"
    )

    print("Devices:", [getattr(d, "model", d.__class__.__name__) for d in devices])

    # --------------------------------------------------
    # POLL PARAMETERS
    # --------------------------------------------------

    PERIOD = float(modbus_cfg["poll_period_s"])
    FRAME_DELAY = 0.03

    print("Poll period:", PERIOD, "s")

    book = alarm_book(cfg)

    for device in devices:

        if isinstance(device, InvtGd20Device):

            try:
                device.apply_setup(client, frame_delay_s=FRAME_DELAY)
            except Exception as e:
                print("GD20 setup failed:", e)

            time.sleep(FRAME_DELAY)

        if isinstance(device, Em2rs556Device):

            try:
                device.apply_setup(client, frame_delay_s=FRAME_DELAY)
            except Exception as e:
                print("EM2RS setup failed:", e)

            time.sleep(FRAME_DELAY)

    # --------------------------------------------------
    # MAIN LOOP
    # --------------------------------------------------

    while True:

        cycle_start = time.monotonic()

        # spoločný timestamp pre všetky zariadenia
        ts = datetime.now().replace(microsecond=0)

        db_conn = service_cycle(devices, client, db_conn, book, ts, FRAME_DELAY)

        # -------------------------------
        # STABLE CYCLE TIMING
        # -------------------------------

        elapsed = time.monotonic() - cycle_start

        sleep_time = PERIOD - elapsed

        if sleep_time > 0:
            time.sleep(sleep_time)
        else:
            print("Cycle overrun:", round(-sleep_time, 3), "s")


# --------------------------------------------------
# ENTRY POINT
# --------------------------------------------------

def run():

    try:
        main()

    except KeyboardInterrupt:
        print("Modbus master stopped")
        return 0

    except Exception as e:
        print("Fatal error:", e)
        return 1

    return 0


if __name__ == "__main__":

    sys.exit(run())