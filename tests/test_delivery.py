"""Windows unsigned release acceptance. Run python tests/test_delivery.py build/release-..."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import test_ai
from test_workflows import click, read_root, targets


def digest(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def check_delivery(release):
    report = json.loads((release / 'release.json').read_text(encoding='utf-8-sig'))
    archive, = release.glob('*.zip')
    msi, = release.glob('*.msi')
    for file in archive, msi:
        sha = digest(file)
        assert report['packages'][file.name] == sha
        assert Path(str(file)+'.sha256').read_text().strip() == f'{sha}  {file.name}'
    work = Path(tempfile.mkdtemp(prefix='delivery-', dir=test_ai.OUTPUT))
    exe = work / 'ZanMind.exe'
    with zipfile.ZipFile(archive) as z:
        names = ['PRIVACY.md', 'README.md', 'ZanMind.exe']
        if 'portable/publicKey' in report['inputs']:
            names += ['ZanMindUpdate.exe', 'portable.version']
            assert z.read('portable.version').decode('ascii') == report['version']
        assert sorted(z.namelist()) == names and z.testzip() is None
        z.extractall(work)
    if 'portable/publicKey' in report['inputs']:
        assert subprocess.run([work / 'ZanMindUpdate.exe'], cwd=work, timeout=15).returncode == 2
    assert digest(exe) == report['testedExe']
    for doc in 'PRIVACY.md', 'README.md':
        assert digest(work / doc) == report['inputs'][doc]
    wix = os.getenv('ZAN_WIX') or shutil.which('wix') or ROOT / 'build/tools/wix/wix.exe'
    subprocess.run([wix, 'msi', 'decompile', msi, '-x', 'cab', '-o', 'payload.wxs'], check=True, cwd=work)
    contents = [digest(p) for p in (work / 'cab').rglob('*') if p.is_file()]
    assert sorted(contents) == sorted(digest(work / f) for f in ['ZanMind.exe', 'PRIVACY.md', 'README.md'])
    print('PASS: MSI and portable ZIP match tested executable and both documents', flush=True)
    with patch.object(test_ai, 'EXE', exe), test_ai.ThreadingHTTPServer(('127.0.0.1', 0), test_ai.MockModel) as server:
        big_map(server)


def big_map(server):
    # 1 root, 99 intermediate nodes with 100 leaves each = 10,000 topics.
    def setup(profile):
        doc = profile / 'scale.xmind'
        branches = [{'id': f'b{i}', 'title': f'Branch {i}', 'children': {'attached': [
            {'id': f'b{i}t{j}', 'title': f'Node {i}-{j}'} for j in range(100)]}} for i in range(99)]
        root = {'id': 'root', 'title': 'Scale', 'children': {'attached': branches}}
        with zipfile.ZipFile(doc, 'w', compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr('content.json', json.dumps([{'id': 'sheet', 'title': 'Scale', 'rootTopic': root}]))
        key = 'file-' + hashlib.sha256(str(doc.resolve()).lower().encode('utf-8')).hexdigest()
        history = profile / 'snapshots'
        history.mkdir()
        records = []
        for index in range(23):
            item = {'id': f'old-{index}', 'timestamp': '2026-01-01', 'topicCount': 10000, 'label': 'Old'}
            if index < 20:
                item['archiveSha256'] = digest(doc)
            if index < 21:
                item['documentKey'] = key if index < 20 else 'other-book'
            if index == 22:
                item['documentKey'] = key  # Older format, no recorded digest.
            records.append(item)
            shutil.copyfile(doc, history / f'old-{index}.xmind')
        (history / 'index.json').write_text(json.dumps(records), encoding='utf8')
        return doc

    steps = ['wait 5500', 'redraw full'] + click('BtnZoomReset','BtnZoomIn') + ['dump tree zoom.json']
    steps += click('BtnZoomOut', 'BtnSnapshots', 'SnapshotTake') + ['wait 1600', 'redraw full', 'dump tree snapshot.json']
    folder = test_ai.run(server, 'delivery', steps, setup=setup, timeout=65)
    assert not server.requests
    zoom = targets(folder, 'zoom', 'BtnZoom', 'BtnZoomReset')
    assert zoom['BtnZoomReset']['text'] == '120%'
    targets(folder, 'snapshot', 'Snapshot', 'SnapshotRestore0', 'SnapshotNext')
    history = folder / 'ZanMind/snapshots'
    assert not list(history.glob('.zanmind-*.lock')), 'Snapshot locks must not grow with history'
    records = json.loads((history / 'index.json').read_text(encoding='utf8'))
    assert len(records) == 23 and records[0]['topicCount'] == 10000
    assert records[0]['archiveSha256'] == digest(history / (records[0]['id'] + '.xmind'))
    assert not (history / 'old-19.xmind').exists()
    for i in (18, 20, 21, 22):
        assert digest(history / f'old-{i}.xmind') == digest(folder / 'ZanMind/scale.xmind')
    root = read_root(history / (records[0]['id'] + '.xmind'))
    assert root['children']['attached'][-1]['children']['attached'][-1]['title'] == 'Node 98-99'
    print('PASS: 10,000 topics, desktop zoom, snapshot and per-document history retention')


if __name__ == '__main__':
    check_delivery(Path(sys.argv[1]).resolve())
