from dataclasses import dataclass

from routing.groups import active_channels
from routing.scenes import RoutingScene
from show.errors import BusinessError


@dataclass(frozen=True)
class TickInput:
    samples: dict[str, int]


def validate_tick_input(samples: object, scene: RoutingScene) -> TickInput:
    if not isinstance(samples, dict):
        raise BusinessError(400, 'invalid_samples', 'samples needs a JSON object')
    known = {channel.name for channel in scene.channels}
    for name, value in samples.items():
        if name not in known:
            raise BusinessError(400, 'unknown_channel', f'Channel {name!r} is not configured')
        if type(value) is not int:
            raise BusinessError(400, 'invalid_sample', f'Channel {name!r} needs an integer sample')
    required = {channel.name for channel in active_channels(scene.channels)}
    if missing := required.difference(samples):
        names = ', '.join(repr(name) for name in sorted(missing))
        raise BusinessError(400, 'missing_samples', f'Missing enabled channels: {names}')
    return TickInput(dict(samples))
