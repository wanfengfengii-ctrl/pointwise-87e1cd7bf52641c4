from dataclasses import dataclass
from sqlite3 import Connection

from show.errors import BusinessError
from show.roster import Roster


@dataclass(frozen=True)
class Session:
    show: str
    roster: Roster
    closed: bool
    final_position: int | None

    def payload(self) -> dict:
        return {
            'show': self.show,
            'speakers': list(self.roster.speakers),
            'state': 'closed' if self.closed else 'open',
        }


def create_session_tables(db: Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS shows (
            show TEXT PRIMARY KEY,
            speaker_a TEXT NOT NULL,
            speaker_b TEXT NOT NULL CHECK (speaker_a <> speaker_b),
            closed INTEGER NOT NULL DEFAULT 0 CHECK (closed IN (0, 1)),
            final_position INTEGER CHECK (final_position > 0),
            CHECK (closed = 1 OR final_position IS NULL)
        )
    ''')


def _find_session(db: Connection, show: str) -> Session | None:
    row = db.execute(
        'SELECT speaker_a, speaker_b, closed, final_position FROM shows WHERE show = ?',
        (show,),
    ).fetchone()
    if row is None:
        return None
    roster = Roster((row['speaker_a'], row['speaker_b']))
    return Session(show, roster, bool(row['closed']), row['final_position'])


def open_session(db: Connection, show: str, roster: Roster) -> Session:
    if _find_session(db, show) is not None:
        raise BusinessError(409, 'show_exists', 'This show number is already in use')
    db.execute(
        'INSERT INTO shows (show, speaker_a, speaker_b) VALUES (?, ?, ?)',
        (show, *roster.speakers),
    )
    return Session(show, roster, False, None)


def require_session(db: Connection, show: str) -> Session:
    session = _find_session(db, show)
    if session is None:
        raise BusinessError(404, 'show_not_found', 'The show does not exist')
    return session


def require_open_session(db: Connection, show: str) -> Session:
    session = require_session(db, show)
    if session.closed:
        raise BusinessError(409, 'show_closed', 'The show is closed to new ticks')
    return session
