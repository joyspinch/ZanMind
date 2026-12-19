"""Challenge offline verifiers with altered in-memory copies of actual evidence."""
import argparse
import csv
import json
from pathlib import Path
import sys
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_delivery as verify


def reject(name, operation):
    try:
        operation()
    except ValueError as exc:
        print('REJECT', name, exc)
        return
    raise RuntimeError(f'Accepted altered evidence: {name}')


def changed(folder, check, relative, edit, *, reader=verify):
    read = reader.load

    def altered(path):
        data = read(path)
        if path == folder / relative:
            edit(data)
        return data

    with patch.object(reader, 'load', altered):
        reject(relative, check)


def check_save_permissions(folders, expected, deny_write=False, metadata=None):
    protection = dict(readonly=not deny_write and not metadata, deny_write=deny_write, metadata=metadata)
    label = metadata or ('DACL' if deny_write else 'read-only')

    def check():
        return verify.save_sessions(folders, expected, **protection)

    print('PASS', label, sorted(check()))
    reject('duplicate ' + label, lambda: verify.save_sessions([folders[0]] * 4, expected, **protection))
    reject('wrong executable', lambda: verify.save_sessions(folders, '0' * 64, **protection))
    reject(label + ' as external replacement', lambda: verify.save_sessions(folders, expected))
    read = Path.read_bytes
    mutations = [('report.json', 'replacement_ns', 0), ('exit.json', 'killed', True),
                 ('dirty.json', 'inputTargets', []), ('conflict.json', 'root', {}), ('saved.json', 'root', {})]
    if metadata:
        other = 'stream' if metadata == 'hardlink' else 'hardlink'
        reject(metadata + ' as ' + other, lambda: verify.save_sessions(folders, expected, metadata=other))
        before = verify.load(folders[0] / 'report.json')['metadata_before']
        mutations.extend([('report.json', 'metadata', other), ('report.json', 'metadata_removed', False)])
        for field, value in [('digest', '0' * 64), ('links', 0), ('identity', [0, 0]), ('alias', not before['alias'])]:
            mutations.append(('report.json', 'metadata_after', {**before, field: value}))
    elif deny_write:
        reject('DACL as read-only', lambda: verify.save_sessions(folders, expected, readonly=True))
        acl = verify.load(folders[0] / 'report.json')['acl']
        for stage, row in acl.items():
            for change in [dict(blocked=not row['blocked']), dict(owner_dacl='0' * 64)]:
                mutations.append(('report.json', 'acl', {**acl, stage: {**row, **change}}))
        mutations.append(('report.json', 'deny_write', False))
    else:
        mutations.extend([('report.json', 'protected_before', False), ('report.json', 'protected_after', False),
                          ('report.json', 'protected_retry', True)])
    for name, field, value in mutations:
        def altered(path):
            raw = read(path)
            if path != folders[0] / name:
                return raw
            return json.dumps({**json.loads(raw), field: value}).encode()

        with patch.object(Path, 'read_bytes', altered):
            reject(label + ' ' + name + ' ' + field, check)


def check_linux_permissions(folder, shared=False, metadata=False):
    expected = verify.load(folder / 'report.json')['sha256']

    def check():
        return verify.linux_permissions_evidence(folder, expected, shared=shared, metadata=metadata)

    print('PASS Linux permissions', check())
    reject('mismatched permission scenario', lambda: verify.linux_permissions_evidence(folder, expected, not shared))
    for kind in (('hardlink', 'xattr') if metadata else ('readonly', 'link')):
        if metadata:
            changed(folder, check, 'report.json', lambda r: r['cases'][kind].update(removed=False))
            for field, value in [('inode', 0), ('links', 0), ('value', 'bad')]:
                changed(folder, check, 'report.json', lambda r: r['cases'][kind]['after'].update({field: value}))
        if shared:
            for key, value in [('saved_owner', -1), ('saved_group', -1), ('retry_mode', 0o600),
                               ('saved_mode', 0o600), ('draft_mode', 0o640)]:
                changed(folder, check, 'report.json', lambda r: r['cases'][kind].update({key: value}))
        for key, value in [('link', 'unexpected'), ('saved_mode', 0o644), ('draft_mode', 0o644),
                           ('protected_mode', 0o777), ('saved', '0' * 64), ('draft', '0' * 64)]:
            changed(folder, check, 'report.json', lambda r: r['cases'][kind].update({key: value}))
        changed(folder, check, kind + '/dirty.json', lambda r: r.update(inputTargets=[]))
        changed(folder, check, kind + '/blocked.json', lambda r: r.update(root={}))
        changed(folder, check, kind + '/saved.json', lambda r: r.update(root={}))
        changed(folder, check, kind + '/exit.json', lambda r: r.update(killed=True))


def check_precheck(folder, release):
    win = verify.load(release / 'release.json')
    report = verify.load(folder / 'report.json')
    verify.require(report['requested'] == 30, 'Use a 30-second idle precheck')

    def short_run():
        return verify.portable_idle_evidence(folder, win, 30)

    print('PASS idle precheck', json.dumps(short_run()))
    reject('precheck as 48h', lambda: verify.portable_idle_evidence(folder, win))
    for relative, edit in [
        ('report.json', lambda r: r.update(package_sha256='0'*64)),
        ('report.json', lambda r: r['cases']['cpu'].update(pid=r['cases']['default']['pid'])),
        ('report.json', lambda r: r['cases']['default'].update(backend='cpu')),
        ('cpu/exit.json', lambda r: r.update(killed=True)),
        ('cpu/exit.json', lambda r: r.update(pid=r['pid'] + 1)),
        ('default/progress.json', lambda r: r.update(samples=0)),
        ('report.json', lambda r: r['cases']['cpu'].update(samples_sha256='0'*64)),
    ]:
        changed(folder, short_run, relative, edit)
    state = report['cases']['default']
    lines = (folder / 'default/samples.jsonl').read_bytes().splitlines()
    rows = [json.loads(line) for line in lines]
    reject('truncated idle data', lambda: verify.idle_metrics(rows[:-1], state))
    reject('idle clock', lambda: verify.idle_metrics(rows, dict(state, timestamp=state['start'])))
    for field, bad in [('wall', -1), ('wall', rows[0]['wall']), ('user', 0), ('private_mib', float('nan'))]:
        altered = [dict(r) for r in rows]
        altered[4][field] = bad
        reject('idle ' + field, lambda: verify.idle_metrics(altered, state))
    for key in ('user', 'private_mib', 'handles', 'threads', 'gdi_objects', 'user_objects'):
        altered = [dict(r) for r in rows]
        altered[-1][key] += 48
        reject('late idle ' + key, lambda: verify.idle_metrics(altered, dict(state, latest=altered[-1])))


def check_publication(folder, sdk):
    folder = folder.resolve(strict=True)
    compiler = verify.sha(sdk / 'toolchain/zanc.exe')

    def check():
        return verify.publication_evidence(folder, sdk, compiler)

    print('PASS publication', check())
    reject('wrong compiler', lambda: verify.publication_evidence(folder, sdk, '0'*64))
    for edit in [lambda r: r['runs'].update(locked=0),
                 lambda r: r['runs'].pop('archive-interrupted'),
                 lambda r: r['libzantimer.a'].update(stamp='0'*64),
                 lambda r: r['zanc2_zanrt_core.obj'].update(artifact='0'*64),
                 lambda r: r['evidence']['cold']['command'].remove('--strict-runtime'),
                 lambda r: r['evidence']['warm'].update(log=r['evidence']['cold']['log']),
                 lambda r: r['evidence']['archive-repaired'].update(output='0'*64),
                 lambda r: r['evidence']['interrupted'].update(program='0'*64)]:
        changed(folder, check, 'report.json', edit)
    read = Path.read_text
    for name in ('locked', 'archive-locked'):
        with patch.object(Path, 'read_text', lambda p, **kw: read(p, **kw).replace(
                'cannot build pure-Zan', 'unexpected error') if p == folder / (name + '.log') else read(p, **kw)):
            reject('wrong diagnostic ' + name, check)


def check_parallel(sdk, normal, checked):
    manifest = sdk / 'sdk-bootstrap-candidate.json'
    files = {row['path']: row['sha256'] for row in verify.load(manifest)['files']}
    identity = dict(compiler=files['toolchain/zanc.exe'], manifest=verify.sha(manifest))
    for folder, mode in ((normal, False), (checked, True)):
        folder = folder.resolve(strict=True)

        def check():
            return verify.parallel_evidence(folder, sdk, identity, files, mode)

        print('PASS parallel', mode, check())
        changed(folder, check, 'report.json', lambda r: r.update(checked=not mode))
        changed(folder, check, 'report.json', lambda r: r['groups'].pop('cold-02'))
        changed(folder, check, 'report.json', lambda r: r['groups']['cold-01'].pop('app_update'))
        changed(folder, check, 'report.json', lambda r: r.update(manifest='0'*64))

        def no_overlap(report):
            group = report['groups']['cold-00']
            row = group['app_update']
            row['start'] = group['app_update_persistence']['end']
            row['end'] = row['start'] + 1

        changed(folder, check, 'report.json', no_overlap)
        for field in ('compile_sha256', 'program', 'source', 'expected', 'output'):
            changed(folder, check, 'report.json',
                    lambda r: r['groups']['cold-00']['app_update'].update({field: '0'*64}))
        changed(folder, check, 'report.json',
                lambda r: r['groups']['cold-01']['app_update']['command'].remove('--strict-runtime'))
        md5 = 'packages/Zan.Security/src/Zan/Security/Cryptography/Md5.zan'
        with patch.dict(files, {md5: '0'*64}):
            reject('SDK source mismatch', check)


def check_cache(folder):
    cache = folder / 'cold-00/runtime'

    def check():
        return verify.runtime_cache_evidence(cache)

    print('PASS cache files', len(check()))
    entries = list(cache.iterdir())
    for name in ('zanc2_zanrt_core.obj', 'libzancrypto.a.lock', 'libzantimer.a.stamp'):
        with patch.object(Path, 'iterdir', return_value=[p for p in entries if p.name != name]):
            reject('missing ' + name, check)
    with patch.object(Path, 'iterdir', return_value=entries + [cache / 'zanc2_zanrt_core.obj.tmp.1']):
        reject('uncommitted cache file', check)
    read = Path.read_bytes
    for data in (b'', b'broken', b'-' * 32):
        with patch.object(Path, 'read_bytes', lambda p: data if p.name == 'libzancrypto.a.stamp' else read(p)):
            reject('bad archive stamp', check)


def check_branch(folder, expected):
    from route_ports import canvas, check_branch as pixels, verify as verify_capture

    print('PASS branch', verify_capture(folder, expected, branch=True))
    reject('branch wrong program', lambda: verify_capture(folder, '0'*64, branch=True))
    reject('branch as relationship', lambda: verify_capture(folder, expected))
    image = canvas(folder, 0)
    pixels(image)
    for name, rect, color in (
            ('broken upper segment', (539, 456, 544, 466), 'white'),
            ('broken lower segment', (556, 609, 561, 619), 'white'),
            ('broken vertical span', (516, 540, 544, 545), 'white'),
            ('button over text', (639, 546, 651, 557), '#2563eb'),
            ('missing topic text', (585, 594, 708, 634), 'white'),
            ('missing quick add', (778, 446, 808, 476), 'white')):
        altered = image.copy()
        altered.paste(color, rect)
        reject(name, lambda: pixels(altered))


def check_offset(default, cpu, linux, expected):
    import route_ports

    def damage(image, boxes, x11):
        route_ports.check_offset(image, x11)
        for name, rect in zip(('start', 'arrow', 'span', 'crossing', 'topic'), boxes, strict=True):
            altered = image.copy()
            altered.paste('#f97316' if name == 'crossing' else 'white', rect)
            reject('offset ' + name, lambda: route_ports.check_offset(altered, x11))

    for folder, backend in ((default, 'default'), (cpu, 'cpu')):
        result = route_ports.verify(folder, expected, backend=backend, offset=True)
        print('PASS offset', backend, result)
        reject('offset as midpoints', lambda: route_ports.verify(folder, expected, backend=backend))
        reject('wrong offset backend', lambda: route_ports.verify(
            folder, expected, backend='cpu' if backend == 'default' else 'default', offset=True))
        damage(route_ports.canvas(folder, 0), [(426, 619, 437, 631), (1019, 618, 1036, 632),
               (520, 612, 565, 625), (457, 639, 480, 641), (1016, 637, 1094, 665)], False)
    elf = verify.load(linux / 'branch/metrics.json')['elf']

    def check():
        return route_ports.verify_linux(linux, elf, offset=True)

    print('PASS Linux offset', check()['offset'])
    changed(linux, check, 'offset/metrics.json', lambda r: r.update(elf='0'*64), reader=route_ports)
    damage(route_ports.canvas(linux / 'offset', 0, (0, 32, 1360, 808)),
           [(215, 362, 221, 368), (441, 360, 452, 369), (266, 358, 292, 366),
            (228, 371, 235, 373), (443, 370, 471, 380)], True)


def check_folding(default, cpu, expected):
    from route_ports import canvas, check_fold, verify as verify_capture

    for folder, backend in ((default, 'default'), (cpu, 'cpu')):
        print('PASS fold', backend, verify_capture(folder, expected, branch=True, backend=backend, fold=True))
        wrong = 'cpu' if backend == 'default' else 'default'
        reject('wrong fold backend', lambda: verify_capture(folder, expected, branch=True, backend=wrong, fold=True))
        before, closed, reopened = (canvas(folder, i) for i in range(3))
        reject('inactive fold control', lambda: check_fold(before, before, reopened))
        reject('still collapsed', lambda: check_fold(before, closed, closed))
        for name, rect in [('missing root', (560, 425, 680, 490)), ('missing wall', (590, 525, 708, 570))]:
            altered = closed.copy()
            altered.paste('white', rect)
            reject(name, lambda: check_fold(before, altered, reopened))


def check_linux_routes(root):
    import route_ports

    expected = verify.load(root / 'branch/metrics.json')['elf']

    def check():
        return route_ports.verify_linux(root, expected)

    print('PASS X11', check())
    reject('wrong Linux program', lambda: route_ports.verify_linux(root, '0' * 64))
    for case in ('branch', 'ports'):
        for edit in (lambda r: r.update(exit=1),
                     lambda r: r.update(elf='0' * 64),
                     lambda r: r['server'].update(resolution=[96, 96]),
                     lambda r: r['server']['interfaces'].append('eth0: 0'),
                     lambda r: r['files'].update({'test.xmind': '0' * 64}),
                     lambda r: r['files'].pop('map0.zpx')):
            changed(root, check, f'{case}/metrics.json', edit, reader=route_ports)

    original = route_ports.canvas
    for fault in ('broken detour', 'inactive button', 'still folded', 'crossed topic'):
        def altered(folder, i, geometry):
            if folder.name == 'branch':
                if fault == 'inactive button' and i == 1:
                    i = 0
                if fault == 'still folded' and i == 2:
                    i = 1
            image = original(folder, i, geometry)
            if fault == 'broken detour' and folder.name == 'branch' and i != 1:
                image.paste('white', (188, 331, 193, 338))
            if fault == 'crossed topic' and folder.name == 'ports':
                image.paste((255, 100, 0), (205, 378, 228, 379))
            return image

        with patch.object(route_ports, 'canvas', altered):
            reject(f'X11 {fault}', check)


def check_linux_fonts(root, noto, noto_deb, wqy, wqy_deb):
    import route_ports

    expected = verify.load(root / 'branch/metrics.json')['elf']
    for folder, package, deb, other in ((noto, 'fonts-noto-cjk', noto_deb, wqy_deb),
                                        (wqy, 'fonts-wqy-microhei', wqy_deb, noto_deb)):
        def check():
            return route_ports.verify_linux_font(folder, expected, package, deb)

        print('PASS Linux font', package, check()['title'])
        reject('missing font', lambda: route_ports.verify_linux_font(root, expected, package, deb))
        reject('wrong DEB', lambda: route_ports.verify_linux_font(folder, expected, package, other))
        for field in ('package', 'sha256', 'faces'):
            changed(folder, check, 'ports/metrics.json', lambda r: r['font'].update({field: []}),
                    reader=route_ports)
        # Replace just the outline title. The branch canvas must remain intact.
        source = folder / 'branch/map0.zpx'
        raw = (root / 'branch/map0.zpx').read_bytes()
        altered = bytearray(source.read_bytes())
        for y in range(72, 106):
            start = 24 + 4 * (1360 * y + 10)
            altered[start:start+392] = raw[start:start+392]
        data = bytes(altered)
        read = Path.read_bytes
        with patch.object(Path, 'read_bytes', lambda p: data if p == source else read(p)):
            reject('missing Chinese glyphs', check)


def check_recovery_overlap(folder, expected, *, save=False):
    def check():
        return verify.parallel_recovery_evidence(folder, expected, save=save)

    print('PASS concurrent save' if save else 'PASS concurrent recovery', check())
    changed(folder, check, 'report.json', lambda r: r.update(complete=False))
    changed(folder, check, 'report.json', lambda r: r['batches'].pop())
    changed(folder, check, 'report.json', lambda r: r['batches'][0].update(mask=0))
    changed(folder, check, 'report.json', lambda r: r['batches'][0]['cases'].pop('default-000'))
    for field in ('mask', 'pid', 'runtime'):
        changed(folder, check, 'report.json',
                lambda r: r['batches'][0]['cases']['cpu-000'].update({field: 0}))
    if save:
        for field in ('elapsed', 'saved', 'draft'):
            changed(folder, check, 'report.json', lambda r: r['cases']['cpu-000'].update({field: 0}))
        changed(folder, check, 'report.json', lambda r: r.update(passed=False))
        changed(folder, check, 'cpu-000/exit.json', lambda r: r.update(killed=True))
        changed(folder, check, 'cpu-000/ready.json', lambda r: r.update(inputTargets=[]))
        return

    def serial(report):
        rows = report['batches'][0]['cases']
        rows['cpu-000']['running'] = rows['default-000']['before_exit']
        rows['cpu-000']['before_exit'] = rows['cpu-000']['running'] + 1

    changed(folder, check, 'report.json', serial)


def check_symbols(folder, release, expected):
    win = verify.load(release / 'release.json')
    verify.require(win['testedExe'] == expected, 'Different symbol and recovery builds')

    def check():
        return verify.windows_symbols_evidence(folder, win)

    print('PASS symbols', check())
    for field in ('program', 'compiler', 'linker', 'timestamp'):
        changed(folder, check, 'report.json', lambda r: r.update({field: 0}))
    for name in ('link/ZanMind.exe', 'link/ZanMind.map', 'link.tar', 'link/response.txt'):
        changed(folder, check, 'report.json', lambda r: r['files'].update({name: '0' * 64}))


def check_runtime(cold, expected):
    verify.cold_evidence(cold, expected)
    verify.recovery_runtime(cold)
    case = cold / 'cpu-000'
    log = case / 'Zan/logs/zan_crash.log'
    raw = log.read_bytes()
    read = Path.read_bytes
    for name, data in (
            ('truncated', raw.splitlines()[0]),
            ('duplicate', raw + raw),
            ('other thread', raw.replace(b'tid=', b'tid=1', 1)),
            ('first chance', raw.replace(b'first-chance=0', b'first-chance=1')),
            ('logged', raw.replace(b'logged=0', b'logged=1')),
            ('recovered', raw.replace(b'recovered=0', b'recovered=1'))):
        with patch.object(Path, 'read_bytes', lambda p: data if p == log else read(p)):
            reject('runtime ' + name, lambda: verify.runtime_session(case))
    for diagnostic in (b'[zan-rt] guard (arc-guard): over-release / double-free detected\n',
                       b'zan runtime: fatal (mem): invalid free\n', b'Unhandled exception'):
        with patch.object(Path, 'read_bytes', lambda p: diagnostic if p == case / 'diagnostics.log' else read(p)):
            reject('runtime stderr with clean exit ' + diagnostic.decode().strip(), lambda: verify.runtime_session(case))
    changed(case, lambda: verify.runtime_session(case), 'exit.json', lambda r: r.update(pid=r['pid'] + 1))


def check_installers(sdk, windows, linux, expected):
    manifest = sdk / 'sdk-bootstrap-candidate.json'
    files = {row['path']: row['sha256'] for row in verify.load(manifest)['files']}
    identity = dict(manifest=verify.sha(manifest), sdk_zip=verify.sha(sdk.with_name(sdk.name + '.zip')))

    def pass_skipped(report):
        name, _ = report['skipped'].pop()
        report['passed'].append(name)

    def omit(report, method):
        name, = [name for name in report['passed'] if name.endswith('.' + method)]
        report['passed'].remove(name)
        report['ran'] -= 1

    for folder, platform in ((windows, 'win32'), (linux, 'linux')):
        def check():
            return verify.installer_evidence(folder, platform, identity, files, expected)

        print('PASS installers', platform, check())
        for field in ('archive', 'manifest', 'log'):
            changed(folder, check, 'report.json', lambda r: r.update({field: '0'*64}))
        changed(folder, check, 'report.json', lambda r: r.update(exit=1))
        changed(folder, check, 'report.json', lambda r: r['scripts'].pop('scripts/zan_installer.py'))
        changed(folder, check, 'report.json', lambda r: r['tests'].clear())
        changed(folder, check, 'report.json', lambda r: r['external_tools'].clear())
        changed(folder, check, 'report.json', lambda r: r['skipped'][0].__setitem__(1, 'other reason'))
        changed(folder, check, 'report.json', pass_skipped)
        changed(folder, check, 'report.json', lambda r: r['passed'].append(r['passed'][0]))
        for method in ('test_requested_signature_must_verify', 'test_persistent_read_failure_preserves_existing_pair',
                       'test_parallel_publish_reuses_identical_pair', 'test_real_apksigner_round_trip_and_tampering'):
            changed(folder, check, 'report.json', lambda r: omit(r, method))
        if platform == 'win32':
            changed(folder, check, 'report.json', lambda r: r.update(msi_payload='0'*64))
            changed(folder, check, 'report.json', lambda r: omit(r, 'test_transient_sharing_violation_checks_winner_again'))
            changed(folder, check, 'report.json', lambda r: omit(r, 'test_msi_lifecycle'))
        else:
            changed(folder, check, 'report.json', lambda r: omit(r, 'test_real_signed_deb_and_tampering'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot-transaction', type=Path, required=True)
    parser.add_argument('--soak', type=Path, required=True)
    parser.add_argument('--rest-precheck', type=Path, required=True)
    parser.add_argument('--recovery-rotation', type=Path)
    parser.add_argument('--snapshot-creation', type=Path)
    parser.add_argument('--linux-creation', type=Path)
    parser.add_argument('--portable-stop', type=Path, nargs=2)
    parser.add_argument('--idle-precheck', type=Path, nargs=2, metavar=('PRECHECK', 'RELEASE'))
    parser.add_argument('--parallel-inputs', type=Path, nargs=3, metavar=('SDK_DIR', 'NORMAL', 'CHECKED'))
    parser.add_argument('--sdk-cache-stress', type=Path)
    parser.add_argument('--sdk-publication', type=Path)
    parser.add_argument('--installer-inputs', type=Path, nargs=3, metavar=('SDK_DIR', 'WINDOWS', 'LINUX'))
    parser.add_argument('--cold', type=Path, help='Windows cold recovery sessions with original runtime logs')
    parser.add_argument('--readonly', type=Path, action='append', help='Four read-only save sessions')
    parser.add_argument('--deny-write', type=Path, action='append', help='Four ACL denial sessions')
    parser.add_argument('--hardlink', type=Path, action='append', help='Four linked document sessions')
    parser.add_argument('--stream', type=Path, action='append', help='Four named stream sessions')
    parser.add_argument('--linux-permissions', type=Path)
    parser.add_argument('--linux-shared', type=Path)
    parser.add_argument('--linux-metadata', type=Path)
    parser.add_argument('--parallel-recovery', type=Path)
    parser.add_argument('--parallel-save', type=Path)
    parser.add_argument('--windows-symbols', type=Path, nargs=2, metavar=('SYMBOLS', 'RELEASE'))
    parser.add_argument('--branch', type=Path, help='Windows blocked parent-child canvas capture')
    parser.add_argument('--fold-routes', type=Path, nargs=2, metavar=('DEFAULT', 'CPU'))
    parser.add_argument('--offset-routes', type=Path, nargs=2, metavar=('DEFAULT', 'CPU'))
    parser.add_argument('--linux-routes', type=Path)
    parser.add_argument('--linux-fonts', type=Path, nargs=4, metavar=('NOTO', 'NOTO_DEB', 'WQY', 'WQY_DEB'))
    parser.add_argument('--linux-recovery', type=Path)
    parser.add_argument('--linux-protection', type=Path)
    parser.add_argument('--windows-protection', type=Path, nargs=2, metavar=('REPLACE', 'TOUCH'))
    parser.add_argument('--linux-transaction', type=Path)
    args = parser.parse_args()
    txn = args.snapshot_transaction
    expected = verify.load(txn / 'report.json')['sha256']

    def transaction():
        verify.snapshot_transaction_evidence(txn, expected)

    def soak():
        verify.soak_evidence(args.soak, expected)

    transaction()
    soak()
    changed(args.soak, soak, 'summary.json', lambda r: r.update(pid=r['pid'] + 1))
    changed(args.soak, soak, 'summary.json', lambda r: r.update(terminated_by_runner=True))
    reject('short soak as 48h', lambda: verify.soak_evidence(args.soak, expected, long_run=True))
    if args.parallel_inputs:
        check_parallel(*args.parallel_inputs)
    if args.sdk_cache_stress:
        check_cache(args.sdk_cache_stress)
    if args.sdk_publication:
        if not args.parallel_inputs:
            parser.error('--sdk-publication requires --parallel-inputs')
        check_publication(args.sdk_publication, args.parallel_inputs[0])
    if args.installer_inputs:
        check_installers(*args.installer_inputs, expected)
    if args.cold:
        check_runtime(args.cold, expected)
    if args.readonly:
        check_save_permissions(args.readonly, expected)
    if args.deny_write:
        check_save_permissions(args.deny_write, expected, deny_write=True)
    for kind in ('hardlink', 'stream'):
        if sessions := getattr(args, kind):
            check_save_permissions(sessions, expected, metadata=kind)
    if args.linux_permissions:
        check_linux_permissions(args.linux_permissions)
    if args.linux_shared:
        check_linux_permissions(args.linux_shared, shared=True)
    if args.linux_metadata:
        check_linux_permissions(args.linux_metadata, metadata=True)
    if args.parallel_recovery:
        check_recovery_overlap(args.parallel_recovery, expected)
    if args.parallel_save:
        check_recovery_overlap(args.parallel_save, expected, save=True)
    if args.windows_symbols:
        check_symbols(*args.windows_symbols, expected)
    if args.branch:
        check_branch(args.branch, expected)
    if args.fold_routes:
        check_folding(*args.fold_routes, expected)
    if args.offset_routes:
        if not args.linux_routes:
            parser.error('--offset-routes requires --linux-routes')
        check_offset(*args.offset_routes, args.linux_routes, expected)
    if args.linux_routes:
        check_linux_routes(args.linux_routes)
    if args.linux_fonts:
        if not args.linux_routes:
            parser.error('--linux-fonts requires --linux-routes')
        check_linux_fonts(args.linux_routes, *args.linux_fonts)
    if args.idle_precheck:
        check_precheck(*args.idle_precheck)
    if args.linux_transaction:
        root = args.linux_transaction
        elf = verify.load(root / 'report.json')['sha256']

        def deletion():
            verify.snapshot_transaction_evidence(root, elf, True)

        deletion()
        changed(root, deletion, 'archive-busy/attempt/state.json', lambda r: r.update(exists=False))
        changed(root, deletion, 'index-busy/retry/state.json', lambda r: r.update(visible=True))
        changed(root, deletion, 'kill-before-delete/interrupted/exit.json', lambda r: r.update(killed=False))
    if args.linux_recovery:
        root = args.linux_recovery
        elf = verify.load(root / 'report.json')['sha256']

        def recovery():
            verify.linux_recovery_evidence(root, elf)

        recovery()
        changed(root, recovery, 'cold/default-000/offer.json', lambda r: r.update(inputTargets=[]))
        changed(root, recovery, 'save/default-000/ready.json', lambda r: r.update(inputTargets=[]))
        changed(root, recovery, 'save/cpu-000/exit.json', lambda r: r.update(killed=True))
        changed(root, recovery, 'report.json', lambda r: r['environment'].update(interfaces=['eth0:']))
    if args.windows_protection:
        replace, touch = args.windows_protection

        def windows_protection():
            verify.windows_protection_evidence(replace, touch, expected)

        windows_protection()
        changed(replace, windows_protection, 'cpu-000/ready.json', lambda r: r.update(inputTargets=[]))
        changed(replace, windows_protection, 'report.json', lambda r: r['cases']['cpu-000'].update(retained='0'*64))
        changed(touch, windows_protection, 'report.json', lambda r: r['cases']['default-000'].update(before_ns=0))
        changed(touch, windows_protection, 'report.json', lambda r: r['cases']['cpu-000'].update(after_ns=0))
        reject('swapped Windows draft modes', lambda: verify.windows_protection_evidence(touch, replace, expected))
    if args.linux_protection:
        root = args.linux_protection
        elf = verify.load(root / 'report.json')['sha256']

        def protection():
            verify.linux_recovery_evidence(root, elf, True)

        protection()
        changed(root, protection, 'touch/report.json', lambda r: r['cases']['cpu-000'].update(before_ns=0))
        changed(root, protection, 'replace/report.json', lambda r: r['cases']['default-000'].update(retained='0'*64))
    for path, linux in [(args.snapshot_creation, False), (args.linux_creation, True)]:
        if path is None:
            continue
        identity = verify.load(path / 'report.json')['sha256'] if linux else expected

        def creation():
            verify.creation_evidence(path, identity, linux)

        creation()
        for relative, edit in [
            ('kill-before-publish/interrupted/exit.json', lambda r: r.update(killed=False)),
            ('kill-before-publish/reserved.json', lambda r: r[0].update(zanMindPendingCreation='0'*64)),
            ('simulate-published/ZanMind/snapshots/index.json', lambda r: r.pop()),
            ('simulate-replaced/ZanMind/snapshots/index.json', lambda r: r[1].update(archiveSha256='0'*64)),
            ('simulate-conflict/reserved.json', lambda r: r[0].pop('zanMindPendingRemoval')),
        ]:
            changed(path, creation, relative, edit)
        if linux:
            changed(path, creation, 'report.json', lambda r: r['environment'].update(interfaces=['eth0:']))
            changed(path, creation, 'disk-0/attempt/failed.json', lambda r: r.update(inputTargets=[]))
            changed(path, creation, 'disk-2/failed-index.json', lambda r: r.clear())
            changed(path, creation, 'report.json', lambda r: r['disk'].pop('disk-0'))
    if args.portable_stop is not None:
        def update():
            verify.update_evidence(*args.portable_stop, expected)

        update()
        for relative, edit in [
            ('report.json', lambda r: r['mixed'].update(r['target'])),
            ('report.json', lambda r: r['rolled_back'].update(r['target'])),
            ('journal.json', lambda r: r.update(sha256='0'*64)),
            ('offline/manifest.json', lambda r: r.update(packageSha256='0'*64)),
            ('rollback_start/default-000/exit.json', lambda r: r.update(killed=True)),
            ('retry_start/default-000/dismissed.json', lambda r: r.update(inputTargets=[
                dict(name='RecoveryRestore', visible=True, enabled=True)])),
        ]:
            changed(args.portable_stop[0], update, relative, edit)
    if args.recovery_rotation is not None:
        def rotation():
            verify.rotation_evidence(args.recovery_rotation, expected)
        rotation()
        for relative, edit in [
            ('report.json', lambda r: r['cases']['cpu'].update(locks_sha256='0'*64)),
            ('default/36.json', lambda r: r.update(inputTargets=[])),
            ('cpu/exit.json', lambda r: r.update(killed=True)),
        ]:
            changed(args.recovery_rotation, rotation, relative, edit)
    print('PASS unmodified reports')
    for relative, edit in [
        ('report.json', lambda r: r['passed'].pop()),
        ('index-busy/attempt/state.json', lambda r: r.update(exists=False)),
        ('archive-busy/retry/state.json', lambda r: r.update(visible=True)),
        ('active/attempt/after.json', lambda r: r.update(inputTargets=[])),
        ('kill-before-delete/interrupted/exit.json', lambda r: r.update(killed=False)),
        ('kill-before-delete/pending.json', lambda r: r[0].update(zanMindPendingRemoval='0'*64)),
        ('simulate-after-delete/ZanMind/snapshots/index.json', lambda r: r[0].update(archiveSha256='0'*64)),
        ('simulate-legacy/ZanMind/snapshots/index.json', lambda r: r[1].update(archiveSha256='0'*64)),
        ('simulate-legacy/ZanMind/snapshots/index.json', lambda r: r[1].pop('extra')),
    ]:
        changed(txn, transaction, relative, edit)
    for edit in [lambda r: r.update(elapsed_seconds=172800),
                 lambda r: r['private_mib'].update(slope_per_cycle=10),
                 lambda r: r['idle']['tail_median'].update(handles=1),
                 lambda r: r.update(sampling_gaps=[{'seconds': 9}])]:
        changed(args.soak, soak, 'summary.json', edit)
    p = args.rest_precheck
    report = verify.load(p / 'summary.json')
    log = (p / 'results.log').read_text(encoding='utf-8').splitlines()
    with (p / 'samples.csv').open(encoding='utf-8', newline='') as stream:
        rows = list(csv.DictReader(stream))
    print('PASS rest timeline', verify.soak_timeline(report, rows, log))
    def interactions():
        verify.soak_interactions(p, report, log)

    interactions()
    changed(p, interactions, '1-ai.json', lambda r: r.update(inputTargets=[]))
    changed(p, interactions, '2-end.json', lambda r: next(
        b for b in r['inputTargets'] if b['name'] == 'BtnZoomReset').update(text='120%'))
    reject('missing palette interaction', lambda: verify.soak_interactions(
        p, report, [line for line in log if line != 'clickid @BtnCmd (retained)']))
    reject('wrong soak fixture', lambda: verify.soak_interactions(p, dict(report, input_sha256='0'*64), log))
    # Change only the unpacked task payload, keeping the ZIP receipt and interaction log.
    read = zipfile.ZipFile.read
    for before, after in [(b'Soak task 03', b'Soak task 30'), (b'task-0', b'task-9'), (b'Tag-5', b'Tag-4')]:
        with patch.object(zipfile.ZipFile, 'read', lambda archive, name: read(archive, name).replace(before, after)):
            reject('changed soak task ' + before.decode(), interactions)
    last = [row for row in rows if row['cycle_end']][-1]

    def checkpoint():
        verify.soak_checkpoint(p, report, last)

    checkpoint()
    changed(p, checkpoint, 'progress.json', lambda r: r.update(pid=0))
    changed(p, checkpoint, 'progress.json', lambda r: r.update(elapsed=0))
    changed(p, checkpoint, 'progress.json', lambda r: r['latest'].update(handles=1))
    reject('sampling gap', lambda: verify.soak_timeline(report, [r for r in rows if float(r['seconds']) > 6], log))
    reject('rest phases', lambda: verify.soak_timeline(
        report, [dict(r, phase='measure') if r['phase'] == 'rest' else r for r in rows], log))
    reject('missing script wait', lambda: verify.soak_timeline(
        report, rows, [s for s in log if s != 'wait ' + str(report['rest_seconds'] * 1000)]))


if __name__ == '__main__':
    main()
