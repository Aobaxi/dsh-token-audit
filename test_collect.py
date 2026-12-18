"""Offline checks with a simulated 7-Zip stream and disposable session files."""
import io
import json
import os
import runpy
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch


USAGE = (b'{"time":1704445200000,"usage":{"inputTokens":3,"outputTokens":1,'
         b'"cacheReadTokens":2,"cacheWriteTokens":0,"totalTokens":6}}\n')


class CollectionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.session = self.root / 'sessions' / 'sample' / 'session.v4.jsonl.zstd'
        self.session.parent.mkdir(parents=True)
        self.session.write_bytes(b'fixture')
        self.cache = self.root / 'session-cache.json'
        self.summary = self.root / 'summary.json'
        for script in ('collect.py', 'report.py', 'hourly.py'):
            shutil.copyfile(Path(__file__).with_name(script), self.root / script)

    def invoke(self, script, *args):
        out, err = io.StringIO(), io.StringIO()
        code = 0
        with patch.dict(os.environ, DSH_HOME=str(self.root), DSH_EXEC_HOME=str(self.root/'exec'),
                        SEVEN_ZIP='fixture-7z'), patch.object(sys, 'argv', [script, *args]), \
                redirect_stdout(out), redirect_stderr(err):
            try:
                runpy.run_path(str(self.root / script), run_name='__main__')
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def collect(self, fail=()):
        def decompress(cmd, **kwargs):
            proc = MagicMock()
            proc.stdout = io.BytesIO(USAGE)
            proc.returncode = 2 if Path(cmd[2]) in fail else 0
            proc.__enter__.return_value = proc
            return proc

        with patch('subprocess.Popen', side_effect=decompress) as popen:
            result = self.invoke('collect.py')
        return result, popen.call_count

    def test_partial_output_is_discarded_and_retried_without_file_changes(self):
        good = self.session.with_name('other.jsonl.zstd')
        good.write_bytes(b'other')
        (code, out, err), count = self.collect(fail={self.session})
        self.assertEqual(count, 2)
        self.assertEqual(code, 1)
        self.assertIn(self.session.name, err)
        self.assertNotIn('grand_total=', out)
        rows = json.loads(self.cache.read_text(encoding='utf8'))
        self.assertEqual(list(rows), [str(good)])
        partial = json.loads(self.summary.read_text(encoding='utf8'))
        self.assertEqual(partial['files_failed'], 1)
        self.assertEqual(partial['grand_total'], 6)
        self.assertNotEqual(self.invoke('report.py', '--all', '--top', '0')[0], 0)

        (code, _, _), count = self.collect()
        self.assertEqual((code, count), (0, 1))
        complete = json.loads(self.summary.read_text(encoding='utf8'))
        self.assertEqual(complete['files_failed'], 0)
        self.assertEqual(complete['grand_total'], 12)
        self.assertEqual(self.invoke('report.py', '--all', '--top', '0')[0], 0)
        self.assertEqual(self.collect()[1], 0)

    def test_old_unverified_cache_is_rechecked_and_failed_refresh_not_counted(self):
        st = self.session.stat()
        entry = {'size': st.st_size, 'mtime': int(st.st_mtime), 'reqs': 1, 'in': 1,
                 'cache': 0, 'out': 0, 'total': 1, 'byday': {}, 'byhour': {}}
        self.cache.write_text(json.dumps({str(self.session): entry}), encoding='utf8')
        (code, _, _), count = self.collect()
        self.assertEqual((code, count), (0, 1))
        self.session.write_bytes(b'new fixture')
        (code, _, _), count = self.collect(fail={self.session})
        self.assertEqual((code, count), (1, 1))
        self.assertEqual(json.loads(self.cache.read_text(encoding='utf8')), {})
        self.assertEqual(self.collect()[1], 1)

    def test_missing_extractor_does_not_publish_zero_usage(self):
        with patch('subprocess.Popen', side_effect=FileNotFoundError('missing 7z')):
            code, out, err = self.invoke('collect.py')
        self.assertEqual(code, 1)
        self.assertIn('missing 7z', err)
        self.assertNotIn('grand_total=', out)
        self.assertEqual(json.loads(self.summary.read_text(encoding='utf8'))['files_failed'], 1)

    def test_live_scan_rejects_failed_decompression(self):
        with patch('subprocess.run') as extract:
            extract.return_value.returncode = 2
            code, out, err = self.invoke('hourly.py', '30')
        self.assertEqual(code, 1)
        self.assertIn(self.session.name, err)
        self.assertNotIn('GRAND', out)
