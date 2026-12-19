"""Offline reconciliation of local SDK, Windows and Linux acceptance evidence."""
import argparse
import csv
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import struct
from statistics import linear_regression, median
import subprocess
import zipfile


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verified(path, expected):
    require(sha(path) == expected, f'Checksum mismatch for {path.name}')
    receipt = path.with_name(path.name + '.sha256').read_text(encoding='utf-8-sig').strip()
    require(receipt == f'{expected}  {path.name}', f'Invalid checksum receipt for {path.name}')


def sdk_evidence(path, bootstrap):
    proof = load(bootstrap / 'sdk-bootstrap-acceptance.json')
    require(proof['phase'] == 'local-bootstrap-accepted', 'SDK acceptance incomplete')
    verified(path, proof['archive']['sha256'])
    with zipfile.ZipFile(path) as archive:
        raw = archive.read(path.stem + '/sdk-bootstrap-candidate.json')
    manifest = json.loads(raw)
    canonical = json.dumps(manifest, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode()
    require(hashlib.sha256(canonical).hexdigest() == proof['candidate_sha256'], 'Unrelated SDK manifest')
    files = {item['path']: item['sha256'] for item in manifest['files']}
    compiler = files['toolchain/zanc.exe']
    require(proof['default_compiler']['sha256'] == compiler, 'Wrong bootstrap compiler')
    require(proof['version'] == proof['default_version'] and proof['version'].split()[1] == manifest['version'],
            'Compiler and SDK versions differ')
    second, third = proof['generations']
    require(second['normalized_sha256'] == third['normalized_sha256'], 'Bootstrap did not converge')
    for generation, record in enumerate((second, third), 2):
        require(sha(bootstrap / f'gen{generation}.exe') == record['artifact']['sha256'], 'Changed bootstrap result')
    logs = {PureWindowsPath(record['path']).name: record['sha256'] for record in proof['logs']}
    require(len(logs) == len(proof['logs']) and
            {'compile-core.json', 'gen2-compile.json', 'gen3-compile.json',
             'compile-probe.json', 'run-probe.json'} <= logs.keys(), 'Incomplete bootstrap logs')
    for name, digest in logs.items():
        require(name.endswith('.json') and sha(bootstrap / name) == digest
                and load(bootstrap / name)['exit_code'] == 0, f'Invalid bootstrap log {name}')
    probe = proof['probe']
    require(sha(bootstrap / 'core.obj') == proof['core']['sha256']
            and sha(bootstrap / 'probe.exe') == probe['artifact']['sha256']
            and probe['runtime_log']['sha256'] == logs['run-probe.json']
            and probe['compile_log']['sha256'] == logs['compile-probe.json']
            and load(bootstrap / 'run-probe.json')['stdout'].strip() == 'sdk-selfhost-consumption-probe',
            'Bootstrap probe evidence differs')
    return {'sdk': manifest['version'], 'sdk_zip': proof['archive']['sha256'], 'compiler': compiler,
            'manifest': hashlib.sha256(raw).hexdigest(), 'bootstrap': third['normalized_sha256']}, files


def runtime_cache_evidence(folder):
    names = {p.name for p in folder.iterdir()}
    objects = {name for name in names if name.endswith(('.a', '.obj'))}
    require({'libzancrypto.a', 'libzancrash.a', 'libzantimer.a', 'zanc2_zanrt_core.obj'} <= objects
            and names == {name + suffix for name in objects for suffix in ('', '.stamp', '.lock')},
            'Missing runtime artifact, lock, stamp or leftover temporary files')
    for name in objects:
        with (folder / name).open('rb') as stream:
            header = stream.read(8)
        require((header == b'!<arch>\n' if name.endswith('.a') else header.startswith(b'\x64\x86'))
                and (folder / name).stat().st_size > 64
                and re.fullmatch(rb'[a-f0-9]{32}', (folder / (name + '.stamp')).read_bytes())
                and (folder / (name + '.lock')).is_file(), f'Invalid cached artifact {name}')
    return {name: sha(folder / name) for name in sorted(names) if not name.endswith('.lock')}


def publication_evidence(folder, sdk, expected):
    folder = folder.resolve(strict=True)
    report = load(folder / 'report.json')
    compiler = (sdk / 'toolchain/zanc.exe').resolve(strict=True)
    code = folder / 'hello.zan'
    cases = {'cold': 0, 'warm': 0, 'locked': 1, 'repaired': 0, 'interrupted': 0,
             'archive-locked': 1, 'archive-repaired': 0, 'archive-interrupted': 0}
    require(sha(compiler) == report['compiler'] == expected and report['runs'] == cases
            and set(report['evidence']) == set(cases) and sha(code) == report['source']
            and code.read_text(encoding='utf-8') == 'using System;\nclass Program { static void Main(string[] args) '
            '{ Console.WriteLine(args[0]); } }\n', 'Wrong SDK, fixture or publication cases')
    cache = runtime_cache_evidence(folder / 'runtime')
    core, timer = 'zanc2_zanrt_core.obj', 'libzantimer.a'
    for unit in (core, timer):
        require(report[unit] == dict(artifact=cache[unit], stamp=cache[unit + '.stamp']),
                f'Changed repaired unit {unit}')
    for name, status in cases.items():
        row = report['evidence'][name]
        exe, output, log = (folder / (name + suffix) for suffix in ('.exe', '.out', '.log'))
        command = [str(compiler), str(code), '--auto-stdlib', '--strict-runtime', '-v', '-o', str(exe)]
        require(row['command'] == command and row['log'] == sha(log), f'Changed publication run {name}')
        lines = log.read_text(encoding='utf-8').splitlines()
        for unit in (core, timer):
            rebuilt = any(line.startswith('[runtime] ') and line.endswith('/runtime/' + unit) for line in lines)
            require(rebuilt == (name == 'cold' or name != 'warm' and name.startswith('archive-') == (unit == timer)),
                    f'Unexpected runtime build in {name} for {unit}')
        if status:
            message = ('cannot build pure-Zan runtime unit timer' if name.startswith('archive-')
                       else '[K0001] linking failed: cannot build pure-Zan core runtime')
            require(not exe.exists() and not output.exists() and any(message in line for line in lines)
                    and not any(line.startswith('[link] ') for line in lines), f'Unexpected lock failure {name}')
        else:
            require(any(line.startswith('[link] ') and str(exe) in line for line in lines)
                    and sha(exe) == row['program'] and sha(output) == row['output']
                    and output.read_bytes().splitlines() == [name.encode()], f'Changed publication result {name}')
    return dict(runs=cases, compiler=expected, report_sha256=sha(folder / 'report.json'))


def parallel_evidence(folder, sdk, identity, files, checked, *, check_cache=False, rounds=3):
    folder = folder.resolve(strict=True)
    sdk = sdk.resolve(strict=True)
    tests = Path(__file__).resolve().parents[2] / 'zan-packages-split/zan-appupdate/tests/conformance'
    compiler = sdk / 'toolchain/zanc.exe'
    report = load(folder / 'report.json')
    groups = [f'cold-{i:02}' for i in range(rounds)]
    require(rounds >= 3 and report['passed'] is True and report['checked'] is checked and report['rounds'] == rounds
            and sorted(report['groups']) == groups and sha(compiler) == report['compiler'] == identity['compiler']
            and sha(sdk / 'sdk-bootstrap-candidate.json') == report['manifest'] == identity['manifest'],
            'Wrong parallel test mode, rounds or SDK')
    md5 = 'packages/Zan.Security/src/Zan/Security/Cryptography/Md5.zan'
    deps = {}
    overlaps = []
    previous = 0
    for group in groups:
        pair = report['groups'][group]
        require(set(pair) == {'app_update', 'app_update_persistence'}, 'Incomplete parallel pair')
        core = folder / group / 'runtime/zanc2_zanrt_core.obj'
        compiled = False
        for name, row in pair.items():
            run = folder / group / name
            exe = run / (name + '.exe')
            source = tests / (name + '.zan')
            golden = source.with_suffix('.out')
            expected = [str(compiler), str(source), '--auto-stdlib', '--pkg-dir', str(sdk / 'packages'),
                        *(['--checked'] if checked else []), '--strict-runtime', '-v', '-o', str(exe)]
            require(row['command'] == expected and row['passed'] is True and row['compile'] == row['exit'] == 0
                    and math.isfinite(row['end']) and previous <= row['start'] < row['end'],
                    f'Incorrect parallel command, timing or exit for {group}/{name}')
            log, output = run / 'compile.log', run / 'output.log'
            require(all(sha(path) == row[key] for path, key in (
                (source, 'source'), (golden, 'expected'), (log, 'compile_sha256'), (exe, 'program'),
                (output, 'output'))) and output.read_bytes().splitlines() == golden.read_bytes().splitlines(),
                f'Changed parallel fixture or result for {group}/{name}')
            lines = log.read_text(encoding='utf-8').splitlines()
            compiled |= f'[runtime] compiling pure-Zan core (win-x64) -> {core.as_posix()}' in lines
            require(any(s.startswith('[link] ') and core.as_posix() in s for s in lines)
                    and [s.strip() for s in lines if s.strip().startswith('+ [entry]')] ==
                    ['+ [entry] ' + source.as_posix()], 'Incorrect parallel entry or shared runtime')
            paths = [Path(s.split(']', 1)[1].strip()).relative_to(sdk).as_posix()
                     for s in lines if s.strip().startswith('+ [auto]')]
            require(md5 in paths and len(set(paths)) == len(paths)
                    and set(paths) == deps.setdefault(name, set(paths)), 'Inconsistent installed sources')
        overlap = min(r['end'] for r in pair.values()) - max(r['start'] for r in pair.values())
        require(compiled and core.is_file() and overlap > 0, 'Missing cold compilation or concurrent execution')
        overlaps.append(round(overlap, 3))
        previous = max(r['end'] for r in pair.values())
    for path in set.union(*deps.values()):
        require(path in files and sha(sdk / path) == files[path], f'Changed SDK dependency {path}')
    result = dict(overlap_seconds=overlaps, dependencies={k: len(v) for k, v in deps.items()},
                  md5_source_sha256=files[md5], report_sha256=sha(folder / 'report.json'))
    if check_cache:
        result['cache'] = {group: runtime_cache_evidence(folder / group / 'runtime') for group in groups}
    return result


def installer_evidence(folder, platform, identity, files, exe):
    report = load(folder / 'report.json')
    scripts = {f'scripts/zan_{prefix}installer.py' for prefix in ('', 'windows_', 'unix_', 'mobile_')}
    require(report['platform'] == platform and report['exit'] == 0 and report['missing'] == []
            and report['manifest'] == identity['manifest'] and report['archive'] == identity['sdk_zip']
            and report['scripts'] == {name: files[name] for name in scripts},
            'Unrelated installer scripts, platform or SDK')
    repo = Path(__file__).resolve().parents[2] / 'zan-lang'
    tests = {f'tests/test_zan_{prefix}installer.py' for prefix in ('', 'unix_', 'mobile_')}
    require(report['tests'] == {name: sha(repo / name) for name in tests}, 'Changed installer test suite')
    tools = report['external_tools']
    for name in ('toolchain/apk-shell/apksigner.jar', 'toolchain/apk-shell/AndroidManifest.xml'):
        require(tools.get(name) == sha(repo / name), f'Changed external Android input {name}')
    required = {'test_real_apksigner_round_trip_and_tampering', 'test_mobile_receipt_uses_verified_bytes',
                'test_requested_signature_must_verify', 'test_parallel_publish_reuses_identical_pair',
                'test_persistent_read_failure_preserves_existing_pair'}
    if platform == 'win32':
        require(report['msi_payload'] == exe and report['payload_sdk_manifest'] == identity['manifest']
                and all(len(tools.get(name, '')) == 64 for name in ('wix.exe', 'hap-sign-tool.jar')),
                'Unexpected MSI payload or external tools')
        required.update(['test_msi_lifecycle', 'test_transient_sharing_violation_checks_winner_again',
                         'test_real_hap_tool_rejects_unsigned_package'])
    else:
        required.update(['test_real_signed_deb_and_tampering', 'test_real_deb_launcher',
                         'test_real_deb_metadata_ownership_modes_and_extraction'])
    log = folder / 'tests.log'
    text = log.read_text(encoding='utf-8', errors='replace')
    successes = report['passed']
    reasons = {name: reason for name, reason in report['skipped'] if reason}
    skips = list(reasons)
    footer = f'OK (skipped={len(skips)})' if skips else 'OK'
    require(sha(log) == report['log'] and f"Ran {report['ran']} tests in " in text
            and text.rstrip().endswith(footer)
            and len(skips) == len(report['skipped'])
            and len(set(successes + skips)) == report['ran'] == len(successes) + len(skips)
            and required <= {name.rsplit('.', 1)[-1] for name in successes},
            'Missing native installer checks or incomplete test run')
    # GnuPG can write to stderr during one test. Only accept its output
    # immediately before that test's own status, never a later test's "ok".
    records = re.findall(r'^(test_\w+) \(([\w.]+)\) \.\.\. ((?:gpg:[^\n]*\n)*)([^\n]*)$', text, re.M)
    require(len(records) == report['ran'] and {r[1] for r in records} == set(successes + skips),
            'Unexpected or missing installer test logs')
    for method, name, diagnostics, status in records:
        require(name.endswith('.' + method)
                and (not diagnostics or method == 'test_real_signed_deb_and_tampering')
                and status == (f'skipped {reasons[name]!r}' if name in reasons else 'ok'),
                f'Installer test status mismatch for {name}')
    return dict(passed=len(successes), skipped=skips, tools=tools, report_sha256=sha(folder / 'report.json'))


def application_sources(inputs):
    return {k: v for k, v in inputs.items() if k == 'src/ZanMindApp.html' or (k.endswith('.zan') and
            k.startswith(('src/', 'packages/Zan.MindMap/src/', 'packages/Zan.Gui.MindMap/src/')))}


def verify_linux_inputs(meta, windows, files):
    # The staged SDK may be under the project's build directory. Match both
    # absolute SDK inputs independently and require an exact application set.
    html = 'src/ZanMindApp.html'
    icons = 'packages/Zan.Gui/src/Zan/Gui/icons/tabler.json'
    prefix, = [p[:-len(html)] for p in meta['inputs'] if p.endswith('/' + html)]
    sdk = meta['sdk']['root'].rstrip('/') + '/'
    require(windows['sdk/' + icons] == files[icons], 'Wrong Windows icon resource')
    sources = application_sources(windows)
    require(html in sources and len(sources) > 1, 'Missing Windows app sources')
    expected = {prefix + key: value for key, value in sources.items()}
    for item in ('toolchain/zanc.exe', icons):
        require(sdk + item not in expected, 'SDK path overlaps an app input')
        expected[sdk + item] = files[item]
    require(expected == meta['inputs'], 'Different Linux application or SDK inputs')
    return len(sources)


def runtime_session(case, status=None, minimum_seconds=0, intervals=None):
    """Check Windows runtime logs independently of the UI driver's exit status."""
    if status is None:
        status = load(case / 'exit.json')
    # ARC guards can be written only to stderr, even with a clean exit log.
    diagnostics = case / 'diagnostics.log'
    require(diagnostics.is_file(), f'Missing runtime diagnostics in {case}')
    stderr = diagnostics.read_bytes()
    require(not any(marker in stderr for marker in (b'guard (', b'fatal (', b'Unhandled exception')),
            f'Runtime diagnostic in {case}')
    path = case / 'Zan/logs/zan_crash.log'
    require(path.is_file(), f'Missing runtime log in {case}')
    data = path.read_bytes()
    lines = data.decode('utf-8').splitlines()
    require(len(lines) == 2, f'Unexpected runtime events in {case}')
    stamp = r'(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3}) pid=(\d+) tid=(\d+)'
    start = re.fullmatch('---- run ' + stamp, lines[0].rstrip())
    end = re.fullmatch('---- exit ' + stamp + ' recovered=0 logged=0 first-chance=0', lines[1].rstrip())
    require(start and end and start.groups()[1:] == end.groups()[1:]
            and int(start[2]) == status['pid'] > 0 and int(start[3]) > 0
            and (datetime.fromisoformat(end[1]) - datetime.fromisoformat(start[1])).total_seconds() >= minimum_seconds
            and status['exit'] == 0 and status['killed'] is False, f'Unclean runtime exit in {case}')
    if intervals is not None:
        intervals.append((datetime.fromisoformat(start[1]), datetime.fromisoformat(end[1])))
    return hashlib.sha256(data).hexdigest()


def windows_symbols_evidence(folder, win):
    record = load(folder / 'report.json')
    expected = win['testedExe']
    require(record['program'] == expected and record['compiler'] == win['inputs']['sdk/compiler']
            and record['linker'] == win['inputs']['sdk/toolchain/ld.lld.exe'], 'Wrong map toolchain or program')
    files = ('build.log', 'link.tar', 'ZanMind.exe', 'link/response.txt', 'link/ZanMind.exe', 'link/ZanMind.map')
    require(record['files'] == {name: sha(folder / name) for name in files}
            and record['files']['link/ZanMind.exe'] == expected, 'Mismatched link evidence')
    original = (folder / 'ZanMind.exe').read_bytes()
    replay = (folder / 'link/ZanMind.exe').read_bytes()
    header, = struct.unpack_from('<I', replay, 60)
    require(replay[header:header+6] == b'PE\0\0\x64\x86'
            and record['timestamp'] == struct.unpack_from('<I', replay, header+8)[0]
            and original[:header+8] == replay[:header+8] and original[header+12:] == replay[header+12:],
            'Unexpected changes outside the PE timestamp')
    text = (folder / 'link/ZanMind.map').read_text(encoding='utf-8')
    require('ZanMind.exe.obj:(.text)' in text and ' zan_arc_release\n' in text, 'Missing runtime symbols')
    return dict(program=expected, map=record['files']['link/ZanMind.map'], report_sha256=sha(folder / 'report.json'))


def parallel_recovery_evidence(folder, expected, *, save=False):
    report = load(folder / 'report.json')
    require(report['complete'] is True and report['sha256'] == expected == report['final_sha256']
            and len(report['batches']) == (8 if save else 32), 'Incomplete parallel recovery')
    if save:
        require(report['rounds'] == 16, 'Incorrect concurrent save count')
        recovery_save_evidence(folder, expected)
    full = report['allowed_mask']
    require(full > 0 and full.bit_count() >= 4, 'Need at least four logical processors')
    names = set()
    overlaps = []
    runtime_overlaps = []
    previous = 0
    last_exit = datetime.min
    for i, batch in enumerate(report['batches']):
        count = (1, 2, 4, full.bit_count())[i % 4]
        mask = batch['mask']
        require(mask.bit_count() == count and mask & full == mask, 'Incorrect affinity')
        rows = batch['cases']
        require(set(rows) == {f'{mode}-{2*i+j:03}' for mode in ('default', 'cpu') for j in range(2)},
                'Wrong recovery cases')
        pids = set()
        intervals = []
        for key, record in rows.items():
            case = folder / key
            status = load(case / 'exit.json')
            require('error' not in record and record['runtime'] == runtime_session(case, status, intervals=intervals)
                    and record['pid'] == status['pid'] and record['mask'] == mask
                    and math.isfinite(record['running']) and record['running'] >= previous, f'Bad session {case}')
            pids.add(record['pid'])
            if save:
                elapsed = report['cases'][key]['elapsed']
                duration = (intervals[-1][1] - intervals[-1][0]).total_seconds()
                require(13 <= duration <= elapsed + .01 and elapsed <= 35, f'Invalid save duration {case}')
            else:
                require(math.isfinite(record['before_exit']) and record['running'] < record['before_exit'],
                        f'Bad cold start duration {case}')
                verify_cold_case(case, key.split('-')[0], record['draft'], names)
        starts, ends = zip(*intervals)
        common = (min(ends) - max(starts)).total_seconds()
        require(min(starts) >= last_exit and common > 0 and len(pids) == 4, 'Missing concurrent runtime logs')
        runtime_overlaps.append(common)
        last_exit = max(ends)
        if save:
            require(common >= 12, 'Save processes did not overlap through editing')
            previous = max(r['running'] for r in rows.values())
            continue
        overlap = min(r['before_exit'] for r in rows.values()) - max(r['running'] for r in rows.values())
        require(overlap > 0, 'Missing concurrent processes')
        overlaps.append(overlap)
        previous = max(r['before_exit'] for r in rows.values())
    return dict(sessions=len(report['cases']) if save else len(names),
                min_overlap_seconds=min(overlaps or runtime_overlaps),
                runtime_min_overlap_seconds=min(runtime_overlaps), report_sha256=sha(folder / 'report.json'))


def recovery_runtime(cold, save=None, rotation=None, protection=None):
    results = {}
    groups = [('cold', cold), ('save', save), ('rotation', rotation)]
    if protection:
        groups.extend(zip(('replace', 'touch'), protection, strict=True))
    for name, folder in groups:
        if folder is None:
            continue
        report = load(folder / 'report.json')
        cases = report['drafts'] if name == 'cold' else report['cases']
        require(cases and all(re.fullmatch(r'(cpu|default)' if name == 'rotation' else r'(cpu|default)-\d{3}', key)
                              for key in cases), 'Invalid Windows recovery session names')
        results[name] = {key: runtime_session(folder / key) for key in sorted(cases)}
    return results


def verify_cold_case(case, mode, record, names):
    status = load(case / 'exit.json')
    diagnostics = (case / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
    events = (case / 'results.log').read_text(encoding='utf-8').splitlines()
    require(status['backend'] == mode and status['exit'] == 0 and status['killed'] is False
            and not any(s in diagnostics for s in ('guard (', 'fatal (', 'Unhandled exception'))
            and events and events[-1] == 'DONE pass=0 fail=0 command_errors=0'
            and any(e.startswith('clickid @RecoveryLater ') for e in events),
            f'Cold start evidence failed in {case.name}')
    for stage, expected_buttons in (('offer', ['RecoveryLater', 'RecoveryRestore']), ('dismissed', [])):
        targets = load(case / f'{stage}.json')['inputTargets']
        actual = sorted(t['name'] for t in targets if t['name'].startswith('Recovery')
                        and t['visible'] and t['enabled'])
        require(actual == expected_buttons, f'Unexpected {stage} state in {case.name}')
    files = list((case / 'ZanMind/recovery').glob('*.xmind'))
    require(len(files) == 1 and files[0].name == record['name'] and files[0].name not in names
            and sha(files[0]) == record['sha256'], f'Changed or reused draft in {case.name}')
    names.add(files[0].name)


def cold_evidence(folder, expected):
    report = load(folder / 'report.json')
    require(report.get('complete') is True and report.get('ok') is True and report['failures'] == []
            and report['sha256'] == report['final_sha256'] == expected, 'Unverified cold start program')
    rounds = report['rounds']
    require(type(rounds) is int and 12 <= rounds <= 1000
            and report['passed'] == {'cpu': rounds, 'default': rounds}, 'Incomplete cold start matrix')
    drafts = report.get('drafts', {})
    require(isinstance(drafts, dict) and len(drafts) == rounds * 2, 'Incomplete draft evidence')
    names = set()
    for mode in ('default', 'cpu'):
        for i in range(rounds):
            case = folder / f'{mode}-{i:03}'
            verify_cold_case(case, mode, drafts[case.name], names)
    return {'rounds_per_backend': rounds, 'report_sha256': sha(folder / 'report.json')}


def rotation_evidence(folder, expected):
    report = load(folder / 'report.json')
    require(report['sha256'] == report['final_sha256'] == expected and not report['failures']
            and set(report['cases']) == {'default', 'cpu'}, 'Incomplete rotation report')
    count = report['cases']['default']['turns']
    require(type(count) is int and 60 <= count <= 1000, 'Insufficient rotation coverage')
    seen = set()
    for backend, case in report['cases'].items():
        out = folder / backend
        status = load(out / 'exit.json')
        diagnostics = (out / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
        events = (out / 'results.log').read_text(encoding='utf-8').splitlines()
        require(status == dict(pid=case['pid'], backend=backend, killed=False, exit=0)
                and case['turns'] == count and case['pid'] > 0
                and not any(s in diagnostics for s in ('guard (', 'fatal (', 'Unhandled exception'))
                and events[-2:] == ['quit', 'DONE pass=0 fail=0 command_errors=0'], 'Invalid rotation session')
        drafts = sorted((out / 'ZanMind/recovery').glob('*.xmind'), reverse=True)
        require(len(drafts) == 5 and {p.name: sha(p) for p in drafts} == case['drafts']
                and seen.isdisjoint(case['drafts']) and drafts[2].read_bytes() == b'incomplete',
                'Changed or reused recovery fixtures')
        seen.update(case['drafts'])
        for i in (0, 1, 3, 4):
            with zipfile.ZipFile(drafts[i]) as book:
                require(book.testzip() is None and
                        json.loads(book.read('content.json'))[0]['rootTopic']['title'] == f'Offer {i}',
                        'Invalid draft order')
        trace = out / 'locks.jsonl'
        rows = [json.loads(s) for s in trace.read_text(encoding='utf-8').splitlines()]
        require(len(rows) == count + 1 and sha(trace) == case['locks_sha256'], 'Missing rotation trace')
        sequence = []
        for i, row in enumerate(rows):
            marker = f'{i}.json' if i < count else 'dismissed.json'
            sequence.append('dump tree -> ' + marker)
            if i < count:
                action = 'RecoveryNext' if i+1 < count else 'RecoveryLater'
                sequence.append(f'clickid @{action} (retained)')
            buttons = sorted(t['name'] for t in load(out / marker)['inputTargets']
                             if t['name'].startswith('Recovery') and t['visible'] and t['enabled'])
            expected_lock = drafts[(0, 3, 4)[i % 3]].name
            require(row == dict(turn=i, held=[expected_lock] if i < count else [])
                    and buttons == (['RecoveryLater', 'RecoveryNext', 'RecoveryRestore'] if i < count else []),
                    f'Invalid recovery state at {backend} offer {i}')
        require([s for s in events if s.startswith(('dump tree', 'clickid'))] == sequence,
                'Incomplete rotation interactions')
    return dict(offers_per_backend=count, report_sha256=sha(folder / 'report.json'))


def desktop_evidence(folder, expected):
    report = load(folder / 'report.json')
    require(report['result'] == 'PASS' and not report['failures'] and report['backend'] == 'default'
            and report['sha256'] == expected, 'Unverified Linux desktop program')
    stages = ['initial', 'reset', 'in', 'out']
    dumps = [f'dump tree -> {stage}.json' for stage in stages]
    for name in ('presentation', 'document'):
        case = folder / name
        data = report[name]
        events = (case / 'results.log').read_text(encoding='utf-8').splitlines()
        errors = (case / 'stderr.log').read_text(encoding='utf-8', errors='replace')
        require(data.get('wait_for_present') is True and data.get('present_verified') is True
                and data['presents'] == dumps and data['exit'] == 0 and not data['timeout']
                and data['viewable_windows'] and data['nonblank'] and data['driver_done']
                and not data['runtime_error'] and data['zoom_verified']
                and data['zoom'] == {'reset': '100%', 'in': '120%', 'out': '100%'}
                and not any(s in errors for s in ('guard (', 'fatal (', 'Unhandled exception'))
                and events[-2:] == ['quit', 'DONE pass=0 fail=0 command_errors=0']
                and [events[i+1] for i, e in enumerate(events[:-1]) if e == 'redraw full'] == dumps,
                f'Missing successful Linux presents in {name}')
        frames = data['frames']
        require(frames and frames.keys() == data['frame_levels'].keys()
                and data['frame_levels'].get('initial', 0) > 16
                and all(key in ('initial', '2', '4', '8', '16') and sha(case / f'frame-{key}.png') == checksum
                        for key, checksum in frames.items()), f'Invalid Linux frames in {name}')
    doc = report['document']
    require(doc['loaded'] and doc['in_recent'] and doc['unchanged']
            and doc['before_sha256'] == doc['after_sha256'] == sha(folder / 'document/原始文档.xmind'),
            'Changed Linux document')
    return {'presents_per_session': len(stages), 'report_sha256': sha(folder / 'report.json')}


def dpi_evidence(folder, expected):
    report = load(folder / 'report.json')
    scales = {'dpi96': 100, 'dpi144': 150, 'dpi192': 200, 'xft144': 150}
    require(report['result'] == 'PASS' and report['failures'] == [] and report['sha256'] == expected
            and report['cases'].keys() == scales.keys(), 'Incomplete or unrelated Linux DPI report')
    for name, scale in scales.items():
        case = folder / name
        metrics = load(case / 'metrics.json')
        require(metrics == {k: v for k, v in report['cases'][name].items() if k != 'size_percent_vs_96'}
                and metrics['case'] == name and metrics['sha256'] == expected and metrics['exit'] == 0
                and not metrics['failures'] and metrics['cached_percent'] == scale
                and set(metrics['stages']) == {'initial', 'reset', 'in', 'out', 'fit'},
                f'Incorrect DPI evidence for {name}')
        for frame, filename in [('initial_frame', 'client.png'), ('fit_frame', 'fit.png')]:
            require(sha(case / filename) == metrics[frame]['sha256'], f'Changed {name} frame {filename}')
    return {'scales': scales, 'report_sha256': sha(folder / 'report.json')}


def soak_timeline(report, rows, log):
    rest = report.get('rest_seconds', 0)
    require(type(rest) is int and 0 <= rest <= 1800 and not report.get('sampling_gaps'),
            'Invalid rest or sampling interruption')
    elapsed = report['elapsed_seconds']
    wall = (datetime.fromisoformat(report['finish']) - datetime.fromisoformat(report['start'])).total_seconds()
    times = [0., *(float(row['seconds']) for row in rows)]
    require(times[-1] <= elapsed <= times[-1] + 5 and elapsed - 1 <= wall <= elapsed + 45
            and all(0 < b-a <= 5 for a, b in zip(times, times[1:])), 'Discontinuous soak timeline')
    previous = 0
    rests = 0
    for row in rows:
        if row['phase'] == 'rest':
            rests += 1
        if not row['cycle_end']:
            continue
        measured = int(row['cycle_end']) > report['warmup']
        require(row['phase'] == ('measure' if measured else 'warmup'), 'Incorrect cycle phase')
        current = float(row['seconds'])
        if measured and rest:
            require(current - previous >= rest and (rest <= 3 or rests > 0), 'Missing rest before cycle')
        previous = current
        rests = 0
    boards = [i for i, line in enumerate(log) if line == 'clickid @BtnBoard (retained)']
    require(len(boards) == report['verified'], 'Missing board interactions')
    for n, i in enumerate(boards):
        prior = 'redraw full' if n == 0 else 'wait 500'
        if rest and n >= report['warmup']:
            prior = f'wait {rest * 1000}'
        require(i > 0 and log[i-1] == prior, 'Incomplete cycle waits')
    return dict(elapsed_seconds=elapsed, rest_seconds=rest,
                max_gap_seconds=round(max(b-a for a, b in zip(times, times[1:])), 3))


def soak_checkpoint(folder, report, last):
    progress = load(folder / 'progress.json')
    require(all(progress[key] == report[key] for key in (
        'start', 'pid', 'sha256', 'input_sha256', 'verified', 'rest_seconds'))
        and progress['total'] == report['verified'] and progress['sampling_gaps'] == []
        and progress['elapsed'] == float(last['seconds'])
        and progress['latest']['private_mib'] == int(last['private_bytes']) / 2**20
        and all(progress['latest'][key] == int(last[key])
                for key in ('handles', 'threads', 'gdi_objects', 'user_objects')),
        'Last interaction checkpoint differs from samples or program')


def soak_interactions(folder, report, log):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        from soak_steps import document_content, steps, verify_cycle
    finally:
        sys.path.pop(0)
    commands = list(steps(report['verified'], report['idle_seconds'], report['warmup'], report.get('rest_seconds', 0)))
    doc = folder / 'ZanMind/soak.xmind'
    require((folder / 'steps.txt').read_text(encoding='utf-8').splitlines() == commands
            and sha(doc) == report['input_sha256'], 'Changed soak script or document')
    # Legacy captures used wall-clock ZIP timestamps. Verify the actual 17-task payload as well.
    content = document_content()
    try:
        with zipfile.ZipFile(doc) as archive:
            require(archive.namelist() == ['content.json'] and archive.getinfo('content.json').file_size == len(content)
                    and archive.read('content.json') == content, 'Unexpected soak workbook')
    except zipfile.BadZipFile as exc:
        raise ValueError('Damaged soak workbook') from exc
    expected = []
    for command in commands:
        if command.startswith('clickid '):
            command = 'clickid @' + command[8:] + ' (retained)'
        elif command.startswith('dump tree '):
            command = 'dump tree -> ' + command[10:]
        expected.append(command)
    require(log[1:-1] == expected, 'Unexpected soak interaction sequence')
    for cycle in range(1, report['verified'] + 1):
        try:
            verify_cycle(folder, cycle, load)
        except RuntimeError as error:
            raise ValueError(str(error)) from error


def soak_evidence(folder, expected, long_run=False):
    report = load(folder / 'summary.json')
    require(report['mode'] == 'modal-soak' and report['passed'] is True and 'error' not in report
            and report['exit'] == 0 and report['sha256'] == report['final_sha256'] == expected
            and report['warmup'] >= 10 and report['cycles'] >= 100
            and report['verified'] == report['sample_count'] == report['warmup'] + report['cycles']
            and report['idle_seconds'] >= 30 and report['idle']['span_seconds'] >= report['idle_seconds'] - .5
            and report['unresolved_jumps'] == [] and not report['private_mib']['failed']
            and not report['handles']['failed'], 'Incomplete or unrelated Windows soak report')
    samples = folder / 'samples.csv'
    with samples.open(encoding='utf-8', newline='') as stream:
        rows = list(csv.DictReader(stream))
    ends = [row for row in rows if row['cycle_end']]
    require([int(row['cycle_end']) for row in ends] == list(range(1, report['verified'] + 1)),
            'Missing or duplicated soak samples')
    if long_run:
        require(report.get('rest_seconds', 0) * report['cycles'] >= 172800
                and report['elapsed_seconds'] >= 172800 and not report.get('terminated_by_runner'),
                'Expected a completed 48-hour interactive run')
        soak_checkpoint(folder, report, ends[-1])
    measured = ends[report['warmup']:]
    window = max(1, len(measured) // 5)
    for metric, column, factor, limit, floor, rate in [
            ('private_mib', 'private_bytes', 2**20, 32, 8, .25), ('handles', 'handles', 1, 16, 4, .1)]:
        values = [int(row[column]) / factor for row in measured]
        first, last = median(values[:window]), median(values[-window:])
        slope = linear_regression(range(len(values)), values).slope
        require((first, last, last-first, limit, floor, rate) == tuple(report[metric][key] for key in
                ('first_median', 'last_median', 'delta', 'limit', 'floor', 'rate'))
                and abs(slope - report[metric]['slope_per_cycle']) < 1e-9
                and last-first <= limit and (last-first <= floor or slope <= rate),
                f'Inconsistent or failing {metric} trend')
    idle_rows = [row for row in rows if row['phase'] == 'idle']
    idle = [float(row['seconds']) for row in idle_rows]
    require(len(idle) == report['idle']['samples'] and len(idle) >= 3 and
            idle[0] > float(ends[-1]['seconds']) and idle[-1] - idle[0] >= report['idle_seconds'] - .5 and
            all(0 < b-a <= 1 for a, b in zip(idle, idle[1:])), 'Incomplete idle samples')
    # Recompute jumps from the CSV. A summary with a removed spike must fail
    # even if the first and last window medians happen to match.
    limits = dict(private_mib=4, handles=16, threads=4, gdi_objects=8, user_objects=8)
    require(report['jump_thresholds'] == limits, 'Different soak thresholds')

    def reading(row, metric):
        return int(row['private_bytes']) / 2**20 if metric == 'private_mib' else int(row[metric])

    observed = {}
    tail_rows = [row for row in idle_rows if float(row['seconds']) >= idle[-1] - 3]
    require(len(tail_rows) == report['idle']['tail_samples'] and len(tail_rows) >= 3
            and all(median(reading(row, metric) for row in tail_rows) == report['idle']['tail_median'][metric]
                    for metric in limits), 'Invalid idle tail')
    for i in range(report['warmup'], len(ends)):
        for metric, limit in limits.items():
            before = reading(ends[i-1], metric)
            delta = reading(ends[i], metric) - before
            if delta < limit:
                continue
            tail = report['idle']['tail_median'][metric]
            require(tail - before <= delta / 4, f'Unrecovered jump at cycle {i+1} for {metric}')
            observed.setdefault(i+1, []).append(metric)
    require(list(observed) == [event['cycle'] for event in report['jumps']] and all(
        observed.get(event['cycle']) == event['metrics'] and
        all(event['recovered'].get(metric) is True
            and event['before'][metric] == reading(ends[event['cycle']-2], metric)
            and event['after'][metric] == reading(ends[event['cycle']-1], metric)
            and event['delta'][metric] == event['after'][metric] - event['before'][metric]
            for metric in event['metrics'])
        for event in report['jumps']), 'Inconsistent soak jump history')
    log = (folder / 'results.log').read_text(encoding='utf-8').splitlines()
    diagnostics = (folder / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
    require(log[-2:] == ['quit', 'DONE pass=0 fail=0 command_errors=0']
            and not any(msg in diagnostics for msg in ('guard (', 'fatal (', 'Unhandled exception')),
            'Invalid soak termination')
    soak_interactions(folder, report, log)
    runtime = runtime_session(folder, dict(pid=report['pid'], exit=report['exit'],
                                          killed=report.get('terminated_by_runner', False)),
                              report['elapsed_seconds'] - 1)
    return {**soak_timeline(report, rows, log), 'cycles': report['cycles'], 'report_sha256': sha(folder / 'summary.json'),
            'samples_sha256': sha(samples), 'runtime_sha256': runtime}


def idle_metrics(rows, state):
    limits = dict(private_mib=32, handles=16, threads=4, gdi_objects=8, user_objects=8)
    require(len(rows) == state['samples'] and len(rows) >= 7 and rows[0] == state['first']
            and rows[-1] == state['latest'], 'Incomplete idle samples')
    for row in rows:
        require(all(type(row[k]) in (int, float) and math.isfinite(row[k]) and row[k] >= 0
                    for k in (*limits, 'wall', 'user', 'kernel'))
                and all(type(row[k]) is int for k in limits if k != 'private_mib')
                and 0 < row['private_mib'] <= 1536 and 0 < row['handles'] <= 8000 and row['threads'] > 0,
                'Invalid idle resource sample')
    times = [r['wall'] for r in rows]
    elapsed = times[-1] - times[0]
    gaps = [b-a for a, b in zip(times, times[1:])]
    start, end = (datetime.fromisoformat(state[k]) for k in ('start', 'timestamp'))
    require(start.tzinfo and end.tzinfo and abs((end-start).total_seconds()-elapsed) <= 5
            and state['requested'] <= elapsed <= state['requested'] + 5 and elapsed == state['elapsed']
            and min(gaps) > 0 and max(gaps) == state['max_gap'] <= 5 and state['gaps'] == 0,
            'Discontinuous or short idle timeline')
    require(all(b[k] >= a[k] for a, b in zip(rows, rows[1:]) for k in ('user', 'kernel')),
            'Decreasing CPU time')
    cpu = sum(rows[-1][k]-rows[0][k] for k in ('user', 'kernel')) * 100 / elapsed
    require(cpu <= 5, 'High idle CPU consumption')
    result = dict(samples=len(rows), elapsed=elapsed, max_gap=max(gaps), cpu_core_percent=cpu)
    window = max(3, len(rows)//5)
    for metric, limit in limits.items():
        values = [row[metric] for row in rows]
        first, last = median(values[:window]), median(values[-window:])
        growth = linear_regression(times, values).slope * elapsed
        require(max(last-first, growth, values[-1]-first) <= limit, f'Idle {metric} growth exceeds limit')
        result[metric] = dict(first_median=first, last_median=last, fitted_growth=growth,
                              final=values[-1], peak=max(values), limit=limit)
    return result


def soak_exit_evidence(log, interaction, portable):
    """Cross-check the independent observer against both completed driver reports."""
    raw = log.read_bytes()
    events = [json.loads(line) for line in raw.splitlines()]
    require(len(events) == 7 and events[-1]['all_exits_observed'] is True, 'Incomplete exit log')
    processes = events[0]['processes']
    drivers = dict(interaction='interaction_driver', default='portable_driver', cpu='portable_driver',
                   interaction_driver=None, portable_driver=None)
    require(processes.keys() == drivers.keys() and len({row['pid'] for row in processes.values()}) == 5
            and events[0]['observer'] not in {row['pid'] for row in processes.values()}, 'Wrong observer process set')
    exits = {row['role']: row for row in events[1:-1]}
    require(exits.keys() == drivers.keys(), 'Missing or repeated process exit')
    active = load(interaction / 'summary.json')
    cases = load(portable / 'report.json')['cases']
    for name, driver in drivers.items():
        start, end = processes[name], exits[name]
        created, finished = start['created_100ns'], end['exit_100ns']
        require(type(start['pid']) is int and start['pid'] > 0 and start['pid'] == end['pid']
                and start['driver'] == driver and type(end['exit_code']) is int and end['exit_code'] == 0
                and type(created) is int and type(finished) is int and 0 < created < finished
                and start['image'].lower() == ('zanmind.exe' if driver else 'python.exe'),
                f'Invalid exit or process identity for {name}')
        if driver is None:
            continue
        report = active if name == 'interaction' else cases[name]
        # Windows FILETIME counts 100 ns intervals since 1601-01-01 UTC.
        born = created / 10_000_000 - 11644473600
        began = datetime.fromisoformat(report['start'])
        duration = report['elapsed_seconds'] if name == 'interaction' else report['elapsed']
        require(start['pid'] == report['pid'] and began.tzinfo and abs(born - began.timestamp()) <= 30
                and processes[driver]['created_100ns'] <= created < finished <= exits[driver]['exit_100ns']
                and (finished - created) / 10_000_000 + 1 >= duration,
                f'Exit does not match the recorded {name} session')
    return dict(sha256=hashlib.sha256(raw).hexdigest(), processes=len(processes),
                exit_order=sorted(exits, key=lambda role: exits[role]['exit_100ns']))


def portable_idle_evidence(folder, win, minimum_seconds=172800):
    report = load(folder / 'report.json')
    expected = win['testedExe']
    package, = [v for k, v in win['packages'].items() if k.endswith('.zip')]
    require(report['mode'] == 'unscripted' and report['complete'] is True and report['failures'] == {}
            and report['package_sha256'] == package and report['sha256'] == report['final_sha256'] == expected
            and set(report['cases']) == {'default', 'cpu'} and type(report['requested']) is int
            and 30 <= minimum_seconds <= report['requested'] <= 604800, 'Incomplete or unrelated portable idle run')
    for name in ('ZanMind.exe', 'README.md', 'PRIVACY.md'):
        require(sha(folder / 'portable' / name) == (expected if name.endswith('.exe') else win['inputs'][name]),
                f'Changed idle payload {name}')
    cases = report['cases']
    require(all(type(case[k]) is int and case[k] > 0 for case in cases.values() for k in ('pid', 'hwnd'))
            and all(cases['default'][k] != cases['cpu'][k] for k in ('pid', 'hwnd')),
            'Expected two distinct idle processes and windows')
    result = dict(requested=report['requested'], report_sha256=sha(folder / 'report.json'),
                  scope='48h or longer' if report['requested'] >= 172800 else 'short precheck')
    for backend, state in cases.items():
        case = folder / backend
        status = load(case / 'exit.json')
        errors = (case / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
        require(status['pid'] == state['pid'] and status['backend'] == state['backend'] == backend
                and status['exit'] == 0 and status['killed'] is False and state['sha256'] == expected
                and state['requested'] == report['requested'] and not (case / 'results.log').exists()
                and not (case / 'steps.txt').exists()
                and not any(s in errors for s in ('guard (', 'fatal (', 'Unhandled exception'))
                and sha(case / 'ZanMind/soak.xmind') == state['input_sha256'], f'Invalid idle run for {backend}')
        raw = (case / 'samples.jsonl').read_bytes()
        require(hashlib.sha256(raw).hexdigest() == state['samples_sha256']
                and load(case / 'progress.json') == {k: v for k, v in state.items() if k != 'samples_sha256'},
                'Changed idle samples or checkpoint')
        result[backend] = idle_metrics([json.loads(line) for line in raw.splitlines()], state)
        result[backend]['runtime_sha256'] = runtime_session(case, status, state['requested'])
    require(abs(cases['default']['first']['wall']-cases['cpu']['first']['wall']) <= 5
            and abs((datetime.fromisoformat(cases['cpu']['start']) -
                     datetime.fromisoformat(cases['default']['start'])).total_seconds()) <= 5,
            'Idle windows were not started together')
    return result


def recovery_save_evidence(folder, expected, mutation=None, check_mtime=False):
    report = load(folder / 'report.json')
    rounds = report['rounds']
    require(report['passed'] is True and report['sha256'] == report['final_sha256'] == expected
            and type(rounds) is int and (1 if mutation else 12) <= rounds <= 1000 and report['failures'] == {}
            and len(report['cases']) == 2 * rounds, 'Incomplete recovery save matrix')
    sequence = ['wait 2200', 'redraw full']
    for button in ('BtnBoard', 'Board1Item0Right', 'BoardClose'):
        sequence.extend([f'clickid @{button} (retained)', 'wait 350', 'redraw full'])
    sequence.extend(['wait 6200', 'dump tree -> ready.json', 'wait 1600', 'clickid @Save (retained)',
                     'wait 350', 'redraw full', 'wait 1800', 'quit', 'DONE pass=0 fail=0 command_errors=0'])
    for backend in ('default', 'cpu'):
        for i in range(rounds):
            case = folder / f'{backend}-{i:03}'
            record = report['cases'][case.name]
            status = load(case / 'exit.json')
            errors = (case / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
            events = (case / 'results.log').read_text(encoding='utf-8').splitlines()
            active = {button['name'] for button in load(case / 'ready.json')['inputTargets']
                      if button['visible'] and button['enabled']}
            require(status['exit'] == 0 and status['killed'] is False and status['backend'] == backend
                    and not any(s in errors for s in ('guard (', 'fatal (', 'Unhandled exception'))
                    and events[1:] == sequence and {'Save', 'BtnBoard'} <= active
                    and not any(name.startswith('Recovery') for name in active)
                    and not list(case.glob('.zanmind-*.tmp')),
                    f'Incomplete recovery save sequence in {case.name}')
            history = case / 'ZanMind/recovery'
            if mutation:
                name = record['name']
                require(mutation == record['mode'] and Path(name).name == name and name.endswith('.xmind')
                        and {p.name for p in history.iterdir()} == {name, name + '.lock'},
                        'Missing externally changed draft or lock')
                retained = history / name
                if check_mtime:
                    require(retained.stat().st_mtime_ns == record['after_ns'],
                            'External draft timestamp differs on the original volume')
                require(sha(retained) == record['retained'] and retained.stat().st_size ==
                        (case / 'draft-before-save.xmind').stat().st_size, 'Changed retained draft')
                if mutation == 'touch':
                    require(record['retained'] == record['draft'] and
                            record['after_ns']-record['before_ns'] == 120_000_000_000, 'Missing draft timestamp change')
                else:
                    require(mutation == 'replace' and record['retained'] != record['draft']
                            and record['after_ns'] == record['before_ns'], 'Missing same-time draft replacement')
                    with zipfile.ZipFile(retained) as book:
                        root = json.loads(book.read('content.json'))[0]['rootTopic']
                        require(book.testzip() is None and root['title'] == 'External edit'
                                and root['children']['attached'][0]['markers'] == [{'markerId': 'task-75'}],
                                'Lost external edit')
            else:
                require(not any(history.iterdir()), f'Leftover recovery files in {case.name}')
            for key, name in (('draft', 'draft-before-save.xmind'), ('saved', 'ordinary.xmind')):
                require(sha(case / name) == record[key], f'Changed {key} in {case.name}')
                with zipfile.ZipFile(case / name) as book:
                    root = json.loads(book.read('content.json'))[0]['rootTopic']
                    require(book.testzip() is None and root['title'] == 'Normal save'
                            and root['children']['attached'][0]['markers'] == [{'markerId': 'task-50'}],
                            f'Missing edit in {case.name}/{name}')
    return {'rounds_per_backend': rounds, 'report_sha256': sha(folder / 'report.json')}


def windows_protection_evidence(replace, touch, expected):
    return {kind: recovery_save_evidence(path, expected, kind, check_mtime=True)
            for kind, path in (('replace', replace), ('touch', touch))}


def snapshot_evidence(folder, expected):
    report = load(folder / 'report.json')
    mode = report['mode']
    require(mode in ('delete', 'restore', 'expire', 'clean') and report['exe'] == expected,
            'Unrelated snapshot run')
    status = load(folder / 'exit.json')
    errors = (folder / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
    events = (folder / 'results.log').read_text(encoding='utf-8').splitlines()
    require(status['exit'] == 0 and status['killed'] is False and status['backend'] == 'default'
            and not any(s in errors for s in ('guard (', 'fatal (', 'Unhandled exception'))
            and events[-2:] == ['quit', 'DONE pass=0 fail=0 command_errors=0'], 'Invalid snapshot session')
    actions = [s.split()[1] if s.startswith('clickid') else s.split()[-1]
               for s in events if s.startswith(('clickid', 'dump tree'))]
    operation = (['@SnapshotTake'] * 21 if mode == 'expire' else
                 ['@SnapshotRestore0' if mode == 'restore' else '@SnapshotDelete0'])
    require(actions == ['@BtnSnapshots', '@SnapshotTake', 'ready.json', *operation, 'after.json'],
            'Incomplete snapshot steps')
    for stage in ('ready', 'after'):
        buttons = {c['name'] for c in load(folder / f'{stage}.json')['inputTargets'] if c['visible'] and c['enabled']}
        require('SnapshotTake' in buttons and ('SnapshotRestore0' in buttons) == (stage == 'ready' or mode != 'clean'),
                'Unexpected snapshot controls')

    before, replacement = folder / 'before.xmind', folder / 'replacement.xmind'
    require(sha(before) == report['original'] != sha(replacement), 'Unverified snapshot fixture')
    for path, title in [(before, 'Source'), (replacement, 'External edit'), (folder / 'working.xmind', 'Source')]:
        with zipfile.ZipFile(path) as book:
            require(book.testzip() is None and json.loads(book.read('content.json'))[0]['rootTopic']['title'] == title,
                    'Unexpected snapshot document')
    history = folder / 'ZanMind/snapshots'
    records = load(history / 'index.json')
    count = {'expire': 21, 'clean': 0}.get(mode, 1)
    require(len(records) == report['records'] == count and report['panel'] is True
            and report['retained'] is bool(count) and report['exists'] is bool(count), 'Wrong retention result')
    paths = {p.stem: p for p in history.glob('*.xmind')}
    require(len(paths) == count and set(paths) == {item['id'] for item in records}, 'Archive/index mismatch')
    for i, item in enumerate(records):
        actual = sha(paths[item['id']])
        if i == count - 1:
            require(item['archiveSha256'] == report['original'] and actual == sha(replacement),
                    'Replacement or original record lost')
        else:
            require(item['archiveSha256'] == actual, 'Unexpected changes to other snapshots')
    return dict(mode=mode, retained=count, report_sha256=sha(folder / 'report.json'),
                index_sha256=sha(history / 'index.json'))


def transaction_session(out, action, before, after):
    status = load(out / 'exit.json')
    events = (out / 'results.log').read_text(encoding='utf-8').splitlines()
    errors = (out / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
    require(status['backend'] == 'default' and status['pid'] > 0
            and not any(s in errors for s in ('guard (', 'fatal (', 'Unhandled exception')),
            f'Invalid process evidence in {out}')
    actions = [s for s in events if s.startswith(('clickid', 'dump tree'))]
    expected = ['clickid @BtnSnapshots (retained)', 'dump tree -> before.json',
                f'clickid @{action} (retained)']
    if after is None:
        require(status['killed'] is True and status['exit'] != 0 and not (out / 'after.json').exists()
                and not any(s.startswith('DONE') for s in events), 'Missing forced termination')
    else:
        expected.append('dump tree -> after.json')
        require(status['killed'] is False and status['exit'] == 0
                and events[-2:] == ['quit', 'DONE pass=0 fail=0 command_errors=0'], 'Unexpected exit')
    require(actions == expected, f'Incorrect snapshot interaction in {out}')
    for stage, visible in [('before', before), ('after', after)]:
        if visible is not None:
            buttons = {c['name'] for c in load(out / f'{stage}.json')['inputTargets']
                       if c['visible'] and c['enabled']}
            require('SnapshotTake' in buttons and ('SnapshotRestore0' in buttons) == visible,
                    f'Wrong visible history in {out}/{stage}')
    return status['pid']


def snapshot_transaction_evidence(folder, expected, linux=False):
    report = load(folder / 'report.json')
    if linux:
        verify_xvfb(folder, report['environment'])
        for mode, name in [('index-busy', 'index.json'), ('archive-busy', 'old.xmind')]:
            mount = (folder / mode / 'mount.txt').read_text().split()
            require(mount[3].startswith('/deletion-') and mount[4] == '/tmp' + mount[3]
                    and mount[4].endswith(f'/{mode}/ZanMind/snapshots/{name}')
                    and mount[mount.index('-')+1] == 'tmpfs', 'Wrong Linux file mounted for contention')
    local = ['index-busy', 'active', 'archive-busy', 'kill-before-delete']
    simulated = ['simulate-after-delete', 'simulate-legacy']
    require(report['sha256'] == report['final_sha256'] == expected and report['failures'] == {}
            and report['passed'] == local + simulated, 'Incomplete snapshot transaction report')
    indexes = {}
    for mode in local + simulated:
        case = folder / mode
        history = case / 'ZanMind/snapshots'
        records = load(history / 'index.json')
        paths = {p.stem: p for p in history.glob('*.xmind')}
        require(len(paths) == len(records) and set(paths) == {item['id'] for item in records}
                and not list(history.glob('.zanmind-*.tmp')), f'Inconsistent history in {mode}')
        indexes[mode] = sha(history / 'index.json')
        if mode in local[:3]:
            original = load(case / 'before.json')
            checksum = sha(case / 'before.xmind')
            require(len(original) == 1 and original[0]['archiveSha256'] == checksum
                    and original[0]['extra'] == {'keep': True}, 'Invalid snapshot fixture')
            transaction_session(case / 'attempt', 'SnapshotDelete0', True, True)
            require(load(case / 'attempt/state.json') == dict(visible=True, exists=True, records=original,
                                                              sha256=checksum), 'Snapshot changed on failed delete')
            if mode == 'active':
                require(records == original and sha(paths[original[0]['id']]) == checksum, 'Lost active document')
            else:
                transaction_session(case / 'retry', 'SnapshotDelete0', True, False)
                require(records == [] and load(case / 'retry/state.json') ==
                        dict(visible=False, exists=False, records=[]), 'Failed retry after unlock')
            continue
        pending = load(case / 'pending.json')
        require(len(pending) == 1, 'Expected a single pending delete')
        record = pending[0].copy()
        checksum = record.pop('zanMindPendingRemoval', '')
        legacy = mode == 'simulate-legacy'
        kept = mode != 'simulate-after-delete'
        require(len(checksum) == 64 and all(c in '0123456789abcdef' for c in checksum)
                and record['id'] == 'old' and record['extra'] == {'keep': True}
                and ('archiveSha256' not in record if legacy else record['archiveSha256'] == checksum),
                'Unexpected pending removal')
        pid = transaction_session(case / 'restart', 'SnapshotTake', kept, True)
        if mode == 'kill-before-delete':
            require(transaction_session(case / 'interrupted', 'SnapshotDelete0', True, None) != pid,
                    'Expected a new process after termination')
        require(len(records) == 1 + int(kept) and records[1:] == ([record] if kept else [])
                and ('old' in paths) == kept and (not kept or sha(paths['old']) == checksum),
                'Lost, promoted or replayed interrupted deletion')
        fresh = records[0]
        require('zanMindPendingRemoval' not in fresh and fresh['id'] != 'old'
                and sha(paths[fresh['id']]) == fresh['archiveSha256'], 'Invalid new snapshot')
        for path in (case / 'working.xmind', paths[fresh['id']]):
            with zipfile.ZipFile(path) as book:
                require(book.testzip() is None and
                        json.loads(book.read('content.json'))[0]['rootTopic']['title'] == 'Working document',
                        'Wrong document after restart')
    return dict(local=local, simulated=simulated, indexes=indexes, report_sha256=sha(folder / 'report.json'))


def snapshot_space_evidence(folder, report):
    require(set(report.get('disk', {})) == {'disk-0', 'disk-2'}, 'Missing snapshot disk failures')
    proof = {}
    for blocks in (0, 2):
        mode = f'disk-{blocks}'
        receipt = report['disk'][mode]
        case = folder / mode
        out = case / 'attempt'
        history = case / 'ZanMind/snapshots'
        status = load(out / 'exit.json')
        events = (out / 'results.log').read_text(encoding='utf-8').splitlines()
        diagnostics = (out / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
        require(status['exit'] == 0 and status['killed'] is False and status['backend'] == 'default'
                and not any(s in diagnostics for s in ('guard (', 'fatal (', 'Unhandled exception'))
                and events[-2:] == ['quit', 'DONE pass=0 fail=0 command_errors=0']
                and [s for s in events if s.startswith(('clickid', 'dump tree'))] == [
                    'clickid @BtnSnapshots (retained)', 'dump tree -> before.json',
                    'clickid @SnapshotTake (retained)', 'dump tree -> failed.json',
                    'clickid @SnapshotTake (retained)', 'dump tree -> after.json'], 'Incomplete same-process retry')
        for stage in ('before', 'failed', 'after'):
            targets = load(out / f'{stage}.json')['inputTargets']
            restore = sorted(t['name'] for t in targets if t['visible'] and t['enabled']
                             and t['name'].startswith('SnapshotRestore'))
            require(restore == (['SnapshotRestore0', 'SnapshotRestore1'] if stage == 'after' else
                                ['SnapshotRestore0']), 'Incorrect snapshot count after disk error')
        records = load(history / 'index.json')
        require(receipt['blocks'] == blocks and receipt['total_bytes'] == 1024**2
                and (receipt['before_inode'] != receipt['failed_inode']) == (blocks != 0)
                and len(records) == 2 and records[1:] == load(case / 'failed-index.json')
                and records[1]['id'] == 'old' and records[1]['extra'] == {'keep': True}
                and records[1]['archiveSha256'] == sha(history / 'old.xmind')
                and not list(history.glob('*.tmp')), 'Invalid snapshot rollback')
        paths = {p.stem: p for p in history.glob('*.xmind')}
        require(len(paths) == 2 and set(paths) == {r['id'] for r in records}
                and 'zanMindPendingCreation' not in records[0], 'Unexpected publication state')
        saved = paths[records[0]['id']]
        require(sha(saved) == records[0]['archiveSha256'] == receipt['saved']
                and 0 < receipt['block_bytes'] and blocks * receipt['block_bytes'] < saved.stat().st_size
                and sha(case / 'working.xmind') == receipt['input'], 'Unexpected disk pressure or retry')
        with zipfile.ZipFile(case / 'working.xmind') as original, zipfile.ZipFile(saved) as retry:
            require(retry.testzip() is None and
                    retry.read('resources/probe.dat') == original.read('resources/probe.dat')
                    and len(retry.read('resources/probe.dat')) == 128 * 1024, 'Truncated retry resource')
        proof[mode] = sha(history / 'index.json')
    return proof


def verify_xvfb(folder, env):
    require(env['display'].startswith(':') and env['xvfb_pid'] > 0
            and env['network_namespace'].startswith('net:[') and env['mount_namespace'].startswith('mnt:[')
            and [s.split(':')[0].strip() for s in env['interfaces']] == ['lo']
            and (folder / 'display.txt').is_file(), 'Missing Xvfb isolation evidence')


def linux_permissions_evidence(folder, expected, shared=False, metadata=False):
    report = load(folder / 'report.json')
    verify_xvfb(folder, report['environment'])
    kinds = {'hardlink', 'xattr'} if metadata else {'readonly', 'link'}
    require(report.get('shared', False) is shared and report.get('metadata', False) is metadata
            and not (metadata and shared)
            and report['sha256'] == report['final_sha256'] == expected and not report['failures']
            and set(report['cases']) == kinds, 'Incomplete Linux permissions cases')

    def texts(node):
        if node.get('visible'):
            yield node.get('text') or ''
            for child in node.get('kids', []):
                yield from texts(child)

    for kind, record in report['cases'].items():
        case = folder / kind
        if shared:
            mode = 0o640 if kind == 'readonly' else 0o660
            require(record.get('retry_mode') == record['saved_mode'] == mode
                    and all(type(record.get(k)) is int and record[k] >= 0 and record[k] == record.get('saved_' + k)
                            for k in ('owner', 'group')), 'Sharing mode, owner or group changed')
        else:
            require(record['saved_mode'] == 0o600, 'Private file permissions changed')
        require(record['draft_mode'] == 0o600 and record['protected_mode'] == (0o400 if kind == 'readonly' else 0o600)
                and record['link'] == ('backing' if kind == 'link' else None), 'Unexpected file mode or link')
        error = 'Could not save: The destination is read-only or a link. Save a copy.'
        if metadata:
            error = 'Could not save: Cannot preserve hard links or file metadata. Save as a new file.'
            before = record['before']
            value = sha(case / 'original.xmind') if kind == 'hardlink' else b'\x00\xffZanMind\x00'.hex()
            require(before == record['after'] and type(before['inode']) is int and before['inode'] > 0
                    and before['links'] == (2 if kind == 'hardlink' else 1) and before['value'] == value
                    and record['removed'] is True, 'Lost or changed Linux document metadata')
        require(sha(case / 'original.xmind') == sha(case / 'preserved.xmind')
                and sha(case / 'draft.xmind') == record['draft']
                and sha(case / 'ordinary.xmind') == record['saved']
                and not list((case / 'ZanMind/recovery').iterdir())
                and not list(case.glob('.zanmind-*.tmp')), 'Mismatched files after retry')
        for name, marker in [('original', 'task-0'), ('draft', 'task-50'), ('ordinary', 'task-50')]:
            with zipfile.ZipFile(case / (name + '.xmind')) as archive:
                root = json.loads(archive.read('content.json'))[0]['rootTopic']
                require(archive.testzip() is None and root['title'] == 'Normal save'
                        and root['children']['attached'][0]['markers'] == [{'markerId': marker}], 'Missing edit')
        buttons = {b['name'] for b in load(case / 'dirty.json')['inputTargets'] if b['visible'] and b['enabled']}
        require({'DocumentSave', 'DocumentDiscard', 'DocumentCancel'} <= buttons
                and error in texts(load(case / 'blocked.json')['root'])
                and any(t.startswith('Saved: ') for t in texts(load(case / 'saved.json')['root'])),
                'Missing save error, unsaved changes prompt or retry confirmation')
        events = (case / 'results.log').read_text(encoding='utf-8').splitlines()
        actions = [s.split()[1] if s.startswith('clickid') else s.split()[-1]
                   for s in events if s.startswith(('clickid', 'dump tree'))]
        status = load(case / 'exit.json')
        errors = (case / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
        require(actions == ['@BtnBoard', '@Board1Item0Right', '@BoardClose', 'ready.json', '@Save', 'blocked.json',
                            '@New', 'dirty.json', '@DocumentCancel', '@Save', 'saved.json']
                and events[-2:] == ['quit', 'DONE pass=0 fail=0 command_errors=0']
                and status['exit'] == 0 and status['killed'] is False
                and not any(s in errors for s in ('guard (', 'fatal (', 'Unhandled exception')), 'Incomplete UI run')
    return dict(cases=report['cases'], report_sha256=sha(folder / 'report.json'))


def linux_recovery_evidence(folder, expected, protection=False):
    report = load(folder / 'report.json')
    verify_xvfb(folder, report['environment'])
    require(report['passed'] is True and report['sha256'] == report['final_sha256'] == expected,
            'Incomplete Linux recovery run')
    if protection:
        require(report['protection'] is True, 'Missing draft protection evidence')
        results = {name: recovery_save_evidence(folder / name, expected, name) for name in ('touch', 'replace')}
    else:
        results = dict(cold=cold_evidence(folder / 'cold', expected),
                       save=recovery_save_evidence(folder / 'save', expected))
    require(all(report['rounds'] == r['rounds_per_backend'] for r in results.values()),
            'Inconsistent Linux recovery counts')
    return dict(**results, report_sha256=sha(folder / 'report.json'))


def creation_evidence(folder, expected, linux=False):
    report = load(folder / 'report.json')
    modes = ['kill-before-publish', 'simulate-published', 'simulate-replaced', 'simulate-conflict']
    require(report['sha256'] == report['final_sha256'] == expected and not report['failures']
            and set(report['cases']) == set(modes), 'Incomplete creation matrix')
    if linux:
        verify_xvfb(folder, report['environment'])
    indexes = {}
    for mode in modes:
        receipt = report['cases'][mode]
        case = folder / mode
        history = case / 'ZanMind/snapshots'
        reserved = load(case / 'reserved.json')
        final = load(history / 'index.json')
        indexes[mode] = sha(history / 'index.json')
        files = {p.stem: p for p in history.glob('*.xmind')}
        staged = {p.name: sha(p) for p in history.glob('*.tmp')}
        require(sha(case / 'working.xmind') == receipt['input'] and receipt['staged'] == staged,
                'Changed working document or staging file')
        killed = mode == 'kill-before-publish'
        conflict = mode == 'simulate-conflict'
        require(len(reserved) == (1 if killed else 2), 'Unexpected initial reservation')
        pending = reserved[0].copy()
        checksum = pending.pop('zanMindPendingCreation', '')
        require(len(checksum) == 64 and checksum == pending['archiveSha256']
                and all(c in '0123456789abcdef' for c in checksum)
                and ('zanMindPendingRemoval' in pending) == conflict, 'Invalid creation intent')
        pid = transaction_session(case / 'restart', 'SnapshotTake', not (killed or conflict), not conflict)
        if killed:
            require(transaction_session(case / 'interrupted', 'SnapshotTake', False, None) != pid
                    and sha(case / 'large.xmind') == receipt['large'] and pending['id'] not in files
                    and pending['documentName'] == 'large.xmind', 'Invalid interruption evidence')
        else:
            require(pending['id'] == 'old' and pending['extra'] == {'keep': True}
                    and reserved[1]['id'] == 'legacy' and 'archiveSha256' not in reserved[1]
                    and reserved[1]['extra'] == {'keep': True} and 'old' in files
                    and sha(files['old']) == receipt['old']
                    and (checksum != receipt['old']) == (mode == 'simulate-replaced'), 'Lost or replaced history')
        if conflict:
            require(pending['zanMindPendingRemoval'] == checksum and set(files) == {'old'}
                    and (case / 'reserved.json').read_bytes() == (history / 'index.json').read_bytes(),
                    'Conflicting intents must prevent a write')
            continue
        require(final and final[1:] == ([] if killed else [pending, reserved[1]]),
                'Stale reservation or changed legacy record')
        fresh = final[0]
        require(len(files) == (1 if killed else 2) and fresh['id'] in files and fresh['id'] != pending['id']
                and not {'zanMindPendingCreation', 'zanMindPendingRemoval'}.intersection(fresh)
                and sha(files[fresh['id']]) == fresh['archiveSha256'], 'Incomplete archive publication')
        with zipfile.ZipFile(files[fresh['id']]) as book:
            require(book.testzip() is None and
                    json.loads(book.read('content.json'))[0]['rootTopic']['title'] == 'Independent file',
                    'Published the wrong archive')
    if linux:
        indexes.update(snapshot_space_evidence(folder, report))
    return dict(terminated=modes[0], simulated=modes[1:], indexes=indexes, report_sha256=sha(folder / 'report.json'))


def update_evidence(folder, previous, expected):
    report = load(folder / 'report.json')
    prior = load(previous / 'release.json')
    app, feed = folder / 'installed', folder / 'offline'
    old, target = report['old'], report['target']
    names = ['ZanMind.exe', 'README.md', 'PRIVACY.md', 'portable.version']
    events = report['events']
    require(report['passed'] is True and [e['step'] for e in events] == ['interrupted', 'busy', 'retry', 'replay']
            and events[0]['pid'] > 0 and events[0]['exit'] != 0 and [e['exit'] for e in events[1:]] == [7, 0, 6]
            and not (app / '_appupdate').exists(), 'Incomplete interrupted update sequence')
    require(old['ZanMind.exe'] == prior['testedExe'] != expected == target['ZanMind.exe']
            and old == report['rolled_back'] == report['backup'] == {n: sha(app / '_backup' / n) for n in names}
            and target == report['installed'] == {n: sha(app / n) for n in names}
            and report['mixed']['ZanMind.exe'] == expected
            and report['mixed']['portable.version'] == old['portable.version'] != target['portable.version']
            and all(report['mixed'][n] in (old[n], target[n]) for n in names)
            and sha(app / 'ZanMindUpdate.exe') == report['updater'], 'Unverified rollback, backup or retry')
    for name in names[1:3]:
        require(old[name] == prior['inputs'][name], 'Unexpected original documentation')
    require((app / '_backup/portable.version').read_text() == prior['version']
            and (app / 'portable.version').read_text() == report['test_version'], 'Incorrect version marker')
    key, sig = folder / 'public.pem', folder / 'signature.bin'
    request, manifest, package = feed / 'signing-request.json', feed / 'manifest.json', feed / 'release.zip'
    require(sha(key) == report['public_key'] and sha(manifest) == report['manifest']
            and sha(package) == report['package'], 'Modified update fixture')
    openssl = shutil.which('openssl')
    if openssl is None and os.name == 'nt':
        openssl = Path(os.environ['ProgramFiles']) / 'Git/usr/bin/openssl.exe'
    require(openssl and Path(openssl).is_file(), 'OpenSSL required for independent update verification')
    result = subprocess.run([openssl, 'dgst', '-sha256', '-verify', key, '-signature', sig, request],
                            capture_output=True, timeout=15)
    require(result.returncode == 0 and result.stdout.strip() == b'Verified OK', 'Invalid local publisher signature')
    body, signature = request.read_bytes(), sig.read_bytes().hex().encode('ascii')
    info = load(manifest)
    require(body.endswith(b',"signature":""}') and manifest.read_bytes() == body[:-2] + signature + b'"}'
            and info['appName'] == 'org.zan.zanmind.windows-x64.portable.stable'
            and info['version'] == report['test_version'] and info['packageSha256'] == sha(package)
            and info['packageSize'] == package.stat().st_size and [f['path'] for f in info['files']] == names,
            'Manifest differs from signing request or installed package')
    with zipfile.ZipFile(package) as book:
        require(book.namelist() == names, 'Unexpected portable payload')
        for entry in info['files']:
            name = entry['path']
            require(entry['required'] is True and entry['size'] == book.getinfo(name).file_size
                    and hashlib.sha256(book.read(name)).hexdigest() == entry['sha256'] == target[name],
                    'Signed file differs from installed content')
    journal = load(folder / 'journal.json')
    plan = json.loads(journal['payload'])
    phase = '3:publishing:4'
    phase_digest = hashlib.sha256((plan['root'] + ':' + phase).encode()).hexdigest()
    require(hashlib.sha256(journal['payload'].encode()).hexdigest() == journal['sha256']
            and (folder / 'phase.txt').read_text() == phase + ':' + phase_digest
            and plan['expected'] == hashlib.sha256(body + b':' + signature).hexdigest()
            and plan['backup'] == 'yes' and [row['old'] for row in plan['files']] == [old[n] for n in names],
            'Wrong publication journal')
    drafts = set()
    for label, binary in [('rollback_start', prior['testedExe']), ('retry_start', expected)]:
        require(report[label]['exe'] == binary, 'Wrong post-update launch')
        verify_cold_case(folder / label / 'default-000', 'default', report[label]['draft'], drafts)
    return dict(old=prior['testedExe'], new=expected, test_version=report['test_version'],
                report_sha256=sha(folder / 'report.json'), scope='local synthetic version and ephemeral signer')


def save_sessions(folders, expected, readonly=False, deny_write=False, metadata=None):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        from save_identity import verify as verify_identity
    finally:
        sys.path.pop(0)
    require(len(folders) == len({folder.resolve() for folder in folders}) == 4,
            'Expected four distinct save sessions')
    proofs = [verify_identity(folder, expected, readonly, deny_write, metadata) for folder in folders]
    for folder, proof in zip(folders, proofs, strict=True):
        proof['runtime_sha256'] = runtime_session(folder)
    by_language = {p['language']: p for p in proofs}
    require(set(by_language) == {'en', 'es', 'zh-CN', 'zh-TW'}, 'Expected one save session per language')
    return by_language


def reconcile(sdk, bootstrap, windows, linux, build, cold, dpi=None, soak=None, canvas=None, identity=None,
              snapshot=None, recovery_save=None, snapshot_transaction=None, recovery_rotation=None,
              snapshot_creation=None, linux_creation=None, portable_stop=None, portable_idle=None,
              linux_recovery=None, linux_protection=None, linux_transaction=None, sdk_parallel=None,
              long_soak=None, ports=None, windows_protection=None, sdk_installers=None, branch=None,
              cpu_routes=None, parallel_recovery=None, fold_routes=None, linux_routes=None, parallel_save=None,
              windows_symbols=None, sdk_cache_stress=None, linux_fonts=None, offset_routes=None, sdk_publication=None,
              readonly=None, linux_permissions=None, deny_write=None, linux_shared=None, soak_exits=None,
              hardlink=None, stream=None, linux_metadata=None):
    summary, files = sdk_evidence(sdk, bootstrap)
    if sdk_publication is not None:
        summary['sdk_publication'] = publication_evidence(sdk_publication, sdk.with_suffix(''), summary['compiler'])
    if sdk_parallel is not None:
        summary['sdk_parallel'] = {
            mode: parallel_evidence(folder, sdk.with_suffix(''), summary, files, mode == 'checked',
                                    check_cache=sdk_cache_stress is not None)
            for mode, folder in zip(('normal', 'checked'), sdk_parallel, strict=True)}
    if sdk_cache_stress is not None:
        require(sdk_parallel and len({p.resolve() for p in (*sdk_parallel, sdk_cache_stress)}) == 3,
                'Cache stress requires three distinct sessions')
        summary['sdk_cache_stress'] = parallel_evidence(sdk_cache_stress, sdk.with_suffix(''), summary, files,
                                                        False, check_cache=True, rounds=6)
    win = load(windows / 'release.json')
    if windows_symbols is not None:
        summary['windows_symbols'] = windows_symbols_evidence(windows_symbols, win)
    if sdk_installers is not None:
        summary['sdk_installers'] = {
            platform: installer_evidence(folder, platform, summary, files, win['testedExe'])
            for platform, folder in zip(('win32', 'linux'), sdk_installers, strict=True)}
    if portable_stop is not None:
        summary['portable_interruption'] = update_evidence(*portable_stop, win['testedExe'])
    summary['cold_start'] = cold_evidence(cold, win['testedExe'])
    if parallel_recovery is not None:
        summary['parallel_recovery'] = parallel_recovery_evidence(parallel_recovery, win['testedExe'])
    if parallel_save is not None:
        summary['parallel_save'] = parallel_recovery_evidence(parallel_save, win['testedExe'], save=True)
    if recovery_rotation is not None:
        summary['recovery_rotation'] = rotation_evidence(recovery_rotation, win['testedExe'])
    if recovery_save is not None:
        summary['recovery_save'] = recovery_save_evidence(recovery_save, win['testedExe'])
    if windows_protection is not None:
        summary['windows_protection'] = windows_protection_evidence(*windows_protection, win['testedExe'])
    summary['windows_recovery_runtime'] = recovery_runtime(cold, recovery_save, recovery_rotation, windows_protection)
    inputs = win['inputs']
    require(inputs['sdk/sdk-bootstrap-candidate.json'] == summary['manifest'], 'Wrong Windows SDK')
    require(inputs['sdk/compiler'] == summary['compiler'], 'Different Windows compiler')
    for name in ('zan-gui-aot.exe', 'LLVM-C.dll', 'ld.lld.exe'):
        require(inputs['sdk/toolchain/' + name] == files['toolchain/' + name], f'Wrong SDK tool {name}')
    for name in ('zan_installer.py', 'zan_windows_installer.py'):
        require(inputs['sdk/' + name] == files['scripts/' + name], f'Wrong installer {name}')
    require(not win['signed'] and sorted(Path(k).suffix for k in win['packages']) == ['.msi', '.zip'],
            'Expected the unsigned Windows evaluation pair')
    for name, checksum in win['packages'].items():
        require(Path(name).name == name, 'Invalid package name')
        verified(windows / name, checksum)
        if name.endswith('.zip'):
            with zipfile.ZipFile(windows / name) as archive:
                require(hashlib.sha256(archive.read('ZanMind.exe')).hexdigest() == win['testedExe'],
                        'Unexpected portable program')
    dep = load(linux / 'report.json')
    if linux_permissions is not None:
        summary['linux_permissions'] = linux_permissions_evidence(linux_permissions, dep['sha256'])
    if linux_shared is not None:
        summary['linux_shared'] = linux_permissions_evidence(linux_shared, dep['sha256'], shared=True)
    if linux_metadata is not None:
        summary['linux_metadata'] = linux_permissions_evidence(linux_metadata, dep['sha256'], metadata=True)
    if portable_idle is not None:
        summary['portable_idle'] = portable_idle_evidence(portable_idle, win)
    if linux_recovery is not None:
        summary['linux_recovery'] = linux_recovery_evidence(linux_recovery, dep['sha256'])
    if linux_protection is not None:
        summary['linux_protection'] = linux_recovery_evidence(linux_protection, dep['sha256'], True)
    meta = load(build / 'build.json')
    require(dep['result'] == 'PASS' and win['version'] == dep['app'], 'Linux acceptance or version mismatch')
    require(win['sdkVersion'] == summary['sdk'] == dep['sdk'] == meta['sdk']['version'], 'Wrong SDK version')
    require(meta['sdk']['manifest_sha256'] == summary['manifest'], 'Wrong Linux SDK')
    lifecycle = linux.parent / dep['lifecycle']
    state = load(lifecycle / 'report.json')
    summary['linux_desktop'] = desktop_evidence(linux.parent / dep['desktop'], dep['sha256'])
    require(state['result'] == 'PASS', 'Linux checks failed')
    require(state['payload'] == 'ELF' and dep['sha256'] == meta['sha256'] == sha(build / 'ZanMind'),
            'Different Linux programs')
    for name in ('zan_installer.py', 'zan_unix_installer.py'):
        require([v for k, v in state['scripts'].items() if k.endswith('/' + name)] == [files['scripts/' + name]],
                f'Wrong Linux installer {name}')
    require(state['packages']['upgrade']['sha256'] == dep['deb_sha256'], 'Different Linux package')
    verified(lifecycle / dep['deb'], dep['deb_sha256'])
    if linux_fonts is not None:
        require(linux_routes is not None, 'Missing reference Linux route session')
        recommendation = 'fonts-noto-cjk | fonts-wqy-microhei'
        require(dep.get('font_recommendation') == state.get('font_recommendation') == recommendation
                and (linux / 'fonts.log').read_text().strip() == recommendation
                and 'Recommends: ' + recommendation in state['packages']['upgrade']['control'].splitlines(),
                'Missing Linux font recommendation')
    count = verify_linux_inputs(meta, inputs, files)
    if dpi is not None:
        summary['linux_dpi'] = dpi_evidence(dpi, dep['sha256'])
    if soak is not None:
        summary['windows_soak'] = soak_evidence(soak, win['testedExe'])
    if long_soak is not None:
        summary['windows_long_soak'] = soak_evidence(long_soak, win['testedExe'], long_run=True)
    if soak_exits is not None:
        require(long_soak and portable_idle, 'Exit evidence requires both completed long runs')
        summary['windows_soak_exits'] = soak_exit_evidence(soak_exits, long_soak, portable_idle)
    if identity is not None:
        summary['windows_save_identity'] = save_sessions(identity, win['testedExe'])
    if readonly is not None:
        summary['windows_save_readonly'] = save_sessions(readonly, win['testedExe'], readonly=True)
    if deny_write is not None:
        summary['windows_save_denied'] = save_sessions(deny_write, win['testedExe'], deny_write=True)
    if hardlink is not None or stream is not None:
        require(hardlink and stream, 'Need both hard-link and alternate stream save sessions')
        for kind, folders in [('hardlink', hardlink), ('stream', stream)]:
            summary['windows_save_' + kind] = save_sessions(folders, win['testedExe'], metadata=kind)
    if snapshot is not None:
        proofs = [snapshot_evidence(folder, win['testedExe']) for folder in snapshot]
        summary['windows_snapshot'] = {p['mode']: p for p in proofs}
        require(len(proofs) == len(summary['windows_snapshot']) == 4, 'Incomplete snapshot cases')
    if snapshot_transaction is not None:
        summary['windows_snapshot_transaction'] = snapshot_transaction_evidence(snapshot_transaction, win['testedExe'])
    if linux_transaction is not None:
        summary['linux_snapshot_transaction'] = snapshot_transaction_evidence(linux_transaction, dep['sha256'], True)
    if snapshot_creation is not None:
        summary['windows_snapshot_creation'] = creation_evidence(snapshot_creation, win['testedExe'])
    if linux_creation is not None:
        summary['linux_snapshot_creation'] = creation_evidence(linux_creation, dep['sha256'], linux=True)
    if offset_routes is not None:
        require(linux_routes is not None, 'Offset comparison requires Linux captures')
    if any(arg is not None for arg in (canvas, ports, branch, cpu_routes, fold_routes, linux_routes)):
        # Pillow is only required when verifying desktop canvas captures.
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        try:
            if canvas is not None:
                from route_canvas import verify
                summary['windows_canvas'] = verify(canvas, win['testedExe'])
            if linux_routes is not None:
                from route_ports import verify_linux, verify_linux_font
                offset = offset_routes is not None
                summary['linux_routes'] = verify_linux(linux_routes, dep['sha256'], offset)
                if offset:
                    from route_ports import verify as verify_offset
                    for backend, folder in zip(('default', 'cpu'), offset_routes, strict=True):
                        result = verify_offset(folder, win['testedExe'], backend=backend, offset=True)
                        require(result['document'] == summary['linux_routes']['offset']['document'],
                                'Different offset fixtures between platforms')
                        summary['windows_offset_' + backend] = result
                if linux_fonts is not None:
                    noto, noto_deb, wqy, wqy_deb = linux_fonts
                    require(len({p.resolve() for p in (linux_routes, noto, wqy)}) == 3, 'Reused font capture')
                    summary['linux_fonts'] = [
                        verify_linux_font(noto, dep['sha256'], 'fonts-noto-cjk', noto_deb, offset),
                        verify_linux_font(wqy, dep['sha256'], 'fonts-wqy-microhei', wqy_deb, offset)]
            if any(arg is not None for arg in (ports, branch, cpu_routes, fold_routes)):
                from route_ports import verify as verify_ports
                if ports is not None:
                    summary['windows_ports'] = verify_ports(ports, win['testedExe'])
                if branch is not None:
                    summary['windows_branch'] = verify_ports(branch, win['testedExe'], branch=True)
                if cpu_routes is not None:
                    require(ports and branch, 'CPU comparisons require both default route captures')
                    for name, folder in zip(('ports', 'branch'), cpu_routes, strict=True):
                        result = verify_ports(folder, win['testedExe'], branch=name == 'branch', backend='cpu')
                        require(result['document'] == summary['windows_' + name]['document'],
                                'Different CPU and default route fixtures')
                        summary['windows_cpu_' + name] = result
                if fold_routes is not None:
                    require(cpu_routes and branch, 'Compare folded captures with both fresh branch captures')
                    for backend, key, folder in zip(('default', 'cpu'), ('windows_branch', 'windows_cpu_branch'),
                                                    fold_routes, strict=True):
                        result = verify_ports(folder, win['testedExe'], branch=True, backend=backend, fold=True)
                        require(all(result[field] == summary[key][field] for field in ('document', 'pixels')),
                                'Initial branch state changed between sessions')
                        summary[key + '_fold'] = result
        finally:
            sys.path.pop(0)
    summary.update(app=win['version'], revision=win['revision'], dirty=win['dirty'], signed=False,
                   app_inputs=count, windows_exe=win['testedExe'], linux_elf=dep['sha256'],
                   packages={**win['packages'], dep['deb']: dep['deb_sha256']}, scope='local candidate only')
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('sdk', 'bootstrap', 'windows', 'linux', 'build', 'cold'):
        parser.add_argument('--' + option, type=Path, required=True)
    for option in ('dpi', 'soak', 'canvas'):
        parser.add_argument('--' + option, type=Path)
    parser.add_argument('--identity', type=Path, action='append', help='Repeat for each of four save conflict sessions')
    parser.add_argument('--readonly', type=Path, action='append', help='Repeat for each of four read-only save sessions')
    parser.add_argument('--deny-write', type=Path, action='append', help='Repeat for each of four ACL denial sessions')
    parser.add_argument('--hardlink', type=Path, action='append', help='Repeat for each of four linked document sessions')
    parser.add_argument('--stream', type=Path, action='append', help='Repeat for each of four named stream sessions')
    parser.add_argument('--snapshot', type=Path, action='append', help='Repeat for each of four snapshot sessions')
    parser.add_argument('--snapshot-transaction', type=Path, help='Deletion contention and restart evidence')
    parser.add_argument('--snapshot-creation', type=Path, help='Windows interrupted snapshot creation')
    parser.add_argument('--linux-creation', type=Path, help='Isolated Linux interrupted snapshot creation')
    parser.add_argument('--linux-transaction', type=Path, help='Linux deletion contention and restart evidence')
    parser.add_argument('--portable-stop', type=Path, nargs=2, metavar=('REHEARSAL', 'PREVIOUS_RELEASE'))
    parser.add_argument('--portable-idle', type=Path, help='Completed unscripted portable idle run of at least 48h')
    parser.add_argument('--sdk-parallel', type=Path, nargs=2, metavar=('NORMAL', 'CHECKED'))
    parser.add_argument('--sdk-cache-stress', type=Path, help='Six extra cold pairs and cache publication checks')
    parser.add_argument('--sdk-publication', type=Path, help='Object and archive contention and repair evidence')
    parser.add_argument('--sdk-installers', type=Path, nargs=2, metavar=('WINDOWS', 'LINUX'))
    parser.add_argument('--long-soak', type=Path, help='Complete interactive run with at least 48h of rests')
    parser.add_argument('--soak-exits', type=Path, help='Independent exit JSONL for the two completed long runs')
    parser.add_argument('--ports', type=Path, help='Blocked relationship endpoints in the 150% Windows canvas')
    parser.add_argument('--branch', type=Path, help='Blocked parent-child line in the 150% Windows canvas')
    parser.add_argument('--parallel-recovery', type=Path, help='32 groups of four concurrent recovery processes')
    parser.add_argument('--parallel-save', type=Path, help='Eight groups of four concurrent save processes')
    parser.add_argument('--windows-symbols', type=Path, help='Local LLD replay with a byte-identical Windows program')
    parser.add_argument('--cpu-routes', type=Path, nargs=2, metavar=('PORTS', 'BRANCH'))
    parser.add_argument('--fold-routes', type=Path, nargs=2, metavar=('DEFAULT', 'CPU'))
    parser.add_argument('--offset-routes', type=Path, nargs=2, metavar=('DEFAULT', 'CPU'))
    parser.add_argument('--linux-routes', type=Path, help='Linux offline Xvfb branch and relationship captures')
    parser.add_argument('--linux-fonts', type=Path, nargs=4, metavar=('NOTO', 'NOTO_DEB', 'WQY', 'WQY_DEB'))
    parser.add_argument('--linux-recovery', type=Path, help='Linux isolated cold startup and save matrix')
    parser.add_argument('--linux-protection', type=Path, help='Linux external draft replacement and touch cases')
    parser.add_argument('--linux-permissions', type=Path, help='Linux read-only and symlink save retry')
    parser.add_argument('--linux-shared', type=Path, help='Linux shared document and private draft save retry')
    parser.add_argument('--linux-metadata', type=Path, help='Linux hard link and extended attribute save retry')
    parser.add_argument('--windows-protection', type=Path, nargs=2, metavar=('REPLACE', 'TOUCH'))
    parser.add_argument('--recovery-save', type=Path, help='Repeated autosave, Save and quit cases')
    parser.add_argument('--recovery-rotation', type=Path, help='Repeated draft selection and exclusive locks')
    print(json.dumps(reconcile(**vars(parser.parse_args())), indent=2))
