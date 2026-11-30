from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from seed_demo import load_sample, play_workday


class TestWorkday(TestCase):
    def test_rehearsal_reopen(self):
        with TemporaryDirectory(prefix='hebu-radio-day-') as directory:
            observed = play_workday(Path(directory) / 'workday.sqlite3', load_sample())
        self.assertEqual(observed['missing']['error'], 'missing_samples')
        self.assertEqual(observed['early_listen']['error'], 'tick_not_published')
        self.assertEqual(observed['first']['public'], 100)
        self.assertEqual(observed['next']['public'], -80)
        self.assertEqual(observed['routing']['revision'], 2)
        self.assertEqual(observed['handoff']['speaker'], 'yi')
        self.assertEqual((observed['jia']['speaker'], observed['jia']['sample']), ('jia', 70))
        self.assertEqual((observed['yi']['speaker'], observed['yi']['sample']), ('yi', 100))
        self.assertEqual(observed['jia_replay'], observed['jia'])
        self.assertEqual(observed['yi_replay'], observed['yi'])
        reopened = observed['reopened']
        self.assertEqual(reopened, observed['closed'])
        self.assertEqual(reopened['final_position'], 2)
        self.assertEqual(reopened['summary'], {'tick_count': 2, 'peak': 100})
        self.assertEqual(reopened['receipts'], [observed['jia'], observed['yi']])
        self.assertEqual([(entry['tick'], entry['position'], entry['revision'], entry['public'],
                           entry['channels'][0]['gain']) for entry in reopened['program']],
                         [(12, 1, 1, 100, 1), (4, 2, 2, -80, 2)])
