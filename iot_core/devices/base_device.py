# Zápis do DB zlyhal po úspešnom čítaní zbernice. Nie je to COMM_LOSS.
DB_WRITE_FAILED = "db_write_failed"


class BaseDevice:

    def __init__(self, slave_id: int):
        self.slave_id = slave_id

    def execute(self, client, db_conn, ts):
        raise NotImplementedError
