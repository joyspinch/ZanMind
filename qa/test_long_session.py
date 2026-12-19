"""Synthetic long-session receipts. Never touch live sample streams."""
from contextlib import chdir
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import long_session as session


class LongSessionTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.root = Path('build/test_artifacts')
        self.active = self.root / 'interaction'
        self.idle = self.root / 'idle'
        self.active.mkdir(parents=True)
        (self.idle / 'portable').mkdir(parents=True)
        exe = self.idle / 'portable/ZanMind.exe'
        exe.write_bytes(b'fixture')
        Path('pinned.exe').write_bytes(exe.read_bytes())
        delivery = dict(sdk_zip='sdk', compiler='compiler', manifest='manifest', windows_exe=session.sha(exe),
                        linux_elf='elf', packages={'p.zip': 'zip', 'p.msi': 'msi', 'p.deb': 'deb'})
        self.index = dict(delivery, long_interaction='interaction', long_idle='idle', pinned_exe='pinned.exe',
                          receipt_sha256={}, long_exits='observer.jsonl')
        self.receipt('verified.json', delivery)
        self.receipt('release.json', dict(testedExe=delivery['windows_exe'], inputs={'sdk/compiler': 'compiler'},
                                          packages={'p.zip': 'zip', 'p.msi': 'msi'}))
        common = dict(start='initial', input_sha256='document', sha256=delivery['windows_exe'])
        self.initial = dict(session='interaction', checkpoint=dict(common, pid=1, total=1450, rest_seconds=120),
                            portable={m: dict(common, pid=i, requested=172800)
                                      for m, i in [('default', 2), ('cpu', 3)]})
        self.receipt('long-initial.json', self.initial)
        header = dict(processes={m: dict(pid=i) for m, i in [('interaction', 1), ('default', 2), ('cpu', 3)]})
        log = Path('observer.jsonl')
        log.write_bytes(json.dumps(header).encode() + b'\n')
        self.index['observer_header_sha256'] = session.sha(log)

    def receipt(self, name, data):
        path = self.root / name
        path.write_text(json.dumps(data))
        self.index['receipt_sha256'][path.as_posix()] = session.sha(path)

    def test_unfinished(self):
        self.assertFalse(session.verify(self.index, startup_only=True)['formal_acceptance'])
        with self.assertRaisesRegex(ValueError, 'unfinished'):
            session.verify(self.index)

    def test_changed_identity(self):
        for key in ('sdk_zip', 'compiler', 'manifest', 'linux_elf', 'windows_exe', 'packages',
                    'observer_header_sha256', 'long_interaction'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                session.verify({**self.index, key: 'changed'}, startup_only=True)
        Path('pinned.exe').write_bytes(b'other')
        with self.assertRaisesRegex(ValueError, 'Changed program'):
            session.verify(self.index, startup_only=True)

    def test_invalid_start(self):
        for field in ('pid', 'requested', 'input_sha256', 'sha256'):
            with self.subTest(field=field), patch.dict(self.initial['portable']['cpu'], {field: 42}):
                self.receipt('long-initial.json', self.initial)
                with self.assertRaises(ValueError):
                    session.verify(self.index, startup_only=True)
        (self.root / 'verified.json').write_text('{}')
        with self.assertRaisesRegex(ValueError, 'Changed verified'):
            session.verify(self.index, startup_only=True)

    def test_final_requires_same_sessions(self):
        # Raw sample and exit verification have separate tests. Isolate the binding step here.
        checks = [self.enterContext(patch.object(session, name, return_value={'simulated': True}))
                  for name in ('soak_exit_evidence', 'soak_evidence', 'portable_idle_evidence')]
        for role in ('interaction', 'default', 'cpu'):
            data = self.initial['checkpoint'] if role == 'interaction' else self.initial['portable'][role]
            for field in ('start', 'pid', 'input_sha256', 'sha256', None):
                with self.subTest(role=role, field=field), patch.dict(data, {field: 'changed'} if field else {}):
                    (self.active / 'summary.json').write_text(json.dumps(self.initial['checkpoint']))
                    (self.idle / 'report.json').write_text(json.dumps(dict(cases=self.initial['portable'])))
                    if field:
                        with self.assertRaisesRegex(ValueError, f'Changed {role} session'):
                            session.verify(self.index)
                    else:
                        self.assertFalse(session.verify(self.index)['formal_acceptance'])
        for check in checks:
            check.assert_called()


if __name__ == '__main__':
    unittest.main()
