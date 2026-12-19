"""Exercise the Windows exit observer with disposable child processes only."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from desktop_soak import publish_checkpoint
from soak_exit import observe
from soak_progress import following_rest
from verify_delivery import load, soak_exit_evidence


class FollowingRestTest(unittest.TestCase):
    def test_reports_tail_without_marking_jump_resolved(self):
        event = dict(before=dict(private_mib=100, handles=200), metrics=['private_mib', 'handles'])
        rows = [(t, dict(private_mib=v, handles=201)) for t, v in
                [(210, 128), (215, 99), (216, 100), (217, 120)]]
        result = following_rest(event, rows, 100, 120)
        self.assertEqual(result['tail_samples'], 3)
        self.assertEqual(result['delta_from_before'], dict(private_mib=0, handles=1))
        self.assertNotIn('recovered', event)

    def test_rejects_incomplete_or_unrelated_rest(self):
        event = dict(before=dict(private_mib=100), metrics=['private_mib'])
        for times in [[], [211, 212, 213], [217, 218], [335, 336, 337]]:
            with self.subTest(times=times):
                rows = [(t, dict(private_mib=95)) for t in times]
                self.assertIsNone(following_rest(event, rows, 100, 120))


class ExitEvidenceTest(unittest.TestCase):
    def test_synthetic_receipts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            log = root / 'exit.jsonl'
            tick = 10_000_000
            epoch = 11644473600 * tick
            parents = dict(interaction_driver=None, portable_driver=None, interaction='interaction_driver',
                           default='portable_driver', cpu='portable_driver')
            processes = {}
            reports = {}
            exits = []
            for pid, (role, driver) in enumerate(parents.items(), start=10):
                processes[role] = dict(pid=pid, driver=driver, image='ZanMind.exe' if driver else 'python.exe',
                                       created_100ns=epoch + (tick if driver else 0))
                reports[role] = dict(pid=pid, start='1970-01-01T00:00:01+00:00', elapsed=40, elapsed_seconds=40)
                exits.append(dict(role=role, pid=pid, exit_code=0, exit_100ns=epoch + (42 if driver else 43)*tick))
            (root / 'summary.json').write_text(json.dumps(reports['interaction']))
            (root / 'report.json').write_text(json.dumps({'cases': {k: reports[k] for k in ('default', 'cpu')}}))

            def verify(rows, complete=True):
                data = [dict(observer=7, processes=processes), *rows, dict(all_exits_observed=complete)]
                log.write_text(''.join(json.dumps(row) + '\n' for row in data))
                return soak_exit_evidence(log, root, root)

            self.assertEqual(verify(exits)['processes'], 5)
            with self.assertRaises(ValueError):
                verify(exits, complete=False)
            with self.assertRaises(ValueError):
                verify(exits[:-1])
            with self.assertRaises(ValueError):
                verify([*exits[:-1], exits[2]])
            for field, value in [('exit_code', 37), ('exit_code', False), ('pid', 40),
                                 ('exit_100ns', epoch + 39*tick), ('exit_100ns', epoch + 44*tick)]:
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    verify([*exits[:-1], {**exits[-1], field: value}])
            processes['cpu']['driver'] = 'interaction_driver'
            with self.assertRaises(ValueError):
                verify(exits)


@unittest.skipUnless(os.name == 'nt', 'Windows only')
class ExitObserverTest(unittest.TestCase):
    def test_checkpoint_replacement_while_reading(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder / 'progress.json'
            staged = folder / 'progress.tmp'
            publish_checkpoint(folder, {'verified': 1})
            with path.open('rb') as previous:
                def release_reader(delay):
                    self.assertGreater(delay, 0)
                    self.assertEqual(json.load(previous), {'verified': 1})
                    previous.close()

                with patch('desktop_soak.time.sleep', side_effect=release_reader) as wait:
                    publish_checkpoint(folder, {'verified': 2})
                    wait.assert_called_once()
            self.assertEqual(load(path), {'verified': 2})
            self.assertFalse(staged.exists())
            with path.open('rb'), self.assertRaises(PermissionError):
                publish_checkpoint(folder, {'verified': 3})
            self.assertEqual(load(path), {'verified': 2})
            self.assertEqual(load(staged), {'verified': 3})

    def test_identity_and_exits(self):
        image = Path(sys.executable)
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            log = Path(tmp) / 'exits.jsonl'
            stream = stack.enter_context(log.open('x', encoding='utf-8'))

            def child(code):
                # Block until the observer has pinned both handles and flushed
                # its first record, even on a heavily loaded machine.
                command = ('import sys; data=sys.stdin.buffer.read(1); '
                           f'raise SystemExit({code} if data == b"x" else 99)')
                return stack.enter_context(subprocess.Popen(
                    [sys.executable, '-I', '-B', '-c', command], stdin=subprocess.PIPE))

            first, second = child(37), child(0)
            tasks = {'test': (first.pid, image, None), 'normal': (second.pid, image, None)}
            with self.assertRaisesRegex(ValueError, 'duplicate'):
                observe(dict(tasks, duplicate=tasks['test']), stream)
            with self.assertRaisesRegex(ValueError, 'image changed'):
                observe({'wrong': (first.pid, Path(tmp) / 'other.exe', None)}, stream)
            with self.assertRaisesRegex(ValueError, 'expected driver'):
                observe(dict(tasks, normal=(second.pid, image, 'test')), stream)
            self.assertEqual(stream.tell(), 0)

            class ReleaseOnFlush:
                write = stream.write
                fileno = stream.fileno

                def flush(self):
                    stream.flush()
                    for process in (first, second):
                        if not process.stdin.closed:
                            process.stdin.write(b'x')
                            process.stdin.close()

            observe(tasks, ReleaseOnFlush())
            start, a, b, end = map(json.loads, log.read_text(encoding='utf-8').splitlines())
            self.assertEqual(start['observer'], os.getpid())
            self.assertEqual({row['pid']: row['exit_code'] for row in (a, b)}, {first.pid: 37, second.pid: 0})
            for row in (a, b):
                original = start['processes'][row['role']]
                self.assertEqual(row['pid'], original['pid'])
                self.assertGreaterEqual(row['exit_100ns'], original['created_100ns'])
            self.assertTrue(end['all_exits_observed'])


if __name__ == '__main__':
    unittest.main()
