from onair.facts import MixFacts, SendContribution
from routing.retention import REPLAY_POLICY, retain_groups
from tests.http_fixture import RehearsalCase, channel


def replay_route(source_tick):
    return {'source_tick': source_tick}


class TestRetentionPolicy(RehearsalCase):
    def _facts(self, values):
        names = (None, 'jia', 'yi')
        return MixFacts(
            tuple(SendContribution(f'send-{index}', owner, value)
                  for index, (owner, value) in enumerate(zip(names, values))),
            sum(values),
        )

    def test_policy_identifier_published(self):
        self.assertEqual(REPLAY_POLICY, 'hebu-proportional-retain-v1')

    def test_no_clip_keeps_original_groups(self):
        facts = self._facts((0, 160, -140))
        retained = retain_groups(facts, ('jia', 'yi'), 20)
        self.assertEqual(retained.as_dict(), {'background': 0, 'speakers': {'jia': 160, 'yi': -140}})
        self.assertEqual(retained.background + sum(value for _, value in retained.speakers), 20)

    def test_positive_clip_proportional_retain(self):
        facts = self._facts((60, 60, 30))
        retained = retain_groups(facts, ('jia', 'yi'), 100)
        self.assertEqual(retained.as_dict(), {'background': 40, 'speakers': {'jia': 40, 'yi': 20}})

    def test_negative_clip_only_reduces_negative_groups(self):
        facts = self._facts((30, -120, -30))
        retained = retain_groups(facts, ('jia', 'yi'), -100)
        self.assertEqual(retained.as_dict(), {'background': 30, 'speakers': {'jia': -104, 'yi': -26}})
        self.assertEqual(retained.background + sum(value for _, value in retained.speakers), -100)

    def test_opposite_sign_and_zero_groups_untouched(self):
        facts = self._facts((-20, 200, 0))
        retained = retain_groups(facts, ('jia', 'yi'), 100)
        self.assertEqual(retained.as_dict(), {'background': -20, 'speakers': {'jia': 120, 'yi': 0}})

    def test_floor_and_remainder_tie_break_is_deterministic(self):
        # total 120 clips to 100: need 20 over three equal positive groups.
        # floors are 6 each; the two leftover units go to the earliest groups
        # in the fixed order (background, then speaker_a).
        facts = self._facts((40, 40, 40))
        retained = retain_groups(facts, ('jia', 'yi'), 100)
        self.assertEqual(retained.as_dict(), {'background': 33, 'speakers': {'jia': 33, 'yi': 34}})

    def test_group_never_crosses_zero(self):
        facts = self._facts((5, 5, -200))
        retained = retain_groups(facts, ('jia', 'yi'), -100)
        self.assertEqual(retained.as_dict(), {'background': 5, 'speakers': {'jia': 5, 'yi': -110}})


class TestReplayRouting(RehearsalCase):
    def source_scene(self):
        return self.routing(
            channel('bed'), channel('a1', 'jia'), channel('a2', 'jia'), channel('b', 'yi')
        )

    def test_replay_routing_receipt_names_actual_source(self):
        self.source_scene()
        source = self.air(12, {'bed': 60, 'a1': 60, 'a2': 0, 'b': 30})
        self.assertEqual((source['position'], source['revision'], source['public']), (1, 1, 100))
        scene = self.post('/routing', show=self.show, channels=[channel('b', 'yi')],
                          replay=replay_route(12))
        self.assertEqual(scene['revision'], 2)
        self.assertEqual(scene['replay'], {'source_tick': 12, 'source_position': 1, 'source_revision': 1})
        self.restart()
        again = self.post('/routing', show=self.show, channels=[channel('b', 'yi')],
                          replay=replay_route(12))
        self.assertEqual(again['revision'], 3)
        self.assertEqual(again['replay'], {'source_tick': 12, 'source_position': 1, 'source_revision': 1})

    def test_missing_source_is_404_and_active_line_survives(self):
        original = self.source_scene()
        self.air(1, {'bed': 10, 'a1': 0, 'a2': 0, 'b': 0})
        missing = self.post('/routing', 404, show=self.show, channels=[channel('b', 'yi')],
                            replay=replay_route(99))
        self.assertEqual(missing['error'], 'tick_not_published')
        # rejected request leaves revision 1 active and usable
        tick = self.air(2, {'bed': 5, 'a1': 0, 'a2': 0, 'b': 0})
        self.assertEqual((tick['revision'], tick['public']), (original['revision'], 5))

    def test_replay_source_is_409_and_active_line_survives(self):
        self.source_scene()
        self.air(12, {'bed': 60, 'a1': 60, 'a2': 0, 'b': 30})
        self.post('/routing', show=self.show, channels=[channel('b', 'yi')], replay=replay_route(12))
        replayed = self.air(4, {'b': -20})
        self.assertEqual(replayed['public'], 80)
        refused = self.post('/routing', 409, show=self.show, channels=[channel('b', 'yi')],
                            replay=replay_route(4))
        self.assertEqual(refused['error'], 'source_tick_is_replay')
        # replay revision 2 stays active and can publish another tick from the same source
        follow_up = self.air(5, {'b': 10})
        # retained groups sum to 100; live yi +10 makes 110, which clips to 100
        self.assertEqual((follow_up['revision'], follow_up['public']), (2, 100))
        self.assertEqual(follow_up['replay']['source_tick'], 12)

    def test_invalid_replay_payloads_are_400(self):
        self.source_scene()
        self.air(1, {'bed': 1, 'a1': 0, 'a2': 0, 'b': 0})
        for bad in (None, [], '12', {'source_tick': -1}, {'source_tick': '12'},
                    {'source_tick': 12, 'extra': 1}, {}):
            with self.subTest(bad=bad):
                result = self.post('/routing', 400, show=self.show,
                                   channels=[channel('b', 'yi')], replay=bad)
                self.assertIn(result['error'], ('invalid_fields', 'invalid_tick'))
        self.post('/routing', 400, show=self.show, channels=[channel('b', 'yi')],
                  replay=replay_route(12), unexpected='x')

    def test_normal_routing_has_no_replay_field(self):
        scene = self.source_scene()
        self.assertNotIn('replay', scene)


class TestReplayAir(RehearsalCase):
    def setUp(self):
        super().setUp()
        self.routing(channel('bed'), channel('a1', 'jia'), channel('a2', 'jia'), channel('b', 'yi'))
        self.bind('jia')
        self.bind('yi', seat='second')

    def _enable_replay(self, source_tick, channels=None):
        return self.post('/routing', show=self.show,
                         channels=[channel('b', 'yi')] if channels is None else channels,
                         replay=replay_route(source_tick))

    def test_replay_air_receipt_carries_origin_policy_and_hex_retention(self):
        self.air(12, {'bed': 60, 'a1': 60, 'a2': 0, 'b': 30})
        self._enable_replay(12)
        tick = self.air(4, {'b': -20})
        self.assertEqual(tick['public'], 80)
        self.assertEqual(tick['replay'], {
            'source_tick': 12,
            'source_position': 1,
            'source_revision': 1,
            'policy': REPLAY_POLICY,
            'retained': {
                'background': '0x28',
                'speakers': {'jia': '0x28', 'yi': '0x14'},
            },
        })

    def test_retained_sum_equals_source_public_and_monitors_share_one_basis(self):
        self.air(12, {'bed': 60, 'a1': 60, 'a2': 0, 'b': 30})
        self._enable_replay(12)
        tick = self.air(4, {'b': -20})
        retained = tick['replay']['retained']
        total = (int(retained['background'], 16)
                 + sum(int(value, 16) for value in retained['speakers'].values()))
        self.assertEqual(total, 100)
        jia = self.listen('jia-1', tick=4)
        yi = self.listen('yi-1', tick=4, seat='second')
        # same contributions: retained 40/40/20 plus live yi -20 -> total 80
        self.assertEqual((jia['speaker'], jia['sample']), ('jia', 40))
        self.assertEqual((yi['speaker'], yi['sample']), ('yi', 80))

    def test_negative_clip_replay(self):
        self.air(22, {'bed': 30, 'a1': -140, 'a2': 20, 'b': -30})
        self._enable_replay(22)
        tick = self.air(6, {'b': 15})
        self.assertEqual(tick['public'], -85)
        self.assertEqual(tick['replay']['retained'], {
            'background': '0x1e',
            'speakers': {'jia': '-0x68', 'yi': '-0x1a'},
        })
        jia = self.listen('jia-n', tick=6)
        yi = self.listen('yi-n', tick=6, seat='second')
        self.assertEqual((jia['sample'], yi['sample']), (19, -74))

    def test_unclipped_source_keeps_group_values(self):
        self.air(32, {'bed': 0, 'a1': 160, 'a2': 0, 'b': -140})
        self._enable_replay(32)
        tick = self.air(8, {'b': 10})
        self.assertEqual(tick['public'], 30)
        self.assertEqual(tick['replay']['retained'], {
            'background': '0x0',
            'speakers': {'jia': '0xa0', 'yi': '-0x8c'},
        })

    def test_replay_does_not_consume_live_send_names(self):
        self.air(12, {'bed': 60, 'a1': 60, 'a2': 0, 'b': 30})
        self._enable_replay(12)
        self.error('/air', 400, 'unknown_channel', show=self.show, tick=4,
                   samples={'b': 0, 'bed': 1})
        self.error('/air', 400, 'missing_samples', show=self.show, tick=4, samples={})
        tick = self.air(4, {'b': 0})
        self.assertEqual(tick['public'], 100)

    def test_same_replay_scene_serves_several_ticks(self):
        self.air(12, {'bed': 60, 'a1': 60, 'a2': 0, 'b': 30})
        self._enable_replay(12)
        first = self.air(4, {'b': -20})
        second = self.air(7, {'b': -20})
        self.assertEqual((first['position'], second['position']), (2, 3))
        self.assertEqual(second['replay']['retained'], first['replay']['retained'])

    def test_reverting_to_normal_routing_drops_replay(self):
        self.air(12, {'bed': 60, 'a1': 60, 'a2': 0, 'b': 30})
        self._enable_replay(12)
        self.air(4, {'b': -20})
        normal = self.routing(channel('bed'), channel('b', 'yi'))
        self.assertNotIn('replay', normal)
        tick = self.air(9, {'bed': 12, 'b': 3})
        self.assertNotIn('replay', tick)
        self.assertEqual(tick['public'], 15)

    def test_handoff_changes_new_numbers_but_keeps_original_receipt(self):
        self.air(12, {'bed': 60, 'a1': 60, 'a2': 0, 'b': 30})
        self._enable_replay(12)
        self.air(4, {'b': -20})
        first = self.listen('orig', tick=4)
        self.assertEqual((first['speaker'], first['sample']), ('jia', 40))
        self.bind('yi')
        second = self.listen('after-handoff', tick=4)
        self.assertEqual((second['speaker'], second['sample']), ('yi', 80))
        self.restart()
        self.assertEqual(self.listen('orig', tick=4), first)

    def test_review_program_keeps_actual_origins_after_reopen(self):
        self.air(12, {'bed': 60, 'a1': 60, 'a2': 0, 'b': 30})
        self._enable_replay(12)
        replayed = self.air(4, {'b': -20})
        self.listen('jia-1', tick=4)
        self.routing(channel('bed'))
        plain = self.air(9, {'bed': 7})
        closed = self.close_show()
        entries = {entry['tick']: entry for entry in closed['program']}
        self.assertNotIn('replay', entries[9])
        self.assertEqual(entries[4]['replay'], replayed['replay'])
        self.assertEqual(closed['summary'], {'tick_count': 3, 'peak': 100})
        self.restart()
        self.assertEqual(self.review(), closed)
        self.assertEqual(plain['public'], 7)

    def test_huge_retained_values_survive_reopen(self):
        large = 10 ** 3000
        self.routing(channel('bed'), channel('a1', 'jia', gain=large),
                     channel('a2', 'jia', enabled=False), channel('b', 'yi', gain=large))
        # total 11 after the speaker contributions cancel: no clipping, huge groups retained
        self.air(1, {'bed': 11, 'a1': large, 'b': -large})
        self.post('/routing', show=self.show, channels=[channel('b', 'yi', gain=1)],
                  replay=replay_route(1))
        tick = self.air(2, {'b': 0})
        self.assertEqual(tick['public'], 11)
        jia = self.listen('huge-jia', tick=2)
        yi = self.listen('huge-yi', tick=2, seat='second')
        self.assertEqual((jia['sample'], yi['sample']), (-100, 100))
        self.restart()
        self.assertEqual(self.listen('huge-jia', tick=2), jia)
        review = self.close_show()
        entry = next(entry for entry in review['program'] if entry['tick'] == 2)
        self.assertEqual(entry['replay']['source_tick'], 1)
