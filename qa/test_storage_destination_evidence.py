"""Negative controls for the offline destination conflict checker."""
from copy import deepcopy
import hashlib
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_destination_evidence import validate


class DestinationEvidence(unittest.TestCase):
    def setUp(self):
        self.digest = 'c' * 64
        doc = dict(inode=5, mtime=1000, links=1, mode=33188, flags=None,
                   sha256=hashlib.sha256(b'original').hexdigest())
        rows = [dict(operation=kind, actual=action, original=None if kind == 'appeared' else dict(doc, inode=3),
                     replacement=dict(doc), after=dict(doc), exit=5, retry=0, passed=True)
                for kind, action in [('rename', 'rename-pair'), ('replace', 'replace'), ('appeared', 'create')]
                for _ in range(4)]
        self.report = dict(forced_named_stage=True, formal_acceptance=False, passed=True, sha256=self.digest,
                           platform='linux', cases=rows)

    def test_scope(self):
        self.assertEqual(validate(self.report, self.digest, 'linux')['cases'], 12)
        for changes in [dict(sha256='a' * 64), dict(platform='win32'), dict(passed=False),
                        dict(formal_acceptance=True), dict(forced_named_stage=False), dict(cases=self.report['cases'][:-1])]:
            with self.subTest(change=list(changes)), self.assertRaises(ValueError):
                validate({**self.report, **changes}, self.digest, 'linux')

    def test_rows(self):
        for i, key, value in [(0, 'exit', 0), (0, 'retry', False), (0, 'retry', 1), (0, 'passed', 1),
                              (0, 'operation', 'replace'), (0, 'original', None), (8, 'original', {}),
                              (4, 'actual', 'rename-pair'), (8, 'actual', 'replace')]:
            report = deepcopy(self.report)
            report['cases'][i][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validate(report, self.digest, 'linux')

    def test_retention(self):
        for field, key, value in [('original', 'inode', 5), ('original', 'mtime', 999), ('original', 'mode', 9),
                                  ('replacement', 'links', True), ('replacement', 'sha256', self.digest),
                                  ('after', 'inode', 7), ('after', 'flags', 1), ('after', 'mtime', 10)]:
            report = deepcopy(self.report)
            report['cases'][0][field][key] = value
            with self.subTest(field=field, key=key), self.assertRaises(ValueError):
                validate(report, self.digest, 'linux')

    def test_windows_substitution(self):
        self.report['platform'] = 'win32'
        for row in self.report['cases'][4:8]:
            row['actual'] = 'rename-pair'
        self.assertEqual(validate(self.report, self.digest, 'win32')['actual'], {'rename-pair': 8, 'create': 4})


if __name__ == '__main__':
    unittest.main(verbosity=2)
