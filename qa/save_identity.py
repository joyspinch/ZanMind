"""Exercise external replacement, unsaved edits and retry on a private Windows desktop."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import zipfile
import zlib


ROOT = Path(__file__).resolve().parents[1]
LABELS = {
    'en': ('New', 'Save', 'Could not save: The file changed or was removed. Save a copy.', 'Saved'),
    'es': ('Nuevo', 'Guardar', 'No se pudo guardar: El archivo cambió o se eliminó. Guarda una copia.', 'Guardado'),
    'zh-CN': ('新建', '保存', '保存失败: 文件已被修改或移除，请另存为', '已保存'),
    'zh-TW': ('新增', '儲存', '儲存失敗: 檔案已被修改或移除，請另存新檔', '已儲存'),
}
READ_ONLY = {
    'en': 'Could not save: The destination is read-only or a link. Save a copy.',
    'es': 'No se pudo guardar: El destino es de solo lectura o es un enlace. Guarda una copia.',
    'zh-CN': '保存失败: 目标只读或是链接，请另存为',
    'zh-TW': '儲存失敗: 目標唯讀或為連結，請另存新檔',
}
DENIED = {
    'en': 'Could not save: Cannot write or preserve file permissions. Save a copy.',
    'es': 'No se pudo guardar: No se puede escribir o conservar los permisos. Guarda una copia.',
    'zh-CN': '保存失败: 无法写入或保留文件权限，请另存为',
    'zh-TW': '儲存失敗: 無法寫入或保留檔案權限，請另存新檔',
}
METADATA = {
    'en': 'Could not save: Cannot preserve hard links or file metadata. Save as a new file.',
    'es': 'No se pudo guardar: Se perderían enlaces físicos o metadatos. Guarda una copia.',
    'zh-CN': '保存失败: 无法保留硬链接或文件附加信息，请另存为新文件',
    'zh-TW': '儲存失敗: 無法保留硬連結或檔案附加資訊，請另存新檔',
}
STREAM_CONTENT = b'\x00\xffZanMind metadata fixture\x00'


def metadata_state(source, extra, kind):
    info = source.stat()
    return dict(identity=[info.st_dev, info.st_ino], links=info.st_nlink, digest=digest(extra),
                alias=source.samefile(extra) if kind == 'hardlink' else False)


def document_acl(path, deny=None):
    """Apply a protected owner-only test ACL, or just read it. Never record user SIDs."""
    import ctypes as ct
    api = ct.WinDLL('advapi32', use_last_error=True)
    if deny is not None:
        descriptor = ct.c_void_p()
        sddl = 'D:P' + ('(D;;0x2;;;OW)' if deny else '') + '(A;;FA;;;OW)'
        if not api.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, ct.byref(descriptor), None):
            raise ct.WinError(ct.get_last_error())
        try:
            if not api.SetFileSecurityW(str(path), 0x80000004, descriptor):
                raise ct.WinError(ct.get_last_error())
        finally:
            ct.windll.kernel32.LocalFree(descriptor)
    buf, used = ct.create_string_buffer(131072), ct.c_uint()
    if not api.GetFileSecurityW(str(path), 5, buf, len(buf), ct.byref(used)):
        raise ct.WinError(ct.get_last_error())
    try:
        with path.open('r+b'):
            blocked = False
    except PermissionError:
        blocked = True
    return dict(blocked=blocked, owner_dacl=hashlib.sha256(buf.raw[:used.value]).hexdigest())


def check(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def visible_text(node):
    if node.get('visible'):
        yield node.get('text') or ''
        for child in node.get('kids', []):
            yield from visible_text(child)


def verify(folder, expected, readonly=False, deny_write=False, metadata=None):
    def load(name):
        return json.loads((folder / name).read_bytes())

    report = load('report.json')
    lang = report['language']
    new, save, conflict, saved = LABELS[lang]
    check(report.get('readonly', False) is readonly and report.get('deny_write', False) is deny_write
          and report.get('metadata') == metadata and sum(map(bool, (readonly, deny_write, metadata))) <= 1,
          'Wrong save scenario')
    if metadata:
        conflict = METADATA[lang]
        before = report['metadata_before']
        linked = metadata == 'hardlink'
        checksum = digest(folder / 'original.xmind') if linked else hashlib.sha256(STREAM_CONTENT).hexdigest()
        check(metadata in ('hardlink', 'stream') and before == report['metadata_after']
              and len(before['identity']) == 2 and all(type(n) is int and n > 0 for n in before['identity'])
              and before['alias'] is linked and before['links'] == (2 if linked else 1)
              and before['digest'] == checksum and report['metadata_removed'] is True,
              'Unexpected document metadata transition')
    if deny_write:
        conflict = DENIED[lang]
        acl = report['acl']
        check(acl['before'] == acl['after'] and acl['retry'] == acl['final']
              and acl['before']['blocked'] is True and acl['retry']['blocked'] is False
              and acl['before']['owner_dacl'] != acl['retry']['owner_dacl']
              and all(len(row['owner_dacl']) == 64 and set(row['owner_dacl']) <= set('0123456789abcdef')
                      for row in acl.values()), 'Unexpected access control transition')
    if readonly:
        conflict = READ_ONLY[lang]
        check(report['protected_before'] is True and report['protected_after'] is True
              and report['protected_retry'] is False, 'Unexpected read-only transition')
    check(report['sha256'] == report['final_sha256'] == expected, 'Different executable')
    status = load('exit.json')
    errors = (folder / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
    check(status['exit'] == 0 and status['killed'] is False and status['backend'] == 'default'
          and not any(s in errors for s in ('guard (', 'fatal (', 'Unhandled exception')), 'Runtime failure')
    log = (folder / 'results.log').read_text(encoding='utf-8').splitlines()
    actions = [s.split()[1] if s.startswith('clickid') else s.split()[-1]
               for s in log if s.startswith(('clickid', 'dump tree'))]
    check(actions == ['@BtnBoard', '@Board1Item0Right', '@BoardClose', 'ready.json', '@' + save,
                      'conflict.json', '@' + new, 'dirty.json', '@DocumentCancel', '@' + save, 'saved.json']
          and log[-2:] == ['quit', 'DONE pass=0 fail=0 command_errors=0'], 'Incomplete save sequence')
    check('plumless' in visible_text(load('ready.json')['root']), 'Wrong document opened')
    check(conflict in visible_text(load('conflict.json')['root']), 'Missing localized save error')
    buttons = {c['name'] for c in load('dirty.json')['inputTargets'] if c['visible'] and c['enabled']}
    check({'DocumentSave', 'DocumentDiscard', 'DocumentCancel'} <= buttons, 'Missing unsaved changes prompt')
    # The status bar truncates long paths. Check the visible success label here
    # and the exact destination archive and task state below.
    check(any(t.startswith(saved + ': ') for t in visible_text(load('saved.json')['root'])),
          'Missing retry confirmation')
    original, preserved, final = [folder / (s + '.xmind') for s in ('original', 'preserved', 'working')]
    archives = [original, preserved, final]
    expected_content = [(original, 'plumless', 'task-0'), (final, 'plumless', 'task-50')]
    a = b = original.read_bytes()
    if not readonly and not deny_write and not metadata:
        replacement = folder / 'replacement.xmind'
        archives.append(replacement)
        expected_content.append((replacement, 'buckeroo', 'task-0'))
        b = replacement.read_bytes()
        check(a != b and len(a) == len(b) and zlib.crc32(a) == zlib.crc32(b), 'Invalid collision fixtures')
    check(type(report['original_ns']) is int and report['original_ns'] > 0
          and report['original_ns'] == report['replacement_ns'] and preserved.read_bytes() == b,
          'Replacement metadata changed or bytes overwritten')
    for path, title, marker in expected_content:
        with zipfile.ZipFile(path) as archive:
            check(archive.testzip() is None, 'Corrupt archive')
            root = json.loads(archive.read('content.json'))[0]['rootTopic']
            check(root['title'] == title and root['children']['attached'][0]['markers'] == [{'markerId': marker}],
                  'Unexpected document content')
    check(not list(folder.glob('.zanmind-*.tmp')), 'Unreleased temporary file')
    evidence = {p.name: digest(p) for p in archives}
    check(report['archives'] == evidence, 'Changed archive evidence')
    return dict(language=lang, crc32=zlib.crc32(a), size=len(a), archives=evidence,
                report_sha256=digest(folder / 'report.json'))


def run(exe, lang, readonly=False, deny_write=False, metadata=None):
    sys.path[:0] = [str(ROOT / 'qa'), str(ROOT / 'scripts')]
    from windows_desktop import desktop_name
    from test_recovery import archive, click, desktop_process, wait_for

    check(os.name == 'nt' and desktop_name().startswith('ZanMindQA'), 'Requires qa/windows_desktop.py')
    prefix = 'save-acl-' if deny_write else 'save-readonly-' if readonly else 'save-identity-'
    if metadata:
        prefix = 'save-' + metadata + '-'
    folder = Path(tempfile.mkdtemp(dir=ROOT / 'build/test_artifacts', prefix=prefix))
    print(folder, flush=True)
    new, save, _, _ = LABELS[lang]
    report = dict(sha256=digest(exe), language=lang, readonly=readonly, deny_write=deny_write)
    source = folder / 'working.xmind'
    before = archive(folder / 'original.xmind', 'plumless')
    after = before if readonly or deny_write or metadata else archive(folder / 'replacement.xmind', 'buckeroo')
    source.write_bytes(before)
    stamp = source.stat()
    report['original_ns'] = stamp.st_mtime_ns
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('ZANMIND_', 'ZAN_'))}
    for key in ('LOCALAPPDATA', 'APPDATA', 'HOME', 'XDG_CONFIG_HOME', 'XDG_STATE_HOME', 'ZAN_UI_OUT'):
        env[key] = str(folder)
    script = folder / 'steps.txt'
    env.update(ZAN_UI_SCRIPT=str(script), ZANMIND_LANG=lang)
    steps = (['wait 2600', 'redraw full'] + click('BtnBoard', 'Board1Item0Right', 'BoardClose')
             + ['dump tree ready.json', 'wait 1800'] + click(save)
             + ['wait 850', 'redraw full', 'dump tree conflict.json', 'wait 1600'] + click(new)
             + ['dump tree dirty.json'] + click('DocumentCancel', save)
             + ['wait 1600', 'redraw full', 'dump tree saved.json', 'quit', ''])
    script.write_text('\n'.join(steps), encoding='utf-8')
    with desktop_process([str(exe), str(source)], env, folder) as proc:
        wait_for(proc, lambda: (folder / 'ready.json').exists())
        try:
            if metadata:
                report['metadata'] = metadata
                if metadata == 'hardlink':
                    extra = folder / 'second-name.data'
                    os.link(source, extra)
                else:
                    extra = Path(str(source) + ':ZanMindTest')
                    extra.write_bytes(STREAM_CONTENT)
                    os.utime(source, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
                report['metadata_before'] = metadata_state(source, extra, metadata)
            elif deny_write:
                report['acl'] = dict(before=document_acl(source, True))
            elif readonly:
                source.chmod(stat.S_IREAD)
                report['protected_before'] = not bool(source.stat().st_mode & stat.S_IWRITE)
            else:
                source.write_bytes(after)
                os.utime(source, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
            wait_for(proc, lambda: (folder / 'conflict.json').exists())
            report['replacement_ns'] = source.stat().st_mtime_ns
            preserved = source.read_bytes()
            (folder / 'preserved.xmind').write_bytes(preserved)
            check(preserved == after, 'First Save overwrote protected content')
            if metadata:
                report['metadata_after'] = metadata_state(source, extra, metadata)
            elif deny_write:
                report['acl']['after'] = document_acl(source)
            elif readonly:
                report['protected_after'] = not bool(source.stat().st_mode & stat.S_IWRITE)
            else:
                source.write_bytes(before)
        finally:
            if metadata and 'metadata_before' in report:
                extra.unlink()
                report['metadata_removed'] = not extra.exists() and source.stat().st_nlink == 1
            elif deny_write and 'acl' in report:
                report['acl']['retry'] = document_acl(source, False)
            elif readonly:
                source.chmod(stat.S_IREAD | stat.S_IWRITE)
                report['protected_retry'] = not bool(source.stat().st_mode & stat.S_IWRITE)
        proc.wait(timeout=25)
    if deny_write:
        report['acl']['final'] = document_acl(source)
    report['final_sha256'] = digest(exe)
    report['archives'] = {p.name: digest(p) for p in folder.glob('*.xmind')}
    (folder / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(verify(folder, report['sha256'], readonly, deny_write, metadata), indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', type=Path, default=ROOT / 'build/ZanMind.exe')
    parser.add_argument('--language', choices=(*LABELS, 'all'), default='en')
    protection = parser.add_mutually_exclusive_group()
    protection.add_argument('--readonly', action='store_true', help='Protect the open document before saving')
    protection.add_argument('--deny-write', action='store_true', help='Deny write data using an NTFS ACL')
    protection.add_argument('--metadata', choices=('hardlink', 'stream'), help='Add metadata after opening')
    options = parser.parse_args()
    for language in LABELS if options.language == 'all' else [options.language]:
        run(options.exe.resolve(strict=True), language, options.readonly, options.deny_write, options.metadata)
