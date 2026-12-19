"""Offline negative cases for the recovery evidence consumed by verify_delivery."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'qa'))
from verify_delivery import cold_evidence


class ColdEvidence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.exe = hashlib.sha256(b'local test binary').hexdigest()
        self.report = dict(complete=True, ok=True, failures=[], rounds=12,
                           passed={'cpu': 12, 'default': 12}, sha256=self.exe, final_sha256=self.exe, drafts={})
        for backend in ('cpu', 'default'):
            for i in range(12):
                case = self.root / f'{backend}-{i:03}'
                folder = case / 'ZanMind/recovery'
                folder.mkdir(parents=True)
                draft = folder / f'{case.name}.xmind'
                draft.write_bytes(b'preserved')
                self.report['drafts'][case.name] = dict(name=draft.name, sha256=hashlib.sha256(b'preserved').hexdigest())
                (case / 'exit.json').write_text(json.dumps(dict(backend=backend, exit=0, killed=False)))
                (case / 'diagnostics.log').write_text('')
                (case / 'results.log').write_text('clickid @RecoveryLater (retained)\nDONE pass=0 fail=0 command_errors=0\n')
                buttons = [dict(name=n, visible=True, enabled=True) for n in ['RecoveryLater', 'RecoveryRestore']]
                (case / 'offer.json').write_text(json.dumps(dict(inputTargets=buttons)))
                (case / 'dismissed.json').write_text(json.dumps(dict(inputTargets=[])))
        self.case = self.root / 'cpu-011'
        self.file = self.case / 'ZanMind/recovery/cpu-011.xmind'
        (self.root / 'report.json').write_text(json.dumps(self.report))

    def test_full_matrix(self):
        self.assertEqual(cold_evidence(self.root, self.exe)['rounds_per_backend'], 12)

    def test_reject_damaged_evidence(self):
        for path, replacement in [
            (self.case / 'offer.json', (self.case / 'dismissed.json').read_bytes()),
            (self.case / 'dismissed.json', (self.case / 'offer.json').read_bytes()),
            (self.case / 'diagnostics.log', b'ARC guard (double release)'),
            (self.case / 'results.log', b'DONE pass=0 fail=0 command_errors=0\n'),
            (self.file, b'overwrote'),
            (self.root / 'report.json', json.dumps({**self.report, 'drafts': {}}).encode()),
        ]:
            with self.subTest(path=path):
                original = path.read_bytes()
                path.write_bytes(replacement)
                try:
                    with self.assertRaises(ValueError):
                        cold_evidence(self.root, self.exe)
                finally:
                    path.write_bytes(original)

    def test_reject_reused_draft(self):
        other = self.report['drafts']['default-000']
        self.file.rename(self.file.with_name(other['name']))
        self.report['drafts'][self.case.name] = other
        (self.root / 'report.json').write_text(json.dumps(self.report))
        with self.assertRaises(ValueError):
            cold_evidence(self.root, self.exe)


if __name__ == '__main__':
    unittest.main()
