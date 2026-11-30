from dataclasses import dataclass
from sqlite3 import Connection

from review.summary import ProgramSummary


@dataclass(frozen=True)
class ReportSnapshot:
    show: str
    final_position: int | None
    summary: ProgramSummary
    receipt_references: tuple[str, ...]


def create_review_tables(db: Connection) -> None:
    db.execute('''
        CREATE TABLE IF NOT EXISTS report_snapshots (
            show TEXT PRIMARY KEY REFERENCES shows(show),
            final_position INTEGER,
            tick_count INTEGER NOT NULL CHECK (tick_count >= 0),
            peak INTEGER CHECK (peak BETWEEN 0 AND 100),
            CHECK (
                (tick_count = 0 AND final_position IS NULL AND peak IS NULL) OR
                (tick_count > 0 AND final_position IS NOT NULL AND peak IS NOT NULL)
            ),
            FOREIGN KEY (show, final_position) REFERENCES air_ticks(show, position)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS report_receipt_refs (
            show TEXT NOT NULL REFERENCES report_snapshots(show),
            ordinal INTEGER NOT NULL CHECK (ordinal > 0),
            request TEXT NOT NULL,
            PRIMARY KEY (show, ordinal),
            UNIQUE (show, request),
            FOREIGN KEY (show, request) REFERENCES monitor_receipts(show, request)
        )
    ''')


def store_report_snapshot(db: Connection, snapshot: ReportSnapshot) -> None:
    db.execute('''
        INSERT INTO report_snapshots (show, final_position, tick_count, peak) VALUES (?, ?, ?, ?)
    ''', (snapshot.show, snapshot.final_position, snapshot.summary.tick_count, snapshot.summary.peak))
    db.executemany('''
        INSERT INTO report_receipt_refs (show, ordinal, request) VALUES (?, ?, ?)
    ''', (
        (snapshot.show, ordinal, request)
        for ordinal, request in enumerate(snapshot.receipt_references, start=1)
    ))


def get_report_snapshot(db: Connection, show: str) -> ReportSnapshot | None:
    row = db.execute('''
        SELECT final_position, tick_count, peak FROM report_snapshots WHERE show = ?
    ''', (show,)).fetchone()
    if row is None:
        return None
    references = db.execute('''
        SELECT request FROM report_receipt_refs WHERE show = ? ORDER BY ordinal
    ''', (show,))
    summary = ProgramSummary(row['tick_count'], row['peak'])
    return ReportSnapshot(show, row['final_position'], summary, tuple(ref['request'] for ref in references))
