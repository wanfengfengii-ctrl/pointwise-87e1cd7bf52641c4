from dataclasses import asdict, dataclass
from sqlite3 import Connection, Row

from show.errors import BusinessError


@dataclass(frozen=True)
class ListenReceipt:
    show: str
    request: str
    tick: int
    seat: str
    speaker: str
    sample: int

    def payload(self) -> dict:
        return {**asdict(self), 'receipt': {'show': self.show, 'request': self.request}}


def create_receipt_tables(db: Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS monitor_receipts (
            show TEXT NOT NULL,
            request TEXT NOT NULL,
            tick TEXT NOT NULL,
            seat TEXT NOT NULL,
            speaker TEXT NOT NULL,
            sample INTEGER NOT NULL CHECK (sample BETWEEN -100 AND 100),
            PRIMARY KEY (show, request),
            FOREIGN KEY (show, tick) REFERENCES air_ticks(show, tick),
            FOREIGN KEY (show, seat) REFERENCES monitor_seats(show, seat)
        )
    ''')


def _read_receipt(row: Row) -> ListenReceipt:
    return ListenReceipt(
        row['show'], row['request'], int(row['tick']), row['seat'], row['speaker'], row['sample']
    )


def find_receipt(db: Connection, show: str, request: str) -> ListenReceipt | None:
    row = db.execute('''
        SELECT show, request, tick, seat, speaker, sample FROM monitor_receipts
        WHERE show = ? AND request = ?
    ''', (show, request)).fetchone()
    return None if row is None else _read_receipt(row)


def require_same_request(receipt: ListenReceipt, tick: int, seat: str) -> None:
    if (receipt.tick, receipt.seat) != (tick, seat):
        raise BusinessError(409, 'receipt_conflict', 'The request number already refers to another tick or seat')


def store_receipt(db: Connection, receipt: ListenReceipt) -> None:
    db.execute('''
        INSERT INTO monitor_receipts (show, request, tick, seat, speaker, sample)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (receipt.show, receipt.request, str(receipt.tick), receipt.seat, receipt.speaker, receipt.sample))


def list_receipt_origins(db: Connection, show: str) -> list[ListenReceipt]:
    rows = db.execute('''
        SELECT receipt.show, receipt.request, receipt.tick, receipt.seat, receipt.speaker, receipt.sample
        FROM monitor_receipts AS receipt JOIN air_ticks AS aired USING (show, tick)
        WHERE receipt.show = ? ORDER BY aired.position, receipt.request
    ''', (show,))
    return [_read_receipt(row) for row in rows]


def get_receipt_origin(db: Connection, show: str, request: str) -> ListenReceipt:
    receipt = find_receipt(db, show, request)
    if receipt is None:
        raise LookupError(f'Missing receipt {request!r} for show {show!r}')
    return receipt
