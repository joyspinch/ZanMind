"""Synthetic counters only. Actual heap snapshots are checked separately."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lifetime_evidence import ROUNDS, snapshot, verify


def fixture(n):
    return (f'# Zan Heap Snapshot\n# Total Live Objects: {n}\n# Total Allocated Bytes: {n * 16}\n\n'
            f'Type Count Bytes\n----\nDictionary<int, int> {n} {n * 16}\n----\n\n'
            f'# Live Objects by Type and Source\nType\tSource\tCount\tBytes\n'
            f'Dictionary<int, int>\tfile.zan:1\t1\t16\n'
            f'Dictionary<int, int>\tfile.zan:2\t{n - 1}\t{(n - 1) * 16}\n').encode()


class LifetimeEvidenceTest(unittest.TestCase):
    def test_mismatched_tables(self):
        data = fixture(3)
        self.assertEqual(snapshot(data)['allocated_bytes'], 48)
        for old, new in [(b'Objects: 3', b'Objects: 4'), (b'Bytes: 48', b'Bytes: 40'),
                         (b'3 48', b'3 28'), (b'file.zan:2', b'file.zan:1'),
                         (b'\t2\t32', b'\t3\t32'), (b'\t2\t32', b'\t2\t33')]:
            with self.subTest(old=old, new=new), self.assertRaises(ValueError):
                snapshot(data.replace(old, new))

    def test_counters_and_growth(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            for n in ROUNDS:
                (folder / f'{n}.txt').write_bytes(fixture(3))
            log = ''.join(f'round={n} live=3 cycles=0\n' for n in ROUNDS)
            self.assertEqual(len(verify(folder, log)), 5)
            for bad in (log + log, log.replace('cycles=0', 'cycles=1'), log.replace('live=3', 'live=5'),
                        log.replace('round=5 ', 'round=6 ')):
                with self.assertRaises(ValueError):
                    verify(folder, bad)
            (folder / '100.txt').write_bytes(fixture(14))
            with self.assertRaisesRegex(ValueError, 'growth'):
                verify(folder, log.replace('100 live=3', '100 live=14'))


if __name__ == '__main__':
    unittest.main()
