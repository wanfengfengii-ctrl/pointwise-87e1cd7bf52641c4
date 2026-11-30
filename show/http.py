import argparse
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
from urllib.parse import parse_qs

from monitor.bindings import bind_seat
from monitor.delivery import listen
from monitor.receipts import create_receipt_tables
from monitor.seats import create_seat_tables
from onair.publish import create_air_tables, publish_tick
from review.report import close_and_capture, get_report
from review.snapshots import create_review_tables
from routing.scenes import activate_scene, create_routing_tables
from show.database import initialize_database, open_database, read_transaction, write_transaction
from show.errors import BusinessError
from show.lifecycle import create_session_tables
from show.requests import open_show_request


POST_ROUTES = {
    '/shows': (open_show_request, 201),
    '/routing': (activate_scene, 200),
    '/air': (publish_tick, 201),
    '/seats/bind': (bind_seat, 200),
    '/monitor/listen': (listen, 200),
    '/shows/close': (close_and_capture, 200),
}

TABLE_CREATORS = (
    create_session_tables,
    create_routing_tables,
    create_air_tables,
    create_seat_tables,
    create_receipt_tables,
    create_review_tables,
)

MAX_BODY_BYTES = 1024 * 1024


def _unique_fields(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError(f'Duplicate field {name!r}')
        result[name] = value
    return result


def _reject_constant(value: str):
    raise ValueError(f'Invalid JSON constant {value}')


class RehearsalHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def _send_json(self, status: int, payload: dict) -> None:
        data = json.dumps(payload, separators=(',', ':')).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _reject(self, error: BusinessError) -> None:
        self._send_json(error.status, error.payload())

    def _read_json(self) -> dict:
        try:
            length = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            raise BusinessError(400, 'invalid_body', 'Invalid Content-Length') from None
        if length > MAX_BODY_BYTES:
            raise BusinessError(413, 'body_too_large', 'JSON body exceeds 1 MiB')
        if length <= 0:
            raise BusinessError(400, 'invalid_body', 'A JSON object body is required')
        body = self.rfile.read(length)
        if len(body) != length:
            raise BusinessError(400, 'invalid_body', 'Incomplete request body')
        try:
            payload = json.loads(
                body.decode('utf-8'), object_pairs_hook=_unique_fields, parse_constant=_reject_constant
            )
        except (ValueError, RecursionError):
            raise BusinessError(400, 'invalid_json', 'Supply a valid UTF-8 JSON object') from None
        if not isinstance(payload, dict):
            raise BusinessError(400, 'invalid_body', 'A JSON object body is required')
        return payload

    def _invoke(self, action, payload: dict, status: int, transaction) -> None:
        try:
            with closing(open_database(self.server.database)) as db, transaction(db):
                result = action(db, payload)
        except BusinessError as error:
            self._reject(error)
        except sqlite3.Error:
            self._reject(BusinessError(500, 'storage_error', 'The database operation failed'))
        else:
            self._send_json(status, result)

    def do_POST(self) -> None:
        route = POST_ROUTES.get(self.path)
        if route is None:
            self._reject(BusinessError(404, 'route_not_found', 'Unknown POST path'))
            return
        try:
            payload = self._read_json()
        except BusinessError as error:
            self._reject(error)
            return
        action, status = route
        self._invoke(action, payload, status, write_transaction)

    def do_GET(self) -> None:
        path, _, query = self.path.partition('?')
        if path != '/review':
            self._reject(BusinessError(404, 'route_not_found', 'Unknown GET path'))
            return
        try:
            fields = parse_qs(query, keep_blank_values=True, strict_parsing=True, errors='strict')
        except ValueError:
            fields = {}
        if fields.keys() != {'show'} or len(fields['show']) != 1:
            self._reject(BusinessError(400, 'invalid_fields', 'Expected one show query value'))
            return
        self._invoke(get_report, {'show': fields['show'][0]}, 200, read_transaction)


class RehearsalServer(ThreadingHTTPServer):
    def __init__(self, database: str | Path, port: int):
        self.database = database
        super().__init__(('127.0.0.1', port), RehearsalHandler)


def initialize_service(database: str | Path) -> None:
    with closing(open_database(database)) as db:
        initialize_database(db, TABLE_CREATORS)


def create_server(database: str | Path, port: int = 0) -> RehearsalServer:
    initialize_service(database)
    return RehearsalServer(database, port)


def serve(database: str | Path, port: int) -> None:
    with create_server(database, port) as server:
        print(f'http://127.0.0.1:{server.server_port}', flush=True)
        server.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description='Run the local radio rehearsal service')
    parser.add_argument('--db', required=True, type=Path)
    parser.add_argument('--port', default=8765, type=int)
    args = parser.parse_args()
    try:
        serve(args.db, args.port)
    except KeyboardInterrupt:
        return


if __name__ == '__main__':
    main()
