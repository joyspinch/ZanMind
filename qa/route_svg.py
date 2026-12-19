"""Check exported connector geometry for six demo layouts and five obstacle fixtures."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
NS = {'s': 'http://www.w3.org/2000/svg'}


def vertices(data):
    tokens = re.findall(r'[a-zA-Z]|-?\d+(?:\.\d+)?', data)
    if tokens[0] != 'M' or any(t.isalpha() and t not in ('M', 'L', 'C') for t in tokens):
        raise ValueError(f'Unsupported connector path {data}')
    coords = [float(t) for t in tokens if t not in ('M', 'L', 'C')]
    points = list(zip(coords[::2], coords[1::2], strict=True))
    if 'C' not in tokens:
        if len(points) < 2 or len(points) != 1 + tokens.count('L'):
            raise ValueError(f'Incomplete connector path {data}')
        return points
    if len(points) != 4 or tokens.count('C') != 1:
        raise ValueError(f'Unexpected cubic path {data}')
    return [tuple((1-t)**3*a + 3*t*(1-t)**2*b + 3*t*t*(1-t)*c + t**3*d
                  for a, b, c, d in zip(*points)) for t in (i / 1024 for i in range(1025))]


def crosses(points, rect):
    # Test both coordinate axes and the segment normal. Allow for coordinates
    # and dimensions independently rounded to two decimals during export.
    x, y, w, h = rect
    hw, hh = w/2 - .02, h/2 - .02
    for (a, b), (c, d) in zip(points, points[1:]):
        dx, dy = (c-a)/2, (d-b)/2
        mx, my = a+dx-x-w/2, b+dy-y-h/2
        if (abs(mx) <= hw + abs(dx) and abs(my) <= hh + abs(dy)
                and abs(mx*dy-my*dx) <= hw*abs(dy) + hh*abs(dx)):
            return True
    return False


def verify(path, *, dense=False, tangent=False, ports=False, branch=False, offset=False):
    data = path.read_bytes()
    svg = ET.fromstring(data)
    drawing = svg.find('s:g', NS)
    nodes = drawing.findall('s:g[@class="zm-node"]/s:rect[1]', NS)
    edges = drawing.findall('s:path', NS)
    links = drawing.findall('s:g[@class="zm-relationship"]/s:path', NS)
    link_labels = drawing.findall('s:g[@class="zm-relationship"]/s:rect', NS)
    # The first boundary rectangle encloses topics by design. The second holds the caption.
    captions = drawing.findall('s:g[@class="zm-boundary"]/s:rect[2]', NS)
    counts = (9, 0, 1) if ports else (3, 0, 1) if tangent else (84, 0, 1) if dense else (20, 18, 1)
    if branch:
        counts = (3, 1, 0)
    if offset:
        counts = (11, 0, 1)
    if ((len(nodes), len(edges), len(links)) != counts
            or len(link_labels) != counts[2] or len(captions) != (0 if dense or tangent or ports or branch or offset else 1)):
        raise ValueError(f'{path.name} unexpected geometry counts')

    def box(rect):
        return tuple(float(rect.attrib[k]) for k in ('x', 'y', 'width', 'height'))

    boxes = [box(r) for r in nodes]
    if dense:
        row = [(x, x + w) for x, y, w, h in boxes if abs(y + h/2 - 550) < .02]
        if len(row) != 81:
            raise ValueError('Expected a row of 81 obstacles')
        tx, ty = map(float, re.fullmatch(r'translate\(([-\d.]+),\s*([-\d.]+)\)', drawing.attrib['transform']).groups())
        width, height = float(svg.attrib['width']), float(svg.attrib['height'])
    for i, line in enumerate(edges + links):
        points = vertices(line.attrib['d'])
        if offset:
            for j, side, tip, lead in [(1, 5, points[0], points[1]), (2, 8, points[-1], points[-2])]:
                x, y, w, h = boxes[j]
                a, b, c, d = boxes[side]
                if (abs(b + d - y) > .02 or not a <= x + w/2 <= a+c or not x+7 <= tip[0] <= x+w-7
                        or tip[1] != y or lead[0] != tip[0] or lead[1] > y-10 or a-7 < tip[0] < a+c+7):
                    raise ValueError('Expected a perpendicular connection in the exposed top edge')
        if branch:
            for point, (x, y, w, h) in zip((points[0], points[-1]), boxes[:2]):
                if abs(max(abs(point[0]-x-w/2)-w/2, abs(point[1]-y-h/2)-h/2)) > .02:
                    raise ValueError('Disconnected parent or child')
            if abs(boxes[2][1] + boxes[2][3] - boxes[1][1]) > .02:
                raise ValueError('Expected a topic flush against the child')
            if len(points) != 4 or any(x != u and y != v for (x, y), (u, v) in zip(points, points[1:])):
                raise ValueError('Expected three orthogonal branch segments')
        if ports:
            x, y, w, h = boxes[1]
            a, b, c, d = boxes[2]
            if (points[0] != (x, y + h/2) or points[-1] != (a+c, b+d/2)
                    or points[1][0] >= x or points[-2][0] <= a+c):
                raise ValueError('Expected both ends on the free outer sides')
        if dense:
            if not any(x < min(row)[0] or x > max(row)[1] for x, _ in points):
                raise ValueError('Connector did not clear the entire row')
            if not all(0 < x + tx < width and 0 < y + ty < height for x, y in points):
                raise ValueError('Detour clipped by SVG viewport')
        for j, rect in enumerate(boxes):
            if crosses(points, rect):
                raise ValueError(f'{path.name} path {i} crosses node {j}')
        # A relationship's own label is centered on its path.
        for label in captions + (link_labels if i < len(edges) else []):
            if crosses(points, box(label)):
                raise ValueError(f'{path.name} path {i} crosses a caption')
    print('PASS', path.name, hashlib.sha256(data).hexdigest(), flush=True)


def main():
    suffix = '.exe' if os.name == 'nt' else ''
    compiler = os.environ.get('ZANC') or ROOT.parent / f'zan-lang/build/zanc{suffix}'
    build = ROOT / 'build'
    build.mkdir(exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix='route-svg-', dir=build))
    print(folder, flush=True)
    exe = folder / f'routes{suffix}'
    sources = sorted((ROOT / 'packages/Zan.MindMap/src').rglob('*.zan'))
    cache = folder / 'rt_cache'
    cache.mkdir()
    subprocess.run([compiler, *sources, ROOT / 'qa/RouteSvg.zan', '--auto-stdlib', '-g', '--checked',
                    '--strict-runtime', '-o', exe], cwd=ROOT, check=True,
                   env=dict(os.environ, ZAN_RUNTIME_CACHE_DIR=str(cache)))
    subprocess.run([exe], cwd=folder, check=True, timeout=45)
    for i in range(6):
        verify(folder / f'route-{i}.svg')
    verify(folder / 'wall.svg', dense=True)
    verify(folder / 'tangent.svg', tangent=True)
    verify(folder / 'ports.svg', ports=True)
    verify(folder / 'offset.svg', offset=True)
    verify(folder / 'branch.svg', branch=True)


if __name__ == '__main__':
    main()
