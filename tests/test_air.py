from tests.http_fixture import RehearsalCase, channel


class TestAir(RehearsalCase):
    def test_configured_mix(self):
        self.routing(channel('a', 'jia', gain=2), channel('b'))
        tick = self.air(1, {'a': 40, 'b': 25})
        self.assertEqual(tick, {'show': self.show, 'tick': 1, 'position': 1, 'revision': 1, 'public': 100})

    def test_open_errors(self):
        for speakers in (['jia'], ['jia', 'jia'], ['jia', ' '], [True, 'yi']):
            with self.subTest(speakers=speakers):
                self.error('/shows', 400, 'invalid_roster', show='fresh', speakers=speakers)
        opened = self.post('/shows', 201, show='fresh', speakers=['cai', 'ding'])
        self.assertEqual(opened, {'show': 'fresh', 'speakers': ['cai', 'ding'], 'state': 'open'})
        self.error('/shows', 409, 'show_exists', show=self.show, speakers=['cai', 'ding'])
        self.assertEqual(self.bind('jia')['speaker'], 'jia')
        self.error('/seats/bind', 400, 'unknown_speaker', show=self.show, seat=self.seat, speaker='cai')

    def test_signed_sum(self):
        self.routing(channel('loud', 'jia', gain=2), channel('offset'))
        self.assertEqual(self.air(1, {'loud': 80, 'offset': -70})['public'], 90)

    def test_missing_send(self):
        self.routing(channel('a', 'jia'), channel('b'))
        self.bind()
        self.error('/air', 400, 'missing_samples', show=self.show, tick=1, samples={'a': 10})
        self.error('/monitor/listen', 404, 'tick_not_published', show=self.show, tick=1,
                   seat=self.seat, request='missing')
        self.assertEqual(self.close_show()['program'], [])

    def test_complete_retry(self):
        self.routing(channel('a'), channel('b', 'jia'))
        self.bind()
        self.error('/air', 400, 'missing_samples', show=self.show, tick=1, samples={'a': 10})
        self.error('/monitor/listen', 404, 'tick_not_published', show=self.show, tick=1,
                   seat=self.seat, request='retry')
        published = self.air(1, {'a': 10, 'b': 0})
        self.assertEqual((published['position'], published['public']), (1, 10))
        self.assertEqual(self.listen('retry')['sample'], 10)

    def test_invalid_sample(self):
        self.routing(channel('a'), channel('muted', 'yi', enabled=False))
        for samples, code in (
            ({'a': True}, 'invalid_sample'),
            ({'a': 2.5}, 'invalid_sample'),
            ({'a': '2'}, 'invalid_sample'),
            ({'a': 2, 'muted': False}, 'invalid_sample'),
            ({'a': 2, 'unconfigured': 0}, 'unknown_channel'),
        ):
            with self.subTest(samples=samples):
                self.error('/air', 400, code, show=self.show, tick=1, samples=samples)
        self.assertEqual(self.air(1, {'a': 0, 'muted': 100})['public'], 0)
        self.assertEqual(self.air(2, {'a': -4})['public'], -4)

    def test_scene_switch(self):
        original = self.routing(channel('a', 'jia'))
        self.assertEqual(self.air(9, {'a': 30})['public'], 30)
        new = self.routing(channel('a', 'jia', gain=2))
        self.assertEqual(new['revision'], original['revision'] + 1)
        self.assertEqual(self.air(4, {'a': 30})['public'], 60)
        self.bind('yi')
        self.assertEqual(self.listen('old', tick=9)['sample'], 30)
        report = self.close_show()
        self.assertEqual([(tick['tick'], tick['public'], tick['revision']) for tick in report['program']],
                         [(9, 30, 1), (4, 60, 2)])
        self.assertEqual(report['program'][0]['channels'], original['channels'])

    def test_invalid_scene(self):
        self.error('/air', 409, 'no_routing', show=self.show, tick=1, samples={})
        original = self.routing(channel('a', 'jia'), channel('b'))
        cases = (
            ([channel('a', 'jia', gain=2), channel('b', 'outsider')], 'unknown_speaker'),
            ([channel('a'), {'name': 'b', 'speaker': None, 'enabled': True}], 'invalid_fields'),
            ([channel('a', gain=True)], 'invalid_gain'),
            ([channel('a', enabled=1)], 'invalid_group'),
            ([channel('a'), channel('a')], 'duplicate_channel'),
        )
        for channels, code in cases:
            with self.subTest(code=code):
                self.error('/routing', 400, code, show=self.show, channels=channels)
        tick = self.air(1, {'a': 10, 'b': 20})
        self.assertEqual((tick['revision'], tick['public']), (original['revision'], 30))
        self.assertEqual(self.routing(channel('c'))['revision'], 2)
        self.assertEqual(self.close_show()['program'][0]['channels'], original['channels'])

    def test_duplicate_tick(self):
        self.routing(channel('a', 'jia'))
        self.air(8, {'a': 12})
        self.routing(channel('a', 'yi', gain=2))
        self.error('/air', 409, 'tick_exists', show=self.show, tick=8, samples={'a': 45})
        self.bind('jia')
        self.assertEqual(self.listen('existing', tick=8)['sample'], 0)
        self.assertEqual(self.air(7, {'a': 45})['position'], 2)
        old, new = self.close_show()['program']
        self.assertEqual((old['revision'], old['public'], new['revision'], new['public']), (1, 12, 2, 90))
