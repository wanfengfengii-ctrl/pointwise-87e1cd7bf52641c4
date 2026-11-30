from dataclasses import dataclass
from sqlite3 import Connection

from show.lifecycle import require_session


@dataclass(frozen=True)
class Closeout:
    show: str
    final_position: int | None


def close_session(db: Connection, show: str, final_position: int | None) -> Closeout:
    session = require_session(db, show)
    if session.closed:
        return Closeout(show, session.final_position)
    db.execute(
        'UPDATE shows SET closed = 1, final_position = ? WHERE show = ?',
        (final_position, show),
    )
    return Closeout(show, final_position)
