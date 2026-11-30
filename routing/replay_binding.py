from dataclasses import dataclass
import json

from routing.retention import GroupRetention


@dataclass(frozen=True)
class ReplayBinding:
    source_tick: int
    source_position: int
    source_revision: int
    policy: str
    retained: GroupRetention

    def routing_payload(self) -> dict:
        return {
            'source_tick': self.source_tick,
            'source_position': self.source_position,
            'source_revision': self.source_revision,
        }

    def air_payload(self) -> dict:
        return {
            'source_tick': self.source_tick,
            'source_position': self.source_position,
            'source_revision': self.source_revision,
            'policy': self.policy,
            'retained': {
                'background': hex(self.retained.background),
                'speakers': {name: hex(value) for name, value in self.retained.speakers},
            },
        }

    def encode(self) -> str:
        # Hex strings keep values beyond the decimal integer digit limit decodable,
        # matching the facts encoding used for per-tick contributions.
        return json.dumps({
            'source_tick': self.source_tick,
            'source_position': self.source_position,
            'source_revision': self.source_revision,
            'policy': self.policy,
            'retained': {
                'background': hex(self.retained.background),
                'speakers': {name: hex(value) for name, value in self.retained.speakers},
            },
        }, separators=(',', ':'))


def decode_replay_binding(encoded: str) -> ReplayBinding:
    raw = json.loads(encoded)
    retained = raw['retained']
    speakers = tuple((name, int(value, 16)) for name, value in retained['speakers'].items())
    return ReplayBinding(
        raw['source_tick'],
        raw['source_position'],
        raw['source_revision'],
        raw['policy'],
        GroupRetention(int(retained['background'], 16), speakers),
    )
