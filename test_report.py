import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import report


class ReportTests(unittest.TestCase):
    def test_session_shards_across_price_windows(self):
        # Friday 09:00 is peak, Saturday is valley. Both files belong to one session.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root / 'session-cache.json'
            labels = root / 'labels.json'
            labels.write_text('{"example":"synthetic"}', encoding='utf8')
            def entry(hour):
                return {'byhour': {hour: 1000000}, 'total': 1000000, 'out': 0,
                        'in': 1000000, 'cache': 0, 'reqs': 1}
            rows = {str(root/'example'/'a'): entry('2024-01-05T09'),
                    str(root/'example'/'b'): entry('2024-01-06T09')}
            cache.write_text(json.dumps(rows), encoding='utf8')
            output = io.StringIO()
            with patch.multiple(report, CACHE=cache, LABELS=labels, FISH=root/'absent',
                                LEDGER=root/'absent'), patch.object(sys, 'argv', ['report', '--all']), \
                    redirect_stdout(output):
                report.main()
            result = output.getvalue()
            self.assertIn('reqs=2', result)
            self.assertIn('total=2000000', result)
            self.assertIn('est_cost=3.00 CNY', result)
            self.assertEqual(result.count('synthetic'), 1)

    def test_night_and_weekend(self):
        for stamp, expected in [('2024-01-05T08', report.VALLEY),
                                ('2024-01-05T09', report.PEAK),
                                ('2024-01-06T09', report.VALLEY)]:
            self.assertEqual(report.price_for(report.datetime.datetime.fromisoformat(stamp)), expected)
