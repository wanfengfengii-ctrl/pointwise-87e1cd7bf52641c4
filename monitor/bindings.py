from sqlite3 import Connection

from monitor.seats import SeatBinding, save_binding
from show.lifecycle import require_session
from show.requests import require_fields
from show.roster import require_member, validate_identifier


def bind_seat(db: Connection, payload: dict) -> dict:
    require_fields(payload, 'show', 'seat', 'speaker')
    show = validate_identifier(payload['show'], 'show')
    seat = validate_identifier(payload['seat'], 'seat')
    session = require_session(db, show)
    speaker = require_member(session.roster, payload['speaker'])
    binding = SeatBinding(show, seat, speaker)
    save_binding(db, binding)
    return binding.payload()
