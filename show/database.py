from collections.abc import Callable, Iterable
from contextlib import contextmanager
from pathlib import Path
import sqlite3


def open_database(path: str | Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, isolation_level=None, timeout=5)
    try:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys = ON')
    except BaseException:
        db.close()
        raise
    return db


@contextmanager
def _transaction(db: sqlite3.Connection, begin: str):
    db.execute(begin)
    try:
        yield db
        db.commit()
    except BaseException:
        if db.in_transaction:
            db.rollback()
        raise


def write_transaction(db: sqlite3.Connection):
    return _transaction(db, 'BEGIN IMMEDIATE')


def read_transaction(db: sqlite3.Connection):
    return _transaction(db, 'BEGIN')


def initialize_database(
    db: sqlite3.Connection, creators: Iterable[Callable[[sqlite3.Connection], None]]
) -> None:
    with write_transaction(db):
        for create_tables in creators:
            create_tables(db)
        db.execute('CREATE TABLE IF NOT EXISTS seed_imports (seed TEXT PRIMARY KEY)')


def apply_seed_once(
    db: sqlite3.Connection, seed: str, apply: Callable[[sqlite3.Connection], None]
) -> bool:
    with write_transaction(db):
        row = db.execute('SELECT 1 FROM seed_imports WHERE seed = ?', (seed,)).fetchone()
        if row is not None:
            return False
        apply(db)
        db.execute('INSERT INTO seed_imports (seed) VALUES (?)', (seed,))
    return True
