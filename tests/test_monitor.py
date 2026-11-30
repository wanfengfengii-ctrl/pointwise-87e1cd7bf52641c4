import json

from tests.http_fixture import RehearsalCase, channel


class TestMonitor(RehearsalCase):
    def three_sends(self):
        return self.routing(channel('bed'), channel('mic-a', 'jia'), channel('mic-b', 'jia'))

    def test_reject_unknown_speaker(self):
        self.post('/shows', 201, show='another', speakers=['cai', 'ding'])
        self.three_sends()
        self.bind()
        self.air(1, {'bed': 30, 'mic-a': 20, 'mic-b': 10})
        self.error('/seats/bind', 400, 'unknown_speaker', show=self.show, seat=self.seat, speaker='cai')
        received = self.listen('jia-only')
        self.assertEqual((received['speaker'], received['sample']), ('jia', 30))

    def test_same_tick_after_handoff(self):
        self.three_sends()
        self.bind()
        samples = {'bed': 70, 'mic-a': 30, 'mic-b': 30}
        public = self.air(1, samples)
        first = self.listen('first')
        self.assertEqual((public['public'], first['speaker'], first['sample']), (100, 'jia', 70))
        self.routing(channel('bed', gain=2), channel('mic-a', 'yi'), channel('mic-b', 'jia', enabled=False))
        self.bind('yi')
        second = self.listen('second')
        self.assertEqual((second['speaker'], second['sample']), ('yi', 100))
        self.assertNotEqual(first['receipt'], second['receipt'])
        self.restart()
        first_replay = self.listen('first')
        second_replay = self.listen('second')
        self.assertEqual(first_replay, first)
        self.assertEqual(second_replay, second)
        self.error('/monitor/listen', 409, 'receipt_conflict', show=self.show, tick=2,
                   seat=self.seat, request='first')
        self.error('/monitor/listen', 404, 'tick_not_published', show=self.show, tick=2,
                   seat=self.seat, request='not-aired')
        self.error('/monitor/listen', 404, 'seat_unbound', show=self.show, tick=1,
                   seat='guest', request='not-bound')
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': 'v5.handoff_values',
            'input': {'samples': samples, 'tick': 1, 'before': 'jia', 'after': 'yi',
                      'changed_bed_gain': 2},
            'expected': {'public': 100, 'jia': 70, 'yi': 100},
            'actual': {'public': public['public'], 'jia': first['sample'], 'yi': second['sample']},
            'downstream_expected': [['jia', 70], ['yi', 100]],
            'downstream_actual': [[result['speaker'], result['sample']] for result in (first_replay, second_replay)],
            'code_paths': ['onair/publish.py', 'onair/mix.py', 'onair/facts.py', 'monitor/delivery.py',
                           'monitor/receipts.py', 'monitor/bindings.py'],
            'oracle': '130 clips to 100. Jia owns both 30 contributions, while Yi owns neither.',
        }, sort_keys=True))

    def test_after_route_change(self):
        self.three_sends()
        self.bind()
        self.air(1, {'bed': 30, 'mic-a': 20, 'mic-b': 20})
        self.routing(channel('bed', gain=2), channel('mic-a', 'yi', gain=-2))
        self.restart()
        original = self.listen('new-on-old-tick')
        self.assertEqual((original['speaker'], original['sample']), ('jia', 30))
        self.assertEqual(self.air(2, {'bed': 30, 'mic-a': 20})['public'], 20)
        self.bind('yi')
        self.assertEqual(self.listen('new-on-new-tick', tick=2)['sample'], 60)

    def test_unbound(self):
        self.routing(channel('bed'))
        self.air(1, {'bed': 45})
        self.error('/monitor/listen', 404, 'seat_unbound', show=self.show, tick=1,
                   seat=self.seat, request='can-retry')
        self.bind('yi')
        self.assertEqual(self.listen('can-retry')['speaker'], 'yi')
        self.assertEqual([receipt['request'] for receipt in self.close_show()['receipts']], ['can-retry'])

    def test_receipt_conflict(self):
        self.routing(channel('mic', 'jia'), channel('bed'))
        self.bind()
        self.air(1, {'mic': 42, 'bed': 10})
        self.air(2, {'mic': 42, 'bed': 20})
        original = self.listen('original')
        self.bind('yi')
        self.restart()
        self.error('/monitor/listen', 409, 'receipt_conflict', show=self.show, tick=2,
                   seat=self.seat, request='original')
        self.assertEqual(self.listen('original'), original)
        self.assertEqual((original['speaker'], original['sample']), ('jia', 10))

    def test_seat_conflict(self):
        self.routing(channel('bed'))
        self.bind('jia')
        self.bind('yi', seat='alternate')
        self.air(1, {'bed': -9})
        original = self.listen('stable')
        self.restart()
        self.error('/monitor/listen', 409, 'receipt_conflict', show=self.show, tick=1,
                   seat='alternate', request='stable')
        self.assertEqual(self.listen('stable'), original)
        self.assertEqual(self.listen('alternate', seat='alternate')['speaker'], 'yi')

    def test_all_sends_removed(self):
        self.three_sends()
        self.bind('jia')
        self.bind('yi', seat='second')
        tick = self.air(1, {'bed': 70, 'mic-a': 30, 'mic-b': 30})
        first = self.listen('jia-1')
        second = self.listen('yi-1', seat='second')
        self.assertEqual((tick['public'], first['sample'], second['sample']), (100, 70, 100))
        self.assertEqual(first['receipt'], {'show': self.show, 'request': 'jia-1'})
        self.assertEqual(second['receipt'], {'show': self.show, 'request': 'yi-1'})

    def test_saturated_twins(self):
        self.three_sends()
        self.bind('jia')
        self.bind('yi', seat='second')
        results = []
        for tick, bed in ((1, 70), (2, 60)):
            public = self.air(tick, {'bed': bed, 'mic-a': 30, 'mic-b': 30})['public']
            first = self.listen(f'jia-{tick}', tick=tick)['sample']
            second = self.listen(f'yi-{tick}', tick=tick, seat='second')['sample']
            results.append((public, first, second))
        self.assertEqual(results, [(100, 70, 100), (100, 60, 100)])

    def test_signed_sends(self):
        self.three_sends()
        self.bind('jia')
        self.bind('yi', seat='second')
        tick = self.air(1, {'bed': 70, 'mic-a': 50, 'mic-b': -20})
        self.assertEqual(tick['public'], 100)
        self.assertEqual(self.listen('with-negative')['sample'], 70)
        self.assertEqual(self.listen('silent', seat='second')['sample'], 100)

    def test_negative_monitor_limit(self):
        self.routing(channel('bed'), channel('a', 'jia'), channel('b', 'jia'), channel('other', 'yi'))
        self.bind('jia')
        self.bind('yi', seat='second')
        tick = self.air(1, {'bed': -140, 'a': 60, 'b': -10, 'other': 20})
        self.assertEqual(tick['public'], -70)
        self.assertEqual(self.listen('jia')['sample'], -100)
        self.assertEqual(self.listen('yi', seat='second')['sample'], -90)

    def test_large_signed_products_survive_reopen(self):
        large = 10 ** 3000
        self.routing(channel('bed'), channel('a', 'jia', gain=large), channel('b', 'yi', gain=large))
        self.bind('jia')
        self.bind('yi', seat='second')
        tick = self.air(1, {'bed': 11, 'a': large, 'b': -large})
        self.assertEqual(tick['public'], 11)
        self.restart()
        self.assertEqual(self.listen('jia-large')['sample'], -100)
        self.assertEqual(self.listen('yi-large', seat='second')['sample'], 100)
