"""Local negative controls using copies of synthetic records."""
from copy import deepcopy
import hashlib
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_replace_evidence import anonymous, named, protected


class ReplacementEvidence(unittest.TestCase):
    def setUp(self):
        self.digest = 'a' * 64
        cases = [('kill', -9)] * 8 + [('commit', 0), ('hardlink', 3), ('xattr', 3), ('readonly', 4),
                                      ('content', 5), ('same-bytes', 5), ('add-acl', 0), ('remove-acl', 0),
                                      ('stage-mode', 5), ('stage-data', 5), ('stage-attr', 5), ('parent', 5)]
        self.anon = dict(platform='linux', sha256=self.digest, passed=True, power_loss_tested=False,
                         after_link_tested=False, counts={k: 8 if k == 'kill' else 1 for k, _ in cases},
                         cases=[dict(kind=k, pid=i, inode=i, exit=code, remaining=0, retry=0 if code else None)
                                for i, (k, code) in enumerate(cases, 1)])
        self.legacy = dict(platform='linux', sha256=self.digest, formal_acceptance=False, power_loss_tested=False,
                           cases=[dict(owner=i, forced_exit=-9, contender=6, retry=0,
                                       before=dict(sha256=hashlib.sha256(b'original').hexdigest()),
                                       after=dict(inode=2, sha256=hashlib.sha256(b'edited').hexdigest()),
                                       residual_stage=dict(inode=3, links=1, sha256=hashlib.sha256(b'edited').hexdigest()))
                                  for i in range(1, 9)])

    def test_retry_does_not_clear_failure(self):
        self.assertEqual(named(self.legacy, self.digest, 'linux')['result'], 'failed')
        self.assertEqual(anonymous(self.anon, self.digest)['kills'], 8)

    def test_scope(self):
        for key in ('power_loss_tested', 'after_link_tested'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                anonymous({**self.anon, key: True}, self.digest)

    def test_invalid_anonymous(self):
        for key, value in [('kind', 'commit'), ('pid', 2), ('exit', 0), ('remaining', 1),
                           ('remaining', False), ('retry', False), ('retry', None)]:
            report = deepcopy(self.anon)
            report['cases'][0][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                anonymous(report, self.digest)

    def test_invalid_named(self):
        for key, value in [('owner', 2), ('forced_exit', 0), ('retry', 5), ('contender', 0)]:
            report = deepcopy(self.legacy)
            report['cases'][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                named(report, self.digest, 'linux')
        self.legacy['cases'][0]['residual_stage']['inode'] = 2
        with self.assertRaises(ValueError):
            named(self.legacy, self.digest, 'linux')

    def test_wrong_binary(self):
        with self.assertRaises(ValueError):
            anonymous(self.anon, 'b' * 64)
        with self.assertRaises(ValueError):
            named(self.legacy, 'b' * 64, 'linux')

    def test_windows_link_receipts(self):
        hashes = dict(replace=self.digest, create='b' * 64, link='c' * 64)
        rows = []
        for op, changes in [('create', [('empty', 0), ('conflict', 5), ('collision', 5)]),
                            ('replace', [('content', 5), ('same-bytes', 5), ('readonly', 4),
                                         ('hardlink', 3), ('stream', 3), ('acl', 6), ('held', 6)])]:
            payload = bytes(i % 251 for i in range(131073)) if op == 'create' else b'edited'
            for kind, code in [('kill', 1)] * 8 + [('commit', 0)] + changes + [('linked-kill', 1)] * 4:
                data = {'empty': b'', 'linked-kill': b'published'}.get(kind, payload)
                rows.append(dict(operation=op, kind=kind, pid=len(rows) + 1, exit=code, remaining=0,
                                 exclusive=True, contender=6 if kind == 'kill' else None,
                                 retry=0 if code and kind != 'linked-kill' else None,
                                 sha256=hashlib.sha256(data).hexdigest()))
        report = dict(platform='win32', passed=True, binaries=hashes, formal_acceptance=False,
                      power_loss_tested=False, cases=rows)
        self.assertEqual(protected(report, hashes)['cases'], 36)
        for i, key, value in [(0, 'contender', None), (0, 'exclusive', False), (0, 'remaining', False),
                              (0, 'remaining', 1), (0, 'retry', None), (-1, 'retry', 0), (-1, 'exit', 0),
                              (-1, 'sha256', self.digest), (-1, 'operation', 'create')]:
            changed = deepcopy(report)
            changed['cases'][i][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                protected(changed, hashes)
        for change in [dict(power_loss_tested=True), dict(cases=rows[:-1]), dict(binaries={})]:
            with self.assertRaises(ValueError):
                protected({**report, **change}, hashes)


if __name__ == '__main__':
    unittest.main(verbosity=2)
