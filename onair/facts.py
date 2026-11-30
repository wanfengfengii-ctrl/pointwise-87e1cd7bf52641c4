from collections.abc import Iterable
from dataclasses import dataclass
import json


@dataclass(frozen=True)
class SendContribution:
    name: str
    speaker: str | None
    value: int


@dataclass(frozen=True)
class MixFacts:
    contributions: tuple[SendContribution, ...]
    total: int


def freeze_mix_facts(contributions: Iterable[SendContribution]) -> MixFacts:
    sends = tuple(contributions)
    return MixFacts(sends, sum(send.value for send in sends))


def encode_mix_facts(facts: MixFacts) -> str:
    # A product can exceed both SQLite's integer range and the decimal JSON digit limit.
    return json.dumps({
        'total': hex(facts.total),
        'sends': [[send.name, send.speaker, hex(send.value)] for send in facts.contributions],
    }, separators=(',', ':'))


def decode_mix_facts(encoded: str) -> MixFacts:
    raw = json.loads(encoded)
    sends = tuple(
        SendContribution(name, speaker, int(value, 16)) for name, speaker, value in raw['sends']
    )
    return MixFacts(sends, int(raw['total'], 16))
