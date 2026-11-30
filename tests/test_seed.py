from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from seed_demo import load_sample, running_service, seed_database
from show.errors import BusinessError
from show.http import initialize_service
from tests.http_fixture import channel


class TestSeed(TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory(prefix='hebu-radio-seed-'))
        self.database = Path(directory) / 'rehearsal.sqlite3'
        self.sample = load_sample()

    def test_seed_repeat(self):
        initialize_service(self.database)
        self.assertTrue(seed_database(self.database))
        with running_service(self.database) as client:
            revision = client.post('/routing', {'show': 'hebu', 'channels': [channel('bed', gain=2)]})
            self.assertEqual(revision['revision'], 2)
            client.post('/seats/bind', {'show': 'hebu', 'seat': 'headset', 'speaker': 'yi'})
        initialize_service(self.database)
        self.assertFalse(seed_database(self.database))
        with running_service(self.database) as client:
            aired = client.post('/air', {'show': 'hebu', 'tick': 1, 'samples': {'bed': 30}}, 201)
            self.assertEqual((aired['revision'], aired['public']), (2, 60))
            listen = client.post('/monitor/listen', {'show': 'hebu', 'tick': 1, 'seat': 'headset', 'request': 'retained'})
            self.assertEqual((listen['speaker'], listen['sample']), ('yi', 60))

    def test_seed_conflict(self):
        with running_service(self.database) as client:
            client.post('/shows', {'show': 'hebu', 'speakers': ['cai', 'ding']}, 201)
            client.post('/routing', {'show': 'hebu', 'channels': [channel('own', 'cai', gain=3)]})
            client.post('/seats/bind', {'show': 'hebu', 'seat': 'headset', 'speaker': 'ding'})
        for _ in range(2):
            with self.assertRaises(BusinessError) as caught:
                seed_database(self.database)
            self.assertEqual(caught.exception.code, 'show_exists')
        with running_service(self.database) as client:
            aired = client.post('/air', {'show': 'hebu', 'tick': 1, 'samples': {'own': 9}}, 201)
            receipt = client.post('/monitor/listen', {'show': 'hebu', 'tick': 1, 'seat': 'headset', 'request': 'old'})
            self.assertEqual((aired['public'], aired['revision']), (27, 1))
            self.assertEqual((receipt['speaker'], receipt['sample']), ('ding', 27))

    def test_seed_rolls_back_after_open_if_binding_is_invalid(self):
        self.sample['seed']['seat']['speaker'] = 'outsider'
        with self.assertRaises(BusinessError) as caught:
            seed_database(self.database, self.sample)
        self.assertEqual(caught.exception.code, 'unknown_speaker')
        with running_service(self.database) as client:
            self.assertEqual(client.review('hebu', 404)['error'], 'show_not_found')
        self.assertTrue(seed_database(self.database))
        self.assertFalse(seed_database(self.database))
        with running_service(self.database) as client:
            aired = client.post('/air', {'show': 'hebu', 'tick': 1,
                                         'samples': {'bed': 12, 'mic-a': 0, 'mic-b': 0}}, 201)
            self.assertEqual((aired['revision'], aired['position'], aired['public']), (1, 1, 12))
