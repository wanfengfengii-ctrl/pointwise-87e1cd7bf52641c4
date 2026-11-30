from routing.channels import Channel
from show.errors import BusinessError


def validate_main_group(definitions: list[dict]) -> frozenset[str]:
    enabled = set()
    for channel in definitions:
        flag = channel['enabled']
        name = channel['name']
        if type(flag) is not bool:
            raise BusinessError(400, 'invalid_group', f'Channel {name!r} needs a boolean enabled flag')
        if flag:
            enabled.add(name)
    return frozenset(enabled)


def active_channels(channels: tuple[Channel, ...]) -> tuple[Channel, ...]:
    return tuple(channel for channel in channels if channel.enabled)
