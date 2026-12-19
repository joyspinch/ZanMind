"""Verify all mirrored pairs of partially obstructed sides exported by RouteOpenings.zan."""
import argparse
from hashlib import sha256
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from route_svg import NS, crosses, vertices


def verify_tip(side, sign, rect, wall, tip, lead):
    # Work along the edge on one axis and along its outward normal on the other.
    along = int(side >= 2)
    normal = 1 - along
    direction = -1 if side % 2 == 0 else 1
    border = rect[normal] + (rect[normal+2] if direction == 1 else 0)
    facing = wall[normal] + (wall[normal+2] if direction == -1 else 0)
    middle = rect[along] + rect[along+2]/2
    lo, hi = wall[along], wall[along] + wall[along+2]
    if not (abs(facing-border) < .02 and lo <= middle <= hi and abs(tip[normal]-border) < .02
            and rect[along]+7 <= tip[along] <= rect[along]+rect[along+2]-7
            and (tip[along] >= hi+7 if sign < 0 else tip[along] <= lo-7)
            and tip[along] == lead[along] and direction*(lead[normal]-border) >= 10):
        raise ValueError(f'Wrong connection for side {side}, wall {wall}, tip {tip}, lead {lead}')


def verify(data, index):
    group = ET.fromstring(data).find('s:g', NS)
    boxes = [tuple(float(node.attrib[k]) for k in ('x', 'y', 'width', 'height'))
             for node in group.findall('s:g[@class="zm-node"]/s:rect[1]', NS)]
    links = group.findall('s:g[@class="zm-relationship"]/s:path', NS)
    if len(boxes) != 11 or len(links) != 1 or links[0].get('marker-end') != 'url(#zm-arrow)':
        raise ValueError('Expected both endpoints, eight obstacles, root and one directed relationship')
    points = vertices(links[0].attrib['d'])
    for number, box in enumerate(boxes):
        if crosses(points, box):
            raise ValueError(f'Line crosses topic {number}')
    first, last = (index // 4) % 4, index % 4
    sign = -1 if index < 16 else 1
    verify_tip(first, sign, boxes[1], boxes[3+first], points[0], points[1])
    verify_tip(last, -sign, boxes[2], boxes[7+last], points[-1], points[-2])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folders', type=Path, nargs='+')
    args = parser.parse_args()
    for i in range(32):
        name = f'opening-{i}.svg'
        raw = (args.folders[0] / name).read_bytes()
        if any((other / name).read_bytes() != raw for other in args.folders[1:]):
            raise ValueError(f'Platform mismatch for {name}')
        try:
            verify(raw, i)
        except ValueError as exc:
            raise ValueError(f'{name} {exc}') from exc
        print('PASS', name, sha256(raw).hexdigest())
