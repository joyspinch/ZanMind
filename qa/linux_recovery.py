"""Exercise recovery prompts and autosave in private Linux Xvfb and tmpfs namespaces."""
import argparse
import json
import os
from pathlib import Path
import resource
import shutil
import stat
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
from linux_smoke import BASE, ISOLATE, check_server, digest
from recovery_startup import run as cold_start
from recovery_save import archive, check, check_edit, click, desktop_process, lock_path, run as save, wait_for
from verify_delivery import linux_permissions_evidence


def metadata_state(doc, kind):
    info = doc.stat()
    if kind == 'hardlink':
        alias = doc.with_name('alias')
        check(alias.samefile(doc), 'Hard link split before retry')
        value = digest(alias)
    else:
        value = os.getxattr(doc, 'user.zanmind-test').hex()
    return dict(inode=info.st_ino, links=info.st_nlink, value=value)


def permissions(source, shared=False, metadata=False):
    # Observe permissions on the original tmpfs before copying evidence to
    # the Windows workspace, where the POSIX mode bits would not survive.
    report = dict(environment=check_server(), sha256=digest(source), shared=shared, metadata=metadata,
                  cases={}, failures={})
    base = Path(tempfile.mkdtemp(dir='/tmp', prefix='permissions-'))
    for kind in (('hardlink', 'xattr') if metadata else ('readonly', 'link')):
        root = base / kind
        root.mkdir()
        doc = root / 'ordinary.xmind'
        original = archive(root / 'original.xmind', 'Normal save')
        doc.write_bytes(original)
        doc.chmod(0o600)
        drafts = root / 'ZanMind/recovery'
        script = root / 'steps.txt'
        env = dict(os.environ, HOME=str(root), XDG_CONFIG_HOME=str(root), XDG_STATE_HOME=str(root),
                   ZAN_UI_OUT=str(root), ZAN_UI_SCRIPT=str(script), ZANMIND_LANG='en')
        steps = (['wait 2600', 'redraw full'] + click('BtnBoard', 'Board1Item0Right', 'BoardClose')
                 + ['wait 6200', 'dump tree ready.json', 'wait 1800'] + click('Save')
                 + ['wait 1000', 'redraw full', 'dump tree blocked.json', 'wait 2000'] + click('New')
                 + ['dump tree dirty.json'] + click('DocumentCancel', 'Save')
                 + ['wait 1800', 'redraw full', 'dump tree saved.json', 'quit', ''])
        script.write_text('\n'.join(steps))
        try:
            with desktop_process([str(source), str(doc)], env, root) as proc:
                wait_for(proc, lambda: (root / 'ready.json').exists())
                draft, = drafts.glob('*.xmind')
                check_edit(draft)
                check(doc.read_bytes() == original and lock_path(draft).exists(), 'Missing recovery lock or early save')
                record = dict(draft_mode=stat.S_IMODE(draft.stat().st_mode), draft=digest(draft))
                if metadata:
                    if kind == 'hardlink':
                        os.link(doc, root / 'alias')
                    else:
                        os.setxattr(doc, 'user.zanmind-test', b'\x00\xffZanMind\x00')
                    record['before'] = metadata_state(doc, kind)
                elif kind == 'readonly':
                    doc.chmod(0o400)
                else:
                    doc.rename(root / 'backing')
                    doc.symlink_to('backing')
                wait_for(proc, lambda: (root / 'blocked.json').exists())
                record.update(protected_mode=stat.S_IMODE(doc.stat().st_mode),
                              link=os.readlink(doc) if doc.is_symlink() else None)
                check(doc.read_bytes() == original and lock_path(draft).exists()
                      and digest(draft) == record['draft'], 'Rejected save changed the original or live draft')
                (root / 'preserved.xmind').write_bytes(doc.read_bytes())
                (root / 'draft.xmind').write_bytes(draft.read_bytes())
                if metadata:
                    record['after'] = metadata_state(doc, kind)
                    if kind == 'hardlink':
                        (root / 'alias').unlink()
                    else:
                        os.removexattr(doc, 'user.zanmind-test')
                    record['removed'] = doc.stat().st_nlink == 1 and 'user.zanmind-test' not in os.listxattr(doc)
                elif kind == 'readonly':
                    doc.chmod(0o600)
                else:
                    (root / 'backing').replace(doc)
                if shared:
                    doc.chmod(0o640 if kind == 'readonly' else 0o660)
                    before = doc.stat()
                    record.update(retry_mode=stat.S_IMODE(before.st_mode), owner=before.st_uid, group=before.st_gid)
                proc.wait(timeout=25)
            check_edit(doc)
            check(not list(drafts.iterdir()) and not list(root.glob('.zanmind-*.tmp')), 'Leftover draft or temporary')
            record.update(saved_mode=stat.S_IMODE(doc.stat().st_mode), saved=digest(doc))
            if shared:
                final = doc.stat()
                record.update(saved_owner=final.st_uid, saved_group=final.st_gid)
            report['cases'][kind] = record
        except Exception as error:
            report['failures'][kind] = repr(error)
        finally:
            shutil.copytree(root, Path.cwd() / kind, symlinks=True, copy_function=shutil.copyfile,
                            ignore=shutil.ignore_patterns('.cache'))
    report['final_sha256'] = digest(source)
    Path('report.json').write_text(json.dumps(report, indent=2))
    print(linux_permissions_evidence(Path.cwd(), report['sha256'], shared=shared, metadata=metadata))
    return 0


def run(source, rounds, protection):
    environment = check_server()
    original = digest(source)
    base = Path(tempfile.mkdtemp(dir='/tmp', prefix='recovery-'))
    ok = True
    matrix = [('replace', save), ('touch', save)] if protection else [('cold', cold_start), ('save', save)]
    for name, action in matrix:
        root = base / name
        root.mkdir()
        out = Path.cwd() / name
        out.mkdir()
        report = dict(sha256=original, rounds=rounds)
        if name == 'cold':
            report.update(passed={'default': 0, 'cpu': 0}, drafts={}, failures=[], complete=False)
        else:
            report.update(passed=False, cases={}, failures={})
        path = out / 'report.json'
        for i in range(rounds):
            for backend in ('default', 'cpu'):
                key = f'{backend}-{i:03}'
                try:
                    record = (action(source, root, backend, i, mutation=name) if protection
                              else action(source, root, backend, i))
                    if name == 'cold':
                        report['drafts'][key] = record
                        report['passed'][backend] += 1
                    else:
                        report['cases'][key] = record
                    print('PASS', name, key, flush=True)
                except Exception as error:
                    if name == 'cold':
                        report['failures'].append(dict(case=key, error=repr(error)))
                    else:
                        report['failures'][key] = repr(error)
                    print('FAIL', name, key, repr(error), flush=True)
                finally:
                    if (root / key).exists():
                        shutil.copytree(root / key, out / key, symlinks=True, copy_function=shutil.copyfile,
                                        ignore=shutil.ignore_patterns('.cache'))
                    path.write_text(json.dumps(report, indent=2), encoding='utf-8')
            if report['failures']:
                break
        report['final_sha256'] = digest(source)
        passed = not report['failures'] and report['final_sha256'] == original
        ok = ok and passed
        if name == 'cold':
            report.update(complete=passed, ok=passed)
        else:
            report['passed'] = passed
        path.write_text(json.dumps(report, indent=2), encoding='utf-8')
    result = dict(environment=environment, sha256=original, final_sha256=digest(source),
                  rounds=rounds, passed=ok, protection=protection)
    Path('report.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    return int(not ok or result['final_sha256'] != original)


if __name__ == '__main__':
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--rounds', type=int, default=12)
    parser.add_argument('--protection', action='store_true', help='Externally replace or touch a live draft')
    parser.add_argument('--permissions', action='store_true', help='Read-only and symlink changes during editing')
    parser.add_argument('--shared', action='store_true', help='Retry with group read or write access')
    parser.add_argument('--metadata', action='store_true', help='Hard link and extended attribute during editing')
    parser.add_argument('--virtual', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.shared and not args.permissions:
        parser.error('--shared requires --permissions')
    if args.metadata and (not args.permissions or args.shared):
        parser.error('Use --metadata with --permissions in a separate session')
    if args.protection and args.permissions:
        parser.error('Use separate sessions for draft and destination changes')
    source = args.source.resolve(strict=True)
    with source.open('rb') as stream:
        header = stream.read(20)
    if not header.startswith(b'\x7fELF\x02\x01') or header[18:20] != b'\x3e\x00' or not os.access(source, os.X_OK):
        parser.error('Expected executable x86-64 ELF')
    if not 1 <= args.rounds <= 100:
        parser.error('Expected 1..100 rounds')
    if args.virtual and Path.cwd().parent == BASE and Path.cwd().name.startswith('recovery-'):
        if args.permissions:
            sys.exit(permissions(source, args.shared, args.metadata))
        sys.exit(run(source, args.rounds, args.protection))
    if args.virtual or os.geteuid() == 0:
        parser.error('Run as a normal Linux user')
    out = tempfile.mkdtemp(dir=BASE, prefix='recovery-')
    print(out, flush=True)
    sys.exit(subprocess.call(['unshare', '-Urnm', '--propagation', 'private', 'sh', '-ec',
                              ISOLATE, 'linux-recovery', sys.executable, '-I', '-B', HERE, '--virtual',
                              '--source', source, '--rounds', str(args.rounds),
                              *(['--protection'] if args.protection else []),
                              *(['--shared'] if args.shared else []),
                              *(['--metadata'] if args.metadata else []),
                              *(['--permissions'] if args.permissions else [])],
                             cwd=out, env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C.UTF-8',
                                           'PARENT_NET': os.readlink('/proc/self/ns/net'),
                                           'PARENT_MNT': os.readlink('/proc/self/ns/mnt')}))
