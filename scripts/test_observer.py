"""Local regression checks; never connects to a VM or Minecraft server."""
import base64
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import zlib

sys.dont_write_bytecode = True

SCRIPT = Path(__file__).with_name('observer.py')
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=')
SPEC = importlib.util.spec_from_file_location('observer', SCRIPT)
observer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(observer)


class ObserverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.image = self.root / 'screen.png'
        self.image.write_bytes(PNG)

    def write_log(self, log, text):
        log.write_text(text, encoding='utf-8', newline='\n')

    def run_observer(self, *args, expected=0):
        proc = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)],
                              capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, expected, proc.stderr + proc.stdout)
        return proc

    def snapshot(self, *args, expected=0):
        output = self.root / 'snapshot'
        self.run_observer('snapshot', '--out', output, '--run-id', 'test-run',
                          '--stage', 'after', *args, expected=expected)
        return json.loads((output / 'evidence.json').read_text())

    def test_inspect_reports_pillow_status(self):
        data = json.loads(self.run_observer('inspect').stdout)
        self.assertIn('pillow', data)
        self.assertIn('image_support', data)

    def test_log_labels_are_portable(self):
        output = self.root / 'baseline.json'
        log = self.root / 'sample.log'
        log.touch()
        self.run_observer('baseline', '--out', output, '--run-id', 'demo',
                          '--log', f'Server={log}', '--log', f'server={log}', expected=2)
        self.assertFalse(output.exists())

    def test_excerpt_hash_matches_written_bytes(self):
        log = self.root / 'sample.log'
        log.write_bytes(b'first event\r\nsecond event\r\n')
        data = self.snapshot('--log', f'server={log}')
        excerpt = (self.root / 'snapshot' / 'server.log').read_bytes()
        self.assertEqual(data['logs'][0]['sha256'], hashlib.sha256(excerpt).hexdigest())

    def test_collection_does_not_claim_visual_or_scenario_success(self):
        data = self.snapshot('--image', self.image, '--image-kind', 'real-client-screen')
        self.assertEqual(data['collection_status'], 'complete')
        self.assertEqual(data['scenario_verdict'], 'not_evaluated')
        self.assertFalse(data['image']['visually_inspected'])
        self.assertEqual(data['image']['kind'], 'real-client-screen')

    def test_stale_image_cannot_be_freshened_by_copying(self):
        old = time.time() - 300
        os.utime(self.image, (old, old))
        data = self.snapshot('--image', self.image, '--max-age', '15', expected=2)
        self.assertEqual(data['image']['status'], 'stale')
        self.assertGreater(data['image']['source_age_seconds'], 290)

    def test_missing_image_is_explicit(self):
        data = self.snapshot('--require-image', expected=2)
        self.assertEqual(data['image']['status'], 'unavailable')
        self.assertEqual(data['scenario_verdict'], 'not_evaluated')

    def test_ppm_is_decoded_and_converted_to_png(self):
        ppm = self.root / 'screen.capture'
        ppm.write_bytes(b'P6\n2 1\n255\n' + b'\xff\x00\x00\x00\xff\x00')
        data = self.snapshot('--image', ppm)
        self.assertEqual(data['image']['source_format'], 'PPM')
        self.assertEqual(data['image']['width'], 2)
        self.assertTrue((self.root / 'snapshot' / data['image']['file']).read_bytes().startswith(b'\x89PNG'))

    def test_bad_image_does_not_lose_good_logs(self):
        self.image.write_text('not a screenshot')
        log = self.root / 'proxy.log'
        self.write_log(log, 'connected\n')
        data = self.snapshot('--image', self.image, '--log', f'proxy={log}', expected=2)
        self.assertEqual(data['image']['status'], 'error')
        self.assertEqual(data['logs'][0]['status'], 'collected')

    def test_decompression_bomb_image_does_not_lose_good_logs(self):
        giant = bytearray(PNG)
        giant[16:24] = struct.pack('>II', 20000, 20000)
        giant[29:33] = struct.pack('>I', zlib.crc32(giant[12:29]) & 0xffffffff)
        self.image.write_bytes(giant)
        log = self.root / 'proxy.log'
        self.write_log(log, 'connected\n')
        data = self.snapshot('--image', self.image, '--log', f'proxy={log}', expected=2)
        self.assertEqual(data['image']['status'], 'error')
        self.assertEqual(data['logs'][0]['status'], 'collected')
        self.assertEqual(data['collection_status'], 'partial')
        self.assertEqual((self.root / 'snapshot' / 'proxy.log').read_text(), 'connected\n')
        self.assertEqual(self.image.read_bytes(), giant)

    def test_baseline_excludes_old_success_and_redacts_auth(self):
        log = self.root / 'proxy.log'
        self.write_log(log, 'OLD captcha_passed\n')
        baseline = self.root / 'baseline.json'
        self.run_observer('baseline', '--out', baseline, '--run-id', 'test-run', '--log', f'proxy={log}')
        with log.open('a', encoding='utf-8', newline='\n') as f:
            f.write('NEW connected\n/login supersecret\ntoken=private123\n')
        data = self.snapshot('--baseline', baseline, '--log', f'proxy={log}')
        excerpt = (self.root / 'snapshot' / data['logs'][0]['file']).read_text()
        self.assertNotIn('OLD', excerpt)
        self.assertNotIn('supersecret', excerpt)
        self.assertNotIn('private123', excerpt)
        self.assertIn('NEW connected', excerpt)
        self.assertEqual(data['logs'][0]['scope'], 'since_baseline')

    def test_rotated_log_is_not_labelled_complete_new_history(self):
        log = self.root / 'proxy.log'
        self.write_log(log, 'old data\n' * 30)
        baseline = self.root / 'baseline.json'
        self.run_observer('baseline', '--out', baseline, '--run-id', 'test-run', '--log', f'proxy={log}')
        log.rename(self.root / 'rotated.log')
        self.write_log(log, 'new data\n')
        data = self.snapshot('--baseline', baseline, '--log', f'proxy={log}', expected=2)
        self.assertEqual(data['logs'][0]['scope'], 'rotated_or_truncated')

    def test_copytruncate_regrowth_with_same_prefix_keeps_new_events(self):
        log = self.root / 'proxy.log'
        self.write_log(log, 'HEADER\n' * 600 + 'old-event\n' * 100)
        baseline = self.root / 'baseline.json'
        self.run_observer('baseline', '--out', baseline, '--run-id', 'test-run', '--log', f'proxy={log}')
        rewritten = 'HEADER\n' * 600 + 'new-event\n' * 100 + 'tail-event\n'
        self.write_log(log, rewritten)
        data = self.snapshot('--baseline', baseline, '--log', f'proxy={log}', expected=2)
        self.assertEqual(data['logs'][0]['scope'], 'rotated_or_truncated')
        self.assertEqual((self.root / 'snapshot' / 'proxy.log').read_text(), rewritten)
        self.assertEqual(log.read_text(), rewritten)

    def test_log_truncated_during_read_is_partial_even_when_excerpt_is_empty(self):
        log = self.root / 'proxy.log'
        self.write_log(log, 'old\n' * 3000)
        baseline = self.root / 'baseline.json'
        self.run_observer('baseline', '--out', baseline, '--run-id', 'test-run', '--log', f'proxy={log}')
        with log.open('a', encoding='utf-8', newline='\n') as stream:
            stream.write('new-event\n')
        original_open = observer.open_source

        class TruncateAtExcerpt:
            def __init__(self, stream):
                self.stream = stream

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return self.stream.__exit__(*args)

            def __getattr__(self, name):
                return getattr(self.stream, name)

            def seek(self, offset, *args):
                if offset == 12000:
                    with log.open('wb') as writer:
                        writer.write(b'')
                return self.stream.seek(offset, *args)

        def opened(path):
            stream = original_open(path)
            return TruncateAtExcerpt(stream) if path.samefile(log) else stream

        output = self.root / 'snapshot'
        stdout = io.StringIO()
        with patch.object(observer, 'open_source', opened), contextlib.redirect_stdout(stdout):
            status = observer.main(['snapshot', '--out', str(output), '--run-id', 'test-run',
                                    '--baseline', str(baseline), '--log', f'proxy={log}'])
        self.assertEqual(status, 2)
        self.assertEqual(json.loads(stdout.getvalue())['collection_status'], 'partial')
        data = json.loads((output / 'evidence.json').read_text())
        self.assertEqual(data['collection_status'], 'partial')
        self.assertTrue(data['logs'][0]['source_changed_during_read'])
        self.assertTrue(data['logs'][0]['short_read'])
        self.assertEqual((output / 'proxy.log').read_text(), '')

    def test_baseline_inside_auth_line_omits_secret_fragment(self):
        log = self.root / 'proxy.log'
        self.write_log(log, '/login ')
        baseline = self.root / 'baseline.json'
        self.run_observer('baseline', '--out', baseline, '--run-id', 'test-run', '--log', f'proxy={log}')
        with log.open('a', encoding='utf-8', newline='\n') as stream:
            stream.write('example-secret\nNEW connected\n')
        original = log.read_bytes()
        data = self.snapshot('--baseline', baseline, '--log', f'proxy={log}', expected=2)
        entry = data['logs'][0]
        self.assertEqual((self.root / 'snapshot' / 'proxy.log').read_text(), 'NEW connected\n')
        self.assertEqual(entry['omitted_leading_bytes'], 15)
        self.assertEqual(entry['omitted_leading_interval'], {'start_offset': 7, 'end_offset': 22})
        self.assertEqual(entry['start_offset'], 22)
        self.assertEqual(entry['end_offset'], 36)
        self.assertTrue(entry['truncated'])
        self.assertEqual(log.read_bytes(), original)

    def test_tail_inside_auth_line_omits_secret_with_or_without_newline(self):
        cases = [('/login abcdef\nok\n', 6, 'ok\n', 3, 11, 14),
                 ('/login abcdef', 2, '', 2, 11, 13)]
        log = self.root / 'proxy.log'
        for index, (text, limit, excerpt, omitted, start, end) in enumerate(cases):
            with self.subTest(text=text):
                self.write_log(log, text)
                output = self.root / f'snapshot-{index}'
                self.run_observer('snapshot', '--out', output, '--run-id', 'test-run',
                                  '--log', f'proxy={log}', '--log-bytes', limit, expected=2)
                data = json.loads((output / 'evidence.json').read_text())
                entry = data['logs'][0]
                self.assertEqual((output / 'proxy.log').read_text(), excerpt)
                self.assertEqual(entry['omitted_leading_bytes'], omitted)
                self.assertEqual(entry['omitted_leading_interval'],
                                 {'start_offset': start, 'end_offset': end})
                self.assertEqual(log.read_text(), text)

    def test_invalid_baseline_records_are_rejected_before_output_creation(self):
        log = self.root / 'proxy.log'
        self.write_log(log, 'a\n')
        baseline = self.root / 'baseline.json'
        self.run_observer('baseline', '--out', baseline, '--run-id', 'test-run', '--log', f'proxy={log}')
        valid = json.loads(baseline.read_text())
        # A complete fixture also allows these tests to expose the old reader's
        # unchecked fields before the writer gains the EOF fingerprint.
        valid['logs']['proxy'].update(tail_bytes=2, tail_sha256=hashlib.sha256(b'a\n').hexdigest())
        cases = [('root-list', []), ('root-null', None)]
        for field, value in [('schema', True), ('errors', {}), ('logs', []), ('created_at', 'invalid')]:
            changed = copy.deepcopy(valid)
            changed[field] = value
            cases.append((field, changed))
        for field, value in [('device', True), ('inode', True), ('offset', True),
                             ('prefix_bytes', True), ('tail_bytes', True),
                             ('device', -1), ('inode', 2 ** 64), ('offset', 2 ** 63),
                             ('prefix_bytes', -1), ('prefix_bytes', 4097), ('prefix_bytes', 0),
                             ('tail_bytes', -1), ('tail_bytes', 4097), ('tail_bytes', 0),
                             ('prefix_sha256', 'not-a-hash'), ('tail_sha256', 'not-a-hash'),
                             ('path', 'relative.log'), ('path', str(self.root / 'different.log')),
                             ('source_mtime', 'invalid')]:
            changed = copy.deepcopy(valid)
            changed['logs']['proxy'][field] = value
            cases.append((f'{field}={value}', changed))
        for field in ('tail_bytes', 'tail_sha256'):
            changed = copy.deepcopy(valid)
            del changed['logs']['proxy'][field]
            cases.append((f'missing-{field}', changed))
        changed = copy.deepcopy(valid)
        changed['logs']['proxy'] = []
        cases.append(('record-list', changed))
        cases.append(('oversized-document', dict(valid, padding=' ' * (1024 * 1024))))
        for index, (name, value) in enumerate(cases):
            with self.subTest(name=name):
                baseline.write_text(json.dumps(value))
                output = self.root / f'invalid-{index}'
                proc = self.run_observer('snapshot', '--out', output, '--run-id', 'test-run',
                                         '--baseline', baseline, '--log', f'proxy={log}', expected=2)
                self.assertNotIn('Traceback', proc.stderr)
                self.assertFalse(output.exists())
        self.assertEqual(log.read_text(), 'a\n')

    def test_missing_log_and_existing_output_are_errors(self):
        data = self.snapshot('--log', f'proxy={self.root / "missing.log"}', expected=2)
        self.assertEqual(data['logs'][0]['status'], 'error')
        marker = self.root / 'snapshot' / 'evidence.json'
        original = marker.read_bytes()
        self.run_observer('snapshot', '--out', self.root / 'snapshot', '--run-id', 'test-run', expected=2)
        self.assertEqual(marker.read_bytes(), original)

    def test_baseline_from_different_run_is_rejected(self):
        log = self.root / 'proxy.log'
        self.write_log(log, 'a\n')
        baseline = self.root / 'baseline.json'
        self.run_observer('baseline', '--out', baseline, '--run-id', 'other-run', '--log', f'proxy={log}')
        self.run_observer('snapshot', '--out', self.root / 'snapshot', '--run-id', 'test-run',
                          '--baseline', baseline, '--log', f'proxy={log}', expected=2)
        self.assertFalse((self.root / 'snapshot' / 'evidence.json').exists())


if __name__ == '__main__':
    unittest.main()
