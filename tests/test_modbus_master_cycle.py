import unittest
from unittest.mock import MagicMock, patch

from iot_core.runners import modbus_master


class _Down:

    def ping(self, reconnect=True):

        raise OSError("database down")


class _Device:

    model = "CK-7082E_8CH"
    slave_id = 3

    def __init__(self, result=True):

        self.result = result
        self.calls = 0

    def execute(self, client, db_conn, ts):

        self.calls += 1
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class DatabaseOutageTests(unittest.TestCase):

    def test_failed_reconnect_skips_the_cycle(self):

        device = _Device()
        book = MagicMock()

        with patch.object(modbus_master, "get_connection", side_effect=OSError("down")):
            kept = modbus_master.service_cycle(
                [device], object(), _Down(), book, None, frame_delay_s=0,
            )

        self.assertIsNone(kept)
        self.assertEqual(device.calls, 0)
        book.observe.assert_not_called()

    def test_reconnect_uses_the_new_connection(self):

        device = _Device()
        book = MagicMock()
        fresh = object()

        with patch.object(modbus_master, "get_connection", return_value=fresh):
            kept = modbus_master.service_cycle(
                [device], object(), _Down(), book, None, frame_delay_s=0,
            )

        self.assertIs(kept, fresh)
        self.assertEqual(device.calls, 1)
        book.observe.assert_called_once_with(fresh, None)

    def test_a_failed_poll_leaves_the_bus_open(self):

        device = _Device(result=False)

        with patch.object(modbus_master, "reconnect_client") as reconnect:
            modbus_master.service_cycle(
                [device], object(), _Up(), MagicMock(), None, frame_delay_s=0,
            )

        reconnect.assert_not_called()

    def test_an_unexpected_device_error_reconnects_the_bus(self):

        device = _Device(result=OSError("serial"))

        with patch.object(modbus_master, "reconnect_client") as reconnect:
            modbus_master.service_cycle(
                [device], object(), _Up(), MagicMock(), None, frame_delay_s=0,
            )

        reconnect.assert_called_once()

    def test_a_database_write_error_is_not_a_lost_link(self):

        device = _Device(result=modbus_master.DB_WRITE_FAILED)
        book = MagicMock()

        with patch.object(modbus_master, "reconnect_client") as reconnect:
            modbus_master.service_cycle(
                [device], object(), _Up(), book, None, frame_delay_s=0,
            )

        reconnect.assert_not_called()
        # note_link(...) sa nevolá, takže sa nezvýši fail_streak ani COMM_LOSS.
        book.note_link.assert_not_called()


class _Up:

    def ping(self, reconnect=True):

        return None


class FatalExitTests(unittest.TestCase):

    def test_fatal_error_returns_one(self):

        with patch.object(modbus_master, "main", side_effect=RuntimeError("boom")):
            self.assertEqual(modbus_master.run(), 1)

    def test_keyboard_interrupt_returns_zero(self):

        with patch.object(modbus_master, "main", side_effect=KeyboardInterrupt):
            self.assertEqual(modbus_master.run(), 0)


if __name__ == "__main__":
    unittest.main()
