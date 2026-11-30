from dataclasses import dataclass
from sqlite3 import Connection

from onair.reads import PublishedTick, list_published_ticks
from routing.scenes import RoutingScene, get_scene_revision


@dataclass(frozen=True)
class ProgramEntry:
    tick: PublishedTick
    scene: RoutingScene

    def payload(self) -> dict:
        return {**self.tick.payload(), 'channels': self.scene.payload()['channels']}


def load_program_timeline(db: Connection, show: str, through: int | None) -> list[ProgramEntry]:
    scenes: dict[int, RoutingScene] = {}
    entries = []
    for tick in list_published_ticks(db, show, through):
        if tick.revision not in scenes:
            scenes[tick.revision] = get_scene_revision(db, show, tick.revision)
        entries.append(ProgramEntry(tick, scenes[tick.revision]))
    return entries
