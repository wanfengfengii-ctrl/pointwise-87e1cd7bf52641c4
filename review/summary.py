from dataclasses import dataclass

from review.timeline import ProgramEntry


@dataclass(frozen=True)
class ProgramSummary:
    tick_count: int
    peak: int | None


def summarize_program(entries: list[ProgramEntry]) -> ProgramSummary:
    peak = max((abs(entry.tick.public) for entry in entries), default=None)
    return ProgramSummary(len(entries), peak)
