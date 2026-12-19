"""Capture and recheck the blocked relationship endpoints on a Windows 150% canvas."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'qa'))
from route_canvas import canvas
from route_fixture import fixture
from verify_delivery import load, require, sha


def capture(branch=False, fold=False, offset=False):
    sys.path.insert(0, str(ROOT / 'scripts'))
    import test_ai
    from windows_desktop import desktop_name
    require(desktop_name().startswith('ZanMindQA'), 'Use qa/windows_desktop.py')

    def setup(profile):
        doc = profile / 'ports.xmind'
        doc.write_bytes(fixture(branch, offset))
        return doc

    before = sha(test_ai.EXE)
    steps = ['wait 850', 'clickid BtnZoomFit', 'wait 500']
    for i in range(3 if fold else 1):
        if i:
            steps.extend(['click 1106 569', 'wait 500'])
        steps.extend(['move 4 4', 'redraw full', f'dump pixels map{i}.zpx', f'dump tree map{i}.json'])
    mode = 'branch-fold' if fold else 'branch-check' if branch else 'offset-check' if offset else 'port-check'
    folder = test_ai.run(SimpleNamespace(server_port=1), mode, steps, lang='zh-CN', setup=setup)
    require(sha(test_ai.EXE) == before, 'Changed executable')
    (folder / 'exe.sha256').write_text(before + '\n', encoding='ascii')
    canvas(folder, 0).save(folder / 'canvas.png')
    return folder


def check_pixels(image):
    require(image.size == (1272, 1062), 'Expected 150% Windows demo canvas')

    def count(rect, test):
        return sum(quantity for quantity, rgb in image.crop(rect).getcolors(maxcolors=65536) if test(*rgb))

    def orange(r, g, b):
        return r > 220 and 50 < g < 165 and b < 95

    # Restrict the test to the interior of each topic. Some borders are orange too.
    boxes = [(x, y, x + 68, y + 24) for x in (390, 1095) for y in (608, 650, 692)]
    boxes += [(484, 650, 562, 674), (1000, 650, 1078, 674)]
    for box in boxes:
        require(count(box, lambda r, g, b: max(r, g, b) < 100) >= 45, f'Missing topic text at {box}')
        require(count(box, orange) == 0, f'Line inside topic at {box}')
    left = count((340, 650, 381, 669), orange)
    right = count((1176, 650, 1220, 669), orange)
    span = max(count((500, top, 1040, top+38), orange) for top in (572, 710))
    require(left >= 10 and right >= 10 and span >= 300, 'Missing outward ends or connecting span')
    return dict(topics=len(boxes), left=left, right=right, span=span)


def check_offset(image, linux=False):
    def orange(rect):
        # At the smaller Xvfb scale the dashed stroke blends with the background.
        return sum(n for n, (r, g, b) in image.crop(rect).getcolors(65536)
                   if r > 220 and 50 < g < (175 if linux else 165) and b < (120 if linux else 95))

    if linux:
        require(image.size == (592, 658), 'Expected Xvfb offset capture')
        boxes = [(x, 375) for x in (173, 207, 241, 423, 457, 491)]
        boxes += [(192, 361), (472, 361), (207, 390), (457, 390)]
        w, h = 14, 5
        start = orange((215, 362, 221, 368))
        arrow = orange((441, 360, 452, 369))
        left, right, top, bottom, step = 221, 442, 360, 365, 12
        require(start >= 2 and arrow >= 7, 'Missing Linux offset ends')
    else:
        require(image.size == (1272, 1062), 'Expected Windows 150% offset capture')
        boxes = [(x, 651) for x in (315, 404, 493, 966, 1055, 1144)]
        boxes += [(365, 613), (1094, 613), (404, 690), (1055, 690)]
        w, h = 39, 14
        start = orange((426, 619, 437, 631))
        arrow = orange((1019, 618, 1036, 632))
        left, right, top, bottom, step = 440, 1018, 615, 622, 18
        require(start >= 5 and arrow >= 35, 'Missing Windows offset ends')
    for x, y in boxes:
        rect = (x-w, y-h, x+w, y+h)
        require(not orange(rect) and image.crop(rect).getextrema()[0][0] < 110,
                f'Crossed or missing offset topic at {x},{y}')
    span = orange((left, top, right, bottom))
    require(span >= (75 if linux else 300) and all(
        orange((x, top, x+step, bottom)) for x in range(left, right-step+1, step)),
        'Missing offset connecting span')
    return dict(topics=len(boxes), start=start, arrow=arrow, span=span)


def check_branch(image):
    require(image.size == (1272, 1062), 'Expected 150% Windows organization chart')
    crop = image.crop((395, 305, 875, 755))

    def blue(x, y):
        r, g, b = crop.getpixel((x, y))
        return r < 100 and g < 155 and b > 205

    # The three segments must join both borders. Also reject a quick-add
    # control painted over the detached topic, even if the branch is clear.
    columns = [x for x in range(125, 146) if all(blue(x, y) for y in range(156, 310))]
    require(columns and all(blue(x, 156) for x in range(columns[0], 154))
            and all(blue(x, 309) for x in range(columns[0], 181)), 'Disconnected or missing branch detour')
    for y in (246, 309):
        interior = [(x, v) for x in range(191, 311) for v in range(y-18, y+18)]
        require(not any(blue(*p) for p in interior)
                and sum(max(crop.getpixel(p)) < 100 for p in interior) >= 100,
                'Missing or covered topic text')
    require(blue(398, 156), 'Missing relocated quick-add control')
    return dict(topics=3, span=154, columns=columns)


def check_fold(before, folded, restored):
    rect = (440, 374, 826, 665)
    require(before.size == folded.size == restored.size
            and before.crop(rect).tobytes() == restored.crop(rect).tobytes(), 'Branch did not reopen intact')
    for box in ((553, 418, 692, 500), (580, 515, 719, 578)):
        require(before.crop(box).tobytes() == folded.crop(box).tobytes(), 'Root or detached topic changed')
    for box in ((522, 443, 547, 621), (567, 590, 726, 653)):
        require(all(lo >= 210 for lo, _ in folded.crop(box).getextrema()), 'Child or connector still visible')
    badge = (741, 445, 775, 477)
    require(before.crop(badge).tobytes() != folded.crop(badge).tobytes(), 'Fold indicator did not change')
    return [sha256(im.crop(rect).tobytes()).hexdigest() for im in (before, folded, restored)]


def verify_linux_font(root, expected, package, deb, offset=False):
    # Reviewed 144 DPI "大纲视图" pixels, Ubuntu Noble font packages and default theme.
    references = {
        'fonts-wqy-microhei': ('WenQuanYi Micro Hei', '2736a6acb3f02d420955802caffdeb7f058ef0752a3df379024bb8a20cfba73c'),
        'fonts-noto-cjk': ('Noto Sans CJK SC', '4eb4a759e91e1484613e0b68d05963c3b13aea6a3282a58c8326e52995c1a8a5'),
    }
    family, reference = references[package]
    routes = verify_linux(root, expected, offset)
    digest = sha(deb)
    for case in routes:
        font = load(root / case / 'metrics.json').get('font')
        require(font and font['package'] == package and font['sha256'] == digest
                and any(family in face for face in font['faces']), 'Unexpected Linux font evidence')
    data = (root / 'branch/map0.zpx').read_bytes()
    image = Image.frombytes('RGBA', (1360, 808), data[24:], 'raw', 'BGRA').convert('RGB')
    title = sha256(image.crop((10, 72, 108, 106)).tobytes()).hexdigest()
    require(title == reference, 'Chinese outline title differs from the reviewed font capture')
    return dict(routes=routes, package=package, sha256=digest, title=title)


def verify_linux(root, expected, offset=False):
    results = {}
    for case in (('branch', 'ports', 'offset') if offset else ('branch', 'ports')):
        folder = root / case
        record = load(folder / 'metrics.json')
        server = record['server']
        require(record['exit'] == 0 and record['case'] == case and record['elf'] == expected
                and server['resolution'] == [144, 144] and server['expected_percent'] == 150
                and [s.split(':')[0].strip() for s in server['interfaces']] == ['lo']
                and (folder / 'test.xmind').read_bytes() == fixture(case == 'branch', case == 'offset'),
                'Unexpected Linux routes environment, program or input')
        files = ['test.xmind', 'steps.txt', 'results.log', 'stderr.log']
        # Older two-case captures predate the longer zoom-overlay settling time.
        settle = 'wait 2200' if (root / 'offset').exists() else 'wait 850'
        sequence = ['wait 1400', 'redraw full', 'clickid @BtnZoomFit (retained)', settle]
        images = []
        for i in range(3 if case == 'branch' else 1):
            files.extend([f'map{i}.zpx', f'map{i}.json'])
            if i:
                sequence.extend(['click 766 353', 'wait 500'])
            sequence.extend(['move 4 4', 'redraw full', f'dump pixels -> map{i}.zpx (1360x808 at 0,32)',
                             f'dump tree -> map{i}.json'])
            images.append(canvas(folder, i, (0, 32, 1360, 808)))
        errors = (folder / 'stderr.log').read_text(encoding='utf-8', errors='replace')
        events = (folder / 'results.log').read_text(encoding='utf-8').splitlines()
        require(record['files'] == {name: sha(folder / name) for name in files}
                and events[1:] == sequence + ['quit', 'DONE pass=0 fail=0 command_errors=0']
                and not any(msg in errors for msg in ('guard (', 'fatal (', 'Unhandled exception'))
                and all(im.size == (592, 658) for im in images), 'Invalid Linux route capture')
        image = images[0]
        if case == 'branch':
            folded, restored = images[1:]
            require(image.tobytes() == restored.tobytes(), 'Linux branch did not reopen intact')
            path = [(190, y) for y in range(261, 410)]
            path += [(x, 261) for x in range(190, 210)] + [(x, 409) for x in range(190, 237)]
            # The selected root's blue outline remains after folding.
            require(all(image.getpixel(p)[0] < 100 and image.getpixel(p)[2] > 205 for p in path)
                    and all(min(folded.getpixel((x, y))) > 190 for x, y in path if y != 261 or x < 208),
                    'Missing Linux branch detour')
            wall = (242, 325, 371, 373)
            require(image.crop(wall).tobytes() == folded.crop(wall).tobytes()
                    and image.crop(wall).getextrema()[0][0] < 80
                    and image.crop((253, 390, 360, 426)).getextrema()[0][0] < 80
                    and folded.crop((253, 390, 360, 426)).getextrema()[0][0] > 200,
                    'Incorrect Linux fold visibility')
        elif case == 'offset':
            check_offset(image, linux=True)
        else:
            def orange(box):
                return sum(n for n, (r, g, b) in image.crop(box).getcolors(65536)
                           if r > 220 and 50 < g < 165 and b < 95)

            require(orange((189, 375, 198, 382)) >= 3 and orange((503, 374, 512, 382)) >= 3
                    and orange((245, 349, 455, 355)) >= 80, 'Missing Linux outer relationship')
            for x, y in ([(x, y) for x in (216, 484) for y in (363, 378, 393)] + [(252, 378), (448, 378)]):
                box = (x-13, y-5, x+13, y+5)
                require(not orange(box) and image.crop(box).getextrema()[0][0] < 110,
                        'Missing or crossed Linux topic')
        results[case] = dict(program=expected, document=record['files']['test.xmind'],
                             metrics=sha(folder / 'metrics.json'), frames=len(images))
    return results


def verify(folder, expected, branch=False, backend='default', fold=False, offset=False):
    status = load(folder / 'exit.json')
    errors = (folder / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
    events = (folder / 'results.log').read_text(encoding='utf-8').splitlines()
    require((folder / 'exe.sha256').read_text(encoding='ascii').strip() == expected
            and (folder / 'ZanMind/ports.xmind').read_bytes() == fixture(branch, offset), 'Wrong program or fixture')
    sequence = ['redraw full', 'wait 250', 'wait 850', 'clickid @BtnZoomFit (retained)', 'wait 500']
    for i in range(3 if fold else 1):
        if i:
            sequence.extend(['click 1106 569', 'wait 500'])
        sequence.extend(['move 4 4', 'redraw full', f'dump pixels -> map{i}.zpx (2040x1212 at 0,48)',
                         f'dump tree -> map{i}.json'])
    require(status['exit'] == 0 and not status['killed'] and status['backend'] == backend
            and not any(msg in errors for msg in ('guard (', 'fatal (', 'Unhandled exception'))
            and events[1:] == sequence + ['quit', 'DONE pass=0 fail=0 command_errors=0'],
            'Incomplete blocked port session')
    image = canvas(folder, 0)
    with Image.open(folder / 'canvas.png') as saved:
        require(saved.size == image.size and saved.tobytes() == image.tobytes(), 'Changed canvas crop')
    check = check_branch if branch else check_offset if offset else check_pixels
    result = dict(program=expected, backend=backend, document=sha256(fixture(branch, offset)).hexdigest(),
                  pixels=sha256(image.tobytes()).hexdigest(), **check(image))
    if fold:
        result['fold'] = check_fold(image, canvas(folder, 1), canvas(folder, 2))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--branch', action='store_true', help='Check a blocked parent-child endpoint')
    parser.add_argument('--fold', action='store_true', help='Click the relocated fold control twice')
    parser.add_argument('--offset', action='store_true', help='Leave only off-centre openings at both ends')
    parser.add_argument('--backend', choices=('default', 'cpu'), default='default')
    parser.add_argument('--session', type=Path, help='Check an existing capture instead of launching the application')
    parser.add_argument('--release', type=Path, help='Compare to this release instead of build/ZanMind.exe')
    args = parser.parse_args()
    if args.fold:
        args.branch = True
    if args.offset and args.branch:
        parser.error('Use --offset separately from --branch and --fold')
    expected = load(args.release / 'release.json')['testedExe'] if args.release else sha(ROOT / 'build/ZanMind.exe')
    if not args.session:
        if args.backend == 'cpu':
            os.environ['ZAN_GUI_BACKEND'] = 'cpu'
        else:
            os.environ.pop('ZAN_GUI_BACKEND', None)
    print(json.dumps(verify(args.session or capture(args.branch, args.fold, args.offset), expected,
                            args.branch, args.backend, args.fold, args.offset), indent=2))
