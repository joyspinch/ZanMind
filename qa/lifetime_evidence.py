"""Cross-check MindLifetime counters against the two tables of each heap snapshot."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re


ROUNDS = (5, 25, 50, 75, 100)


def snapshot(data):
    lines = data.decode('utf-8-sig').splitlines()
    if len(lines) < 10 or lines[0] != '# Zan Heap Snapshot':
        raise ValueError('Expected a Zan heap snapshot')
    objects = re.fullmatch(r'# Total Live Objects: (\d+)', lines[1])
    allocated = re.fullmatch(r'# Total Allocated Bytes: (\d+)', lines[2])
    if not objects or not allocated or lines[4].split() != ['Type', 'Count', 'Bytes']:
        raise ValueError('Invalid heap summary')
    count, size = int(objects[1]), int(allocated[1])
    index = lines.index('# Live Objects by Type and Source')
    totals = {}
    for line in lines[6:index]:
        if not line or set(line) == {'-'}:
            continue
        kind, n, amount = line.rsplit(None, 2)
        if kind in totals or min(int(n), int(amount)) <= 0:
            raise ValueError('Invalid heap type row')
        totals[kind] = (int(n), int(amount))
    counts, sizes = Counter(), Counter()
    sites = set()
    if index + 1 >= len(lines) or lines[index + 1] != 'Type\tSource\tCount\tBytes':
        raise ValueError('Expected allocation sites')
    for line in lines[index + 2:]:
        kind, site, n, amount = line.split('\t')
        if (kind, site) in sites or not site or min(int(n), int(amount)) <= 0:
            raise ValueError('Invalid allocation site')
        sites.add((kind, site))
        counts[kind] += int(n)
        sizes[kind] += int(amount)
    if (not totals or totals != {k: (counts[k], sizes[k]) for k in counts}
            or (sum(counts.values()), sum(sizes.values())) != (count, size)):
        raise ValueError('Heap totals, types and allocation sites disagree')
    return dict(live=count, allocated_bytes=size, types=len(totals), sites=len(sites),
                sha256=hashlib.sha256(data).hexdigest())


def verify(folder, log):
    records = [line for line in log.splitlines() if line.startswith('round=')]
    if len(records) != len(ROUNDS):
        raise ValueError('Missing or extra sample')
    samples = {}
    for n, line in zip(ROUNDS, records, strict=True):
        sample = snapshot((folder / f'{n}.txt').read_bytes())
        if line.strip() != f"round={n} live={sample['live']} cycles=0":
            raise ValueError(f'Unexpected heap counters at round {n}')
        if samples and sample['live'] > samples[5]['live'] + 10:
            raise ValueError('Live object growth exceeded the MindLifetime limit')
        samples[n] = sample
    return samples


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('log', type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.folder, args.log.read_text(encoding='utf-8-sig')), indent=2))
