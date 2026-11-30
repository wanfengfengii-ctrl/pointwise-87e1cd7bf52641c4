from dataclasses import dataclass

from show.errors import BusinessError
from show.requests import require_fields
from show.roster import Roster, require_member, validate_identifier


@dataclass(frozen=True)
class Channel:
    name: str
    speaker: str | None
    enabled: bool
    gain: int


def validate_channels(value: object, roster: Roster) -> dict[str, str | None]:
    if not isinstance(value, list) or not value:
        raise BusinessError(400, 'invalid_channels', 'Supply a nonempty list of channel definitions')
    owners = {}
    for channel in value:
        require_fields(channel, 'name', 'speaker', 'enabled', 'gain')
        name = validate_identifier(channel['name'], 'channel name')
        if name in owners:
            raise BusinessError(400, 'duplicate_channel', f'Channel {name!r} appears more than once')
        owner = channel['speaker']
        owners[name] = None if owner is None else require_member(roster, owner)
    return owners
