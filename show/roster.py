from dataclasses import dataclass

from show.errors import BusinessError


@dataclass(frozen=True)
class Roster:
    speakers: tuple[str, str]


def validate_identifier(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise BusinessError(400, 'invalid_identifier', f'{field} needs a nonblank name')
    try:
        value.encode('utf-8')
    except UnicodeEncodeError:
        raise BusinessError(400, 'invalid_identifier', f'{field} needs a UTF-8 name') from None
    return value


def validate_roster(value: object) -> Roster:
    if not isinstance(value, list) or len(value) != 2:
        raise BusinessError(400, 'invalid_roster', 'Supply exactly two different speakers')
    try:
        first, second = (validate_identifier(name, 'speaker') for name in value)
    except BusinessError as error:
        raise BusinessError(400, 'invalid_roster', error.message) from None
    if first == second:
        raise BusinessError(400, 'invalid_roster', 'Supply exactly two different speakers')
    return Roster((first, second))


def require_member(roster: Roster, value: object) -> str:
    speaker = validate_identifier(value, 'speaker')
    if speaker not in roster.speakers:
        raise BusinessError(400, 'unknown_speaker', f'{speaker!r} is not on this show roster')
    return speaker
