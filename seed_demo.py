import argparse
from contextlib import closing, contextmanager
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

from monitor.bindings import bind_seat
from routing.scenes import activate_scene
from show.database import apply_seed_once, open_database
from show.errors import BusinessError
from show.http import create_server, initialize_service
from show.requests import open_show_request


SAMPLE_PATH = Path(__file__).resolve().parent / 'samples' / 'rehearsal.json'
REPLAY_SAMPLE_PATH = Path(__file__).resolve().parent / 'samples' / 'replay.json'


def load_sample() -> dict:
    return json.loads(SAMPLE_PATH.read_text(encoding='utf-8'))


def load_replay_sample() -> dict:
    return json.loads(REPLAY_SAMPLE_PATH.read_text(encoding='utf-8'))


def seed_database(database: Path, sample: dict | None = None) -> bool:
    seed = (load_sample() if sample is None else sample)['seed']
    initialize_service(database)

    def apply(db):
        open_show_request(db, seed['show'])
        activate_scene(db, seed['routing'])
        bind_seat(db, seed['seat'])

    with closing(open_database(database)) as db:
        return apply_seed_once(db, seed['id'], apply)


class HttpClient:
    def __init__(self, port: int):
        self.base_url = f'http://127.0.0.1:{port}'
        self.opener = build_opener(ProxyHandler({}))

    def request(self, method: str, route: str, payload: dict | None = None) -> tuple[int, dict]:
        body = None if payload is None else json.dumps(payload).encode('utf-8')
        headers = {} if body is None else {'Content-Type': 'application/json'}
        request = Request(self.base_url + route, data=body, headers=headers, method=method)
        try:
            response = self.opener.open(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            return response.code, json.load(response)

    def post(self, route: str, payload: dict, status: int = 200) -> dict:
        actual_status, result = self.request('POST', route, payload)
        if actual_status != status:
            raise AssertionError(f'{route}: expected HTTP {status}, got {actual_status}: {result!r}')
        return result

    def review(self, show: str, status: int = 200) -> dict:
        actual_status, result = self.request('GET', '/review?' + urlencode({'show': show}))
        if actual_status != status:
            raise AssertionError(f'/review: expected HTTP {status}, got {actual_status}: {result!r}')
        return result


@contextmanager
def running_service(database: Path):
    with create_server(database) as server:
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True)
        thread.start()
        try:
            yield HttpClient(server.server_port)
        finally:
            server.shutdown()
            thread.join()


def play_workday(database: Path, sample: dict) -> dict:
    seed_database(database, sample)
    day = sample['workday']
    show = sample['seed']['show']['show']
    observed = {}
    with running_service(database) as client:
        observed['missing'] = client.post('/air', day['incomplete'], 400)
        observed['early_listen'] = client.post('/monitor/listen', day['first_receipt'], 404)
        observed['first'] = client.post('/air', day['first'], 201)
        observed['jia'] = client.post('/monitor/listen', day['first_receipt'])
        observed['routing'] = client.post('/routing', day['next_routing'])
        observed['handoff'] = client.post('/seats/bind', day['handoff'])
        observed['yi'] = client.post('/monitor/listen', day['second_receipt'])
        observed['next'] = client.post('/air', day['next_tick'], 201)
        observed['closed'] = client.post('/shows/close', {'show': show})
    with running_service(database) as client:
        observed['reopened'] = client.review(show)
        observed['jia_replay'] = client.post('/monitor/listen', day['first_receipt'])
        observed['yi_replay'] = client.post('/monitor/listen', day['second_receipt'])
    return observed


def report_workday(sample: dict, observed: dict) -> None:
    actual = {
        'errors': [observed['missing']['error'], observed['early_listen']['error']],
        'public': [observed['first']['public'], observed['next']['public']],
        'monitor': [[observed[person]['speaker'], observed[person]['sample']] for person in ('jia', 'yi')],
    }
    expected = {
        'errors': ['missing_samples', 'tick_not_published'],
        'public': [100, -80],
        'monitor': [['jia', 70], ['yi', 100]],
    }
    review = observed['reopened']
    downstream_actual = {
        'program': [
            [tick['tick'], tick['position'], tick['revision'], tick['public'], tick['channels'][0]['gain']]
            for tick in review['program']
        ],
        'summary': review['summary'],
        'receipts': [
            [receipt['request'], receipt['tick'], receipt['speaker'], receipt['sample']]
            for receipt in review['receipts']
        ],
        'same_report': observed['closed'] == review,
        'same_receipts': all(observed[person] == observed[person + '_replay'] for person in ('jia', 'yi')),
    }
    downstream_expected = {
        'program': [[12, 1, 1, 100, 1], [4, 2, 2, -80, 2]],
        'summary': {'tick_count': 2, 'peak': 100},
        'receipts': [['jia-1', 12, 'jia', 70], ['yi-1', 12, 'yi', 100]],
        'same_report': True,
        'same_receipts': True,
    }
    if actual != expected or downstream_actual != downstream_expected:
        raise AssertionError({'expected': expected, 'actual': actual, 'downstream_expected': downstream_expected,
                              'downstream_actual': downstream_actual})
    print('POINTWISE_SCENARIO ' + json.dumps({
        'case_id': 'v7.workday',
        'input': sample,
        'expected': expected,
        'actual': actual,
        'downstream_expected': downstream_expected,
        'downstream_actual': downstream_actual,
        'code_paths': ['routing/scenes.py', 'onair/publish.py', 'onair/mix.py', 'monitor/delivery.py',
                       'monitor/receipts.py', 'review/report.py'],
        'oracle': '70 + 30 + 30 clips to 100, removing both sends leaves 70, and -40 times 2 gives -80. '
                  'First publication fixes position 1, second publication fixes position 2, and close seals both receipts.',
    }, ensure_ascii=False, sort_keys=True))


def play_replay_demo(database: Path, sample: dict) -> dict:
    show = sample['show']['show']
    live_channels = sample['live_channels']
    observed = {'cases': {}}
    with running_service(database) as client:
        client.post('/shows', sample['show'], 201)
        client.post('/seats/bind', {'show': show, 'seat': 'jia-seat', 'speaker': 'jia'})
        client.post('/seats/bind', {'show': show, 'seat': 'yi-seat', 'speaker': 'yi'})
        for case_id in ('positive', 'negative', 'cancellation'):
            case = sample['cases'][case_id]
            client.post('/routing', sample['source_routing'])
            source = client.post('/air', case['source'], 201)
            if case_id == 'positive':
                client.post('/air', case['equal_public_source'], 201)
            client.post('/routing', {
                'show': show,
                'channels': live_channels,
                'replay': {'source_tick': case['source']['tick']},
            })
            aired = client.post('/air', case['air'], 201)
            jia = client.post('/monitor/listen', {
                'show': show, 'tick': case['air']['tick'], 'seat': 'jia-seat',
                'request': f'{case_id}-jia',
            })
            yi = client.post('/monitor/listen', {
                'show': show, 'tick': case['air']['tick'], 'seat': 'yi-seat',
                'request': f'{case_id}-yi',
            })
            observed['cases'][case_id] = {
                'source_public': source['public'],
                'air_public': aired['public'],
                'replay': aired['replay'],
                'monitors': [[jia['speaker'], jia['sample']], [yi['speaker'], yi['sample']]],
            }
        positive = sample['cases']['positive']
        observed['missing_source'] = client.post('/routing', {
            'show': show, 'channels': live_channels, 'replay': {'source_tick': 999},
        }, 404)
        observed['replay_source'] = client.post('/routing', {
            'show': show, 'channels': live_channels,
            'replay': {'source_tick': positive['air']['tick']},
        }, 409)
        observed['review'] = client.post('/shows/close', {'show': show})
    return observed


def report_replay_demo(sample: dict, observed: dict) -> None:
    expected = {}
    for case_id, case in sample['cases'].items():
        retained = observed['cases'][case_id]['replay']['retained']
        retained_sum = (int(retained['background'], 16)
                        + sum(int(value, 16) for value in retained['speakers'].values()))
        expected[case_id] = {
            'source_public': case['source_public'],
            'air_public': case['air_public'],
            'retained_sum': case['source_public'],
        }
        actual = {
            'source_public': observed['cases'][case_id]['source_public'],
            'air_public': observed['cases'][case_id]['air_public'],
            'retained_sum': retained_sum,
        }
        if actual != expected[case_id]:
            raise AssertionError({'case_id': case_id, 'expected': expected[case_id], 'actual': actual})
        replay = observed['cases'][case_id]['replay']
        if replay['policy'] != 'hebu-proportional-retain-v1':
            raise AssertionError({'unexpected_policy': replay['policy']})
    if observed['missing_source']['error'] != 'tick_not_published':
        raise AssertionError(observed['missing_source'])
    if observed['replay_source']['error'] != 'source_tick_is_replay':
        raise AssertionError(observed['replay_source'])
    replay_entries = [entry for entry in observed['review']['program'] if 'replay' in entry]
    if len(replay_entries) != 3:
        raise AssertionError({'replay_entries': len(replay_entries)})
    print('POINTWISE_SCENARIO ' + json.dumps({
        'case_id': 'v8.replay_demo',
        'input': sample,
        'actual': observed['cases'],
        'errors': [observed['missing_source']['error'], observed['replay_source']['error']],
        'code_paths': ['routing/scenes.py', 'routing/replay.py', 'routing/retention.py',
                       'onair/publish.py', 'onair/mix.py', 'monitor/delivery.py', 'review/timeline.py'],
        'oracle': 'Only same-sign groups are reduced toward zero under hebu-proportional-retain-v1; '
                  'public and both monitor mixes share one retained contribution basis.',
    }, ensure_ascii=False, sort_keys=True))


def main() -> None:
    parser = argparse.ArgumentParser(description='Seed or demonstrate the radio rehearsal service')
    subcommands = parser.add_subparsers(dest='command', required=True)
    seed = subcommands.add_parser('seed')
    seed.add_argument('--db', required=True, type=Path)
    subcommands.add_parser('demo')
    args = parser.parse_args()
    if args.command == 'seed':
        try:
            imported = seed_database(args.db)
        except BusinessError as error:
            parser.exit(1, f'{error.code}: {error.message}\n')
        print(json.dumps({'imported': imported, 'show': load_sample()['seed']['show']['show']}))
        return
    sample = load_sample()
    with TemporaryDirectory(prefix='hebu-radio-demo-') as directory:
        observed = play_workday(Path(directory) / 'rehearsal.sqlite3', sample)
        report_workday(sample, observed)
    replay_sample = load_replay_sample()
    with TemporaryDirectory(prefix='hebu-radio-replay-') as directory:
        replay_observed = play_replay_demo(Path(directory) / 'replay.sqlite3', replay_sample)
        report_replay_demo(replay_sample, replay_observed)


if __name__ == '__main__':
    main()
