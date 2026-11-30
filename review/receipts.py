from sqlite3 import Connection

from monitor.receipts import get_receipt_origin, list_receipt_origins


def capture_receipt_references(db: Connection, show: str) -> tuple[str, ...]:
    return tuple(receipt.request for receipt in list_receipt_origins(db, show))


def read_receipt_origins(db: Connection, show: str, references: tuple[str, ...]) -> list[dict]:
    return [get_receipt_origin(db, show, request).payload() for request in references]
