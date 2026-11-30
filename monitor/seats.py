from dataclasses import asdict, dataclass
from sqlite3 import Connection


@dataclass(frozen=True)
class SeatBinding:
    show: str
    seat: str
    speaker: str

    def payload(self) -> dict:
        return asdict(self)


def create_seat_tables(db: Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS monitor_seats (
            show TEXT NOT NULL REFERENCES shows(show),
            seat TEXT NOT NULL,
            speaker TEXT NOT NULL,
            PRIMARY KEY (show, seat)
        )
    ''')


def get_binding(db: Connection, show: str, seat: str) -> SeatBinding | None:
    row = db.execute(
        'SELECT speaker FROM monitor_seats WHERE show = ? AND seat = ?', (show, seat)
    ).fetchone()
    return None if row is None else SeatBinding(show, seat, row['speaker'])


def save_binding(db: Connection, binding: SeatBinding) -> None:
    db.execute('''
        INSERT INTO monitor_seats (show, seat, speaker) VALUES (?, ?, ?)
        ON CONFLICT(show, seat) DO UPDATE SET speaker = excluded.speaker
    ''', (binding.show, binding.seat, binding.speaker))
