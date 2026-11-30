from dataclasses import asdict, dataclass
import json
from sqlite3 import Connection, Row

from routing.channels import Channel, validate_channels
from routing.gain import validate_gain
from routing.groups import validate_main_group
from show.lifecycle import require_session
from show.requests import require_fields
from show.roster import validate_identifier


@dataclass(frozen=True)
class RoutingScene:
    show: str
    revision: int
    channels: tuple[Channel, ...]

    def payload(self) -> dict:
        return {
            'show': self.show,
            'revision': self.revision,
            'channels': [asdict(channel) for channel in self.channels],
        }


def create_routing_tables(db: Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS routing_revisions (
            show TEXT NOT NULL REFERENCES shows(show),
            revision INTEGER NOT NULL CHECK (revision > 0),
            channels TEXT NOT NULL,
            PRIMARY KEY (show, revision)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS active_routing (
            show TEXT PRIMARY KEY,
            revision INTEGER NOT NULL,
            FOREIGN KEY (show, revision) REFERENCES routing_revisions(show, revision)
        )
    ''')


def _decode_scene(row: Row) -> RoutingScene:
    channels = tuple(Channel(**definition) for definition in json.loads(row['channels']))
    return RoutingScene(row['show'], row['revision'], channels)


def get_active_scene(db: Connection, show: str) -> RoutingScene | None:
    row = db.execute('''
        SELECT revisions.show, revisions.revision, revisions.channels
        FROM active_routing AS active
        JOIN routing_revisions AS revisions USING (show, revision)
        WHERE active.show = ?
    ''', (show,)).fetchone()
    return None if row is None else _decode_scene(row)


def get_scene_revision(db: Connection, show: str, revision: int) -> RoutingScene:
    row = db.execute('''
        SELECT show, revision, channels FROM routing_revisions
        WHERE show = ? AND revision = ?
    ''', (show, revision)).fetchone()
    if row is None:
        raise LookupError(f'Missing routing revision {revision} for show {show!r}')
    return _decode_scene(row)


def activate_scene(db: Connection, payload: dict) -> dict:
    require_fields(payload, 'show', 'channels')
    show = validate_identifier(payload['show'], 'show')
    session = require_session(db, show)
    definitions = payload['channels']
    owners = validate_channels(definitions, session.roster)
    main = validate_main_group(definitions)
    channels = tuple(
        Channel(row['name'], owners[row['name']], row['name'] in main, validate_gain(row['gain']))
        for row in definitions
    )

    previous = db.execute('SELECT revision FROM active_routing WHERE show = ?', (show,)).fetchone()
    revision = 1 if previous is None else previous['revision'] + 1
    scene = RoutingScene(show, revision, channels)
    result = scene.payload()
    db.execute('''
        INSERT INTO routing_revisions (show, revision, channels) VALUES (?, ?, ?)
    ''', (show, revision, json.dumps(result['channels'])))
    db.execute('''
        INSERT INTO active_routing (show, revision) VALUES (?, ?)
        ON CONFLICT(show) DO UPDATE SET revision = excluded.revision
    ''', (show, revision))
    return result
