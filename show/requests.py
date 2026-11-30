from dataclasses import dataclass
from sqlite3 import Connection

from show.errors import BusinessError
from show.lifecycle import open_session
from show.roster import Roster, validate_identifier, validate_roster


@dataclass(frozen=True)
class OpenShowRequest:
    show: str
    roster: Roster


def require_fields(payload: object, *names: str) -> None:
    if not isinstance(payload, dict) or payload.keys() != set(names):
        raise BusinessError(400, 'invalid_fields', 'Expected fields: ' + ', '.join(names))


def validate_tick_number(value: object) -> int:
    if type(value) is not int or value < 0:
        raise BusinessError(400, 'invalid_tick', 'tick needs a nonnegative integer')
    return value


def parse_open_show(payload: dict) -> OpenShowRequest:
    require_fields(payload, 'show', 'speakers')
    return OpenShowRequest(
        validate_identifier(payload['show'], 'show'), validate_roster(payload['speakers'])
    )


def parse_show_reference(payload: dict) -> str:
    require_fields(payload, 'show')
    return validate_identifier(payload['show'], 'show')


def open_show_request(db: Connection, payload: dict) -> dict:
    request = parse_open_show(payload)
    return open_session(db, request.show, request.roster).payload()
