from sqlite3 import Connection, Row

from onair.reads import get_monitor_facts
from routing.replay_binding import ReplayBinding
from routing.retention import REPLAY_POLICY, retain_groups
from show.errors import BusinessError
from show.requests import validate_tick_number
from show.roster import Roster


def _source_row(db: Connection, show: str, tick: int) -> Row | None:
    return db.execute('''
        SELECT tick, position, revision, public, replay FROM air_ticks
        WHERE show = ? AND tick = ?
    ''', (show, str(tick))).fetchone()


def build_replay_binding(db: Connection, show: str, roster: Roster, replay_field: object) -> ReplayBinding:
    if not isinstance(replay_field, dict) or set(replay_field) != {'source_tick'}:
        raise BusinessError(400, 'invalid_fields', "replay needs exactly the field 'source_tick'")
    source_tick = validate_tick_number(replay_field['source_tick'])
    row = _source_row(db, show, source_tick)
    if row is None:
        raise BusinessError(404, 'tick_not_published', 'The replay source tick has no formal publication')
    if row['replay'] is not None:
        raise BusinessError(409, 'source_tick_is_replay', 'The source tick itself is a replay tick')
    facts = get_monitor_facts(db, show, source_tick)
    retention = retain_groups(facts, roster.speakers, row['public'])
    return ReplayBinding(
        source_tick, row['position'], row['revision'], REPLAY_POLICY, retention
    )


def replay_sends(binding: ReplayBinding) -> tuple[tuple[str, str | None, int], ...]:
    background, speakers = binding.retained.background, binding.retained.speakers
    return (
        (f'replay:{binding.source_tick}:background', None, background),
        *[
            (f'replay:{binding.source_tick}:speaker:{name}', name, value)
            for name, value in speakers
        ],
    )
