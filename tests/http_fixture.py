from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from seed_demo import running_service


def channel(name, speaker=None, *, enabled=True, gain=1):
    return {'name': name, 'speaker': speaker, 'enabled': enabled, 'gain': gain}


class RehearsalCase(TestCase):
    show = 'studio'
    seat = 'headset'

    def setUp(self):
        directory = self.enterContext(TemporaryDirectory(prefix='hebu-radio-test-'))
        self.database = Path(directory) / 'rehearsal.sqlite3'
        self.service = self.enterContext(ExitStack())
        self.restart()
        self.post('/shows', 201, show=self.show, speakers=['jia', 'yi'])

    def restart(self):
        self.service.close()
        self.client = self.service.enter_context(running_service(self.database))

    def post(self, path, status=200, **payload):
        actual_status, result = self.client.request('POST', path, payload)
        self.assertEqual(actual_status, status, (path, result))
        return result

    def error(self, path, status, code, **payload):
        result = self.post(path, status, **payload)
        self.assertEqual(result['error'], code)
        self.assertEqual(set(result), {'error', 'message'})
        return result

    def routing(self, *channels):
        return self.post('/routing', show=self.show, channels=list(channels))

    def bind(self, speaker='jia', seat=None):
        return self.post('/seats/bind', show=self.show, seat=seat or self.seat, speaker=speaker)

    def air(self, tick, samples):
        return self.post('/air', 201, show=self.show, tick=tick, samples=samples)

    def listen(self, request, tick=1, seat=None):
        return self.post('/monitor/listen', show=self.show, request=request, tick=tick, seat=seat or self.seat)

    def close_show(self):
        return self.post('/shows/close', show=self.show)

    def review(self, show=None, status=200):
        return self.client.review(self.show if show is None else show, status)
