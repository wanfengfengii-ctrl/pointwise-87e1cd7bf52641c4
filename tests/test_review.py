from contextlib import closing

from show.database import open_database, write_transaction
from tests.http_fixture import RehearsalCase, channel


class TestReview(RehearsalCase):
    def test_closed_run(self):
        self.routing(channel('bed'))
        self.bind()
        self.air(1, {'bed': 0})
        self.air(2, {'bed': -80})
        received = self.listen('night', tick=2)
        closed = self.close_show()
        self.restart()
        review = self.review()
        self.assertEqual(review, closed)
        self.assertEqual(review['final_position'], 2)
        self.assertEqual([row['public'] for row in review['program']], [0, -80])
        self.assertEqual(review['summary'], {'tick_count': 2, 'peak': 80})
        self.assertEqual(review['receipts'], [received])
        self.assertEqual(self.listen('night', tick=2), received)

    def test_publication_order(self):
        self.routing(channel('bed'))
        self.air(17, {'bed': 0})
        self.air(3, {'bed': -80})
        report = self.close_show()
        self.assertEqual([(row['tick'], row['position'], row['public']) for row in report['program']],
                         [(17, 1, 0), (3, 2, -80)])
        self.assertEqual(report['summary'], {'tick_count': 2, 'peak': 80})

    def test_repeat_close(self):
        self.routing(channel('bed'))
        self.bind()
        self.air(2, {'bed': 50})
        self.listen('before-close', tick=2)
        closed = self.close_show()
        self.listen('after-close', tick=2)
        self.restart()
        self.assertEqual(self.close_show(), closed)
        self.assertEqual(self.review(), closed)

    def test_late_receipt(self):
        self.routing(channel('mic', 'jia'), channel('bed'))
        self.bind()
        self.air(1, {'mic': 30, 'bed': 65})
        first = self.listen('first')
        closed = self.close_show()
        self.assertEqual(self.review()['receipts'], [first])
        self.bind('yi')
        late = self.listen('late')
        self.assertEqual((late['speaker'], late['sample']), ('yi', 95))
        self.restart()
        self.assertEqual(self.review(), closed)
        self.assertEqual(self.listen('first'), first)
        self.assertEqual(self.listen('late'), late)
        self.error('/monitor/listen', 404, 'tick_not_published', show=self.show, tick=2,
                   seat=self.seat, request='unpublished')

    def test_empty_close(self):
        closed = self.close_show()
        self.assertIsNone(closed['final_position'])
        self.assertEqual(closed['program'], [])
        self.assertEqual(closed['receipts'], [])
        self.assertEqual(closed['summary'], {'tick_count': 0, 'peak': None})
        self.error('/air', 409, 'show_closed', show=self.show, tick=1, samples={})
        self.assertEqual(self.review(), closed)

    def test_valid_payload_after_close(self):
        self.routing(channel('bed'))
        self.bind()
        closed = self.close_show()
        self.error('/air', 409, 'show_closed', show=self.show, tick=1, samples={'bed': 12})
        self.error('/monitor/listen', 404, 'tick_not_published', show=self.show, tick=1,
                   seat=self.seat, request='after-close')
        self.assertEqual(self.review(), closed)
        self.assertEqual(closed['summary'], {'tick_count': 0, 'peak': None})

    def test_review_errors(self):
        self.assertEqual(self.review(status=409)['error'], 'show_not_closed')
        self.assertEqual(self.review(show='unknown', status=404)['error'], 'show_not_found')
        self.error('/shows/close', 404, 'show_not_found', show='unknown')
        status, body = self.client.request('GET', '/review?show=studio&show=other')
        self.assertEqual((status, body['error']), (400, 'invalid_fields'))

    def test_close_rolls_back_if_snapshot_cannot_be_written(self):
        self.routing(channel('bed'))
        self.air(1, {'bed': 15})
        with closing(open_database(self.database)) as db, write_transaction(db):
            db.execute('''
                CREATE TRIGGER test_fail_capture BEFORE INSERT ON report_snapshots
                BEGIN SELECT RAISE(ABORT, 'snapshot write blocked'); END
            ''')
        self.error('/shows/close', 500, 'storage_error', show=self.show)
        self.assertEqual(self.review(status=409)['error'], 'show_not_closed')
        self.assertEqual(self.air(2, {'bed': 20})['position'], 2)
        with closing(open_database(self.database)) as db, write_transaction(db):
            db.execute('DROP TRIGGER test_fail_capture')
        report = self.close_show()
        self.assertEqual([tick['public'] for tick in report['program']], [15, 20])
        self.assertEqual(report['summary'], {'tick_count': 2, 'peak': 20})
