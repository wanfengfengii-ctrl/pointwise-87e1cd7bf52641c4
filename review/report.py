from dataclasses import asdict
from sqlite3 import Connection

from onair.reads import latest_published_position
from review.receipts import capture_receipt_references, read_receipt_origins
from review.snapshots import ReportSnapshot, get_report_snapshot, store_report_snapshot
from review.summary import summarize_program
from review.timeline import ProgramEntry, load_program_timeline
from show.closeout import close_session
from show.errors import BusinessError
from show.lifecycle import require_session
from show.requests import parse_show_reference


def _render_report(db: Connection, snapshot: ReportSnapshot, entries: list[ProgramEntry]) -> dict:
    return {
        'show': snapshot.show,
        'state': 'closed',
        'final_position': snapshot.final_position,
        'summary': asdict(snapshot.summary),
        'program': [entry.payload() for entry in entries],
        'receipts': read_receipt_origins(db, snapshot.show, snapshot.receipt_references),
    }


def get_report(db: Connection, payload: dict) -> dict:
    show = parse_show_reference(payload)
    session = require_session(db, show)
    if not session.closed:
        raise BusinessError(409, 'show_not_closed', 'A review becomes available at closeout')
    snapshot = get_report_snapshot(db, show)
    if snapshot is None:
        raise LookupError(f'Missing report snapshot for closed show {show!r}')
    return _render_report(db, snapshot, load_program_timeline(db, show, snapshot.final_position))


def close_and_capture(db: Connection, payload: dict) -> dict:
    show = parse_show_reference(payload)
    session = require_session(db, show)
    if session.closed:
        return get_report(db, payload)
    closeout = close_session(db, show, latest_published_position(db, show))
    entries = load_program_timeline(db, show, closeout.final_position)
    snapshot = ReportSnapshot(
        closeout.show, closeout.final_position, summarize_program(entries), capture_receipt_references(db, show)
    )
    store_report_snapshot(db, snapshot)
    return _render_report(db, snapshot, entries)
