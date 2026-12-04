import unittest

from iot_core.runners import archive_sync


class _Cursor:

    def __init__(self, conn):

        self.conn = conn
        self.result = []

    def __enter__(self):

        return self

    def __exit__(self, exc_type, exc, tb):

        return False

    def execute(self, sql, params=None):

        sql = " ".join(sql.split())
        self.conn.log.append(sql)

        if sql.startswith("SHOW COLUMNS"):
            self.result = [{"Field": name} for name in self.conn.columns]
        elif sql.startswith("SELECT *"):
            self.result = list(self.conn.rows)
        else:
            self.result = []

    def executemany(self, sql, values):

        self.conn.log.append(" ".join(sql.split()))
        self.conn.written.extend(values)

    def fetchall(self):

        return self.result


class _Conn:

    def __init__(self, rows=(), columns=("code", "source", "device_id")):

        self.rows = list(rows)
        self.columns = list(columns)
        self.log = []
        self.written = []

    def cursor(self):

        return _Cursor(self)


class CopyStateTest(unittest.TestCase):

    def test_closed_alarm_disappears_from_the_archive(self):

        hot = _Conn(rows=[])
        archive = _Conn()

        copied = archive_sync.copy_state(hot, archive, "alarm_state")

        self.assertEqual(copied, 0)
        self.assertIn("DELETE FROM `alarm_state`", archive.log)

    def test_alarm_snapshot_is_replaced_before_the_insert(self):

        row = {"code": "CAVITATION", "source": "invt_gd20", "device_id": 100}
        hot = _Conn(rows=[row])
        archive = _Conn()

        archive_sync.copy_state(hot, archive, "alarm_state")

        delete = archive.log.index("DELETE FROM `alarm_state`")
        insert = next(i for i, sql in enumerate(archive.log) if sql.startswith("INSERT"))
        self.assertLess(delete, insert)
        self.assertEqual(archive.written, [("CAVITATION", "invt_gd20", 100)])

    def test_other_state_tables_are_only_upserted(self):

        hot = _Conn(rows=[{"parameter": "gd20_run", "value": "0"}], columns=("parameter", "value"))
        archive = _Conn(columns=("parameter", "value"))

        archive_sync.copy_state(hot, archive, "control_state")

        self.assertFalse(any(sql.startswith("DELETE") for sql in archive.log))


if __name__ == "__main__":
    unittest.main()
