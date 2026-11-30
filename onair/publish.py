from sqlite3 import Connection

from onair.facts import encode_mix_facts
from onair.inputs import validate_tick_input
from onair.mix import clamp_sample, mix_tick
from onair.reads import PublishedTick, get_published_tick, latest_published_position
from routing.scenes import get_active_scene
from show.errors import BusinessError
from show.lifecycle import require_open_session
from show.requests import require_fields, validate_tick_number
from show.roster import validate_identifier


def create_air_tables(db: Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS air_ticks (
            show TEXT NOT NULL,
            tick TEXT NOT NULL,
            position INTEGER NOT NULL CHECK (position > 0),
            revision INTEGER NOT NULL,
            public INTEGER NOT NULL CHECK (public BETWEEN -100 AND 100),
            facts TEXT NOT NULL,
            replay TEXT,
            PRIMARY KEY (show, tick),
            UNIQUE (show, position),
            FOREIGN KEY (show, revision) REFERENCES routing_revisions(show, revision)
        )
    ''')
    existing = {row['name'] for row in db.execute('PRAGMA table_info(air_ticks)')}
    if 'replay' not in existing:
        db.execute('ALTER TABLE air_ticks ADD COLUMN replay TEXT')


def publish_tick(db: Connection, payload: dict) -> dict:
    require_fields(payload, 'show', 'tick', 'samples')
    show = validate_identifier(payload['show'], 'show')
    tick = validate_tick_number(payload['tick'])
    require_open_session(db, show)
    if get_published_tick(db, show, tick) is not None:
        raise BusinessError(409, 'tick_exists', 'This tick is already on air')
    scene = get_active_scene(db, show)
    if scene is None:
        raise BusinessError(409, 'no_routing', 'Activate a routing configuration before publishing')
    input_tick = validate_tick_input(payload['samples'], scene)
    facts = mix_tick(scene, input_tick)
    position = (latest_published_position(db, show) or 0) + 1
    replay = scene.replay
    published = PublishedTick(
        show, tick, position, scene.revision, clamp_sample(facts.total), replay
    )
    db.execute('''
        INSERT INTO air_ticks (show, tick, position, revision, public, facts, replay)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (
        show, str(tick), position, scene.revision, published.public,
        encode_mix_facts(facts), None if replay is None else replay.encode(),
    ))
    return published.payload()
