"""Offline desktop integration tests. Only a loopback server and synthetic settings are used."""
from contextlib import contextmanager
import json
import os
import subprocess
import tempfile
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXE = ROOT / 'build' / ('ZanMind.exe' if os.name == 'nt' else 'ZanMind')
OUTPUT = ROOT / 'build' / 'test_artifacts'
DRAFT = '# Local plan\n## Verify results\n### Review'
BRANCH_DRAFT = ('# Local plan\n## Check\n### Omit\n## Check\n### Keep\n#### Detail\n## '
                + '长标题🚀Roadmap' * 24 + '\n## Later\n## Finish\n### Review')
RETRY_DRAFT = '# Local plan\n## Skip\n### Omit\n## Verify results'
LONG_REPLY = 'Long result ' + 'Roadmap' * 2400


def linux_failure_counters(proc, folder):
    """Record scheduling counters for the fixture process before cleanup."""
    task = Path('/proc') / str(proc.pid) / 'task'
    samples = []
    for attempt in range(2):
        if proc.poll() is not None:
            break
        threads = {}
        for entry in task.iterdir():
            try:
                # Fields after comm start at state (3). Skip the command itself.
                fields = (entry / 'stat').read_bytes().rsplit(b') ', 1)[1].split()
                threads[entry.name] = dict(state=fields[0].decode('ascii'),
                                           user_ticks=int(fields[11]), kernel_ticks=int(fields[12]))
            except (OSError, ValueError, IndexError):
                continue  # A worker may exit during enumeration.
        samples.append(dict(monotonic=time.monotonic(), threads=threads))
        if not attempt:
            time.sleep(.2)
    (folder / 'process.json').write_text(json.dumps(dict(
        pid=proc.pid, ticks_per_second=os.sysconf('SC_CLK_TCK'), samples=samples)), encoding='utf-8')


@contextmanager
def desktop_process(args, env, folder):
    """Keep diagnostics even on a timeout or failure before the first UI assertion."""
    with (folder / 'diagnostics.log').open('wb') as output, subprocess.Popen(
            args, cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
            stdout=output, stderr=subprocess.STDOUT) as proc:
        try:
            yield proc
        except BaseException:
            if os.name == 'nt' and proc.poll() is None:
                # Only inspect the disposable test process. Capture counters, never a memory dump.
                try:
                    with (folder / 'process.json').open('wb') as snapshot:
                        subprocess.run(['pwsh', '-NoProfile', '-NonInteractive', '-Command',
                                        f'$p=Get-Process -Id {proc.pid} -ErrorAction Stop; '
                                        '$p | Select-Object Id,Responding,CPU,HandleCount,PrivateMemorySize64,'
                                        '@{n="Threads";e={$_.Threads | Select-Object Id,ThreadState,WaitReason,'
                                        '@{n="CpuMs";e={$_.TotalProcessorTime.TotalMilliseconds}}}} | '
                                        'ConvertTo-Json -Depth 4'], stdout=snapshot, stderr=subprocess.DEVNULL,
                                       timeout=8, creationflags=subprocess.CREATE_NO_WINDOW)
                except (OSError, subprocess.SubprocessError):
                    pass
            elif os.name == 'posix' and Path('/proc/self/task').is_dir() and proc.poll() is None:
                try:
                    linux_failure_counters(proc, folder)
                except (OSError, ValueError):
                    pass
            raise
        finally:
            killed = proc.poll() is None
            if killed:
                proc.kill()
            proc.wait(timeout=10)
            (folder / 'exit.json').write_text(json.dumps(dict(pid=proc.pid, exit=proc.returncode,
                killed=killed, backend=env.get('ZAN_GUI_BACKEND', 'default'))), encoding='utf-8')


class MockModel(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.server.requests.append((self.path, body))
        mode = self.server.mode
        if mode == 'slow':
            time.sleep(1.2)
        text = 'unstructured reply' if mode == 'invalid' else DRAFT
        if mode == 'branches':
            text = BRANCH_DRAFT
        if mode in ('bad-index', 'blocked-snapshots'):
            text = RETRY_DRAFT
        if mode == 'long-reply':
            text = LONG_REPLY
        if mode == 'limited':
            response = {'error': {'message': 'rate limit (synthetic detail)'}}
        elif self.path.endswith('/messages'):
            response = {'type': 'message', 'content': [{'type': 'text', 'text': text}]}
        else:
            response = {'choices': [{'message': {'role': 'assistant', 'content': text}}]}
        data = json.dumps(response).encode()
        self.send_response(429 if mode == 'limited' else 200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def run(server, mode, steps, protocol='openai', legacy=False, *, lang='en', client=None, document=None, model='offline-demo', timeout=28, setup=None):
    server.requests = []
    server.mode = mode
    folder = Path(tempfile.mkdtemp(prefix='ai-' + mode + '-', dir=OUTPUT))
    print('Running', folder, flush=True)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('ZANMIND_', 'ZAN_UI_'))}
    for var in ('LOCALAPPDATA', 'HOME', 'XDG_CONFIG_HOME', 'XDG_STATE_HOME', 'ZAN_UI_OUT'):
        env[var] = str(folder)
    script = folder / 'steps.txt'
    script.write_text('\n'.join([*(['wait 1000'] if client else []), 'redraw full', 'wait 250', *steps, 'quit', '']), encoding='utf-8')
    url = f'http://127.0.0.1:{server.server_port}/v1'
    env.update(ZAN_UI_SCRIPT=str(script), ZANMIND_LANG=lang, ZANMIND_AI_BASE_URL=url,
               ZANMIND_AI_MODEL=model, ZANMIND_AI_PROTOCOL=protocol, ZANMIND_AI_API_KEY='local-test')
    config = folder / ('Library/Application Support' if os.sys.platform == 'darwin' else '') / 'ZanMind' / 'settings.json'
    config.parent.mkdir(parents=True, exist_ok=True)
    prefs = {'language': lang, 'aiModel': model, 'aiBaseUrl': url, 'aiProtocol': protocol}
    if legacy:
        prefs['aiApiKey'] = 'migration-fixture'
    config.write_text(json.dumps(prefs), encoding='utf-8')
    if setup:
        document = setup(config.parent)
    with desktop_process([str(EXE)] + ([str(document)] if document else []), env, folder) as proc:
        deadline = time.monotonic() + timeout
        if client:
            client(proc, folder, deadline)
        proc.wait(timeout=max(0, deadline - time.monotonic()))
    stderr = (folder / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
    log = (folder / 'results.log').read_text(encoding='utf-8') if (folder / 'results.log').exists() else ''
    print('Exit', proc.returncode, 'requests', len(server.requests), flush=True)
    assert proc.returncode == 0 and 'guard (' not in stderr and 'Unhandled exception' not in stderr, (stderr, log)
    assert 'fail=0 command_errors=0' in log, log
    assert 'aiApiKey' not in json.loads(config.read_text(encoding='utf-8'))
    return folder


def snapshot_failure(server, open_studio, send, damaged_index):
    original = {'id': 'root', 'title': 'Original', 'notes': {'plain': {'content': 'Private note'}},
                'href': 'https://example.invalid/private', 'children': {'attached': [{'id': 'child', 'title': 'Child'}]}}
    sheets = [{'id': 'sheet', 'title': 'Original sheet', 'rootTopic': original}]
    broken = b'[{"id":"old","label":"Keep","timestamp":"2026-01-01","topicCount":2},null]'

    def setup(profile):
        doc = profile / 'original.xmind'
        with zipfile.ZipFile(doc, 'w') as archive:
            archive.writestr('content.json', json.dumps(sheets))
        directory = profile / 'snapshots'
        if damaged_index:
            directory.mkdir()
            (directory / 'old.xmind').write_bytes(doc.read_bytes())
            (directory / 'index.json').write_bytes(broken)
        else:
            # A regular file blocks directory creation even when running as admin.
            directory.write_bytes(b'blocked')
        return doc

    actions = ('AiInsert', 'AiNewSheet', 'AiAppendNote')
    steps = ['wait 2600'] + open_studio + ['clickid AiInstruction', 'type Check'] + send
    steps += ['type -edited', 'redraw full', 'clickid AiBranch0', 'redraw full', 'dump tree edited.json']
    for action in actions:
        steps += ['clickid ' + action, 'wait 250', 'redraw full', f'dump tree {action}.json']
    steps += ['clickid AiDiscard', 'wait 300', 'redraw full', 'dump tree unchanged.json',
              'clickid Save', 'wait 1600']
    folder = run(server, 'bad-index' if damaged_index else 'blocked-snapshots', steps, setup=setup)
    assert len(server.requests) == 1, 'Retrying a local edit must not send a second request'
    assert server.requests[0][1]['messages'][-1]['content'] == 'Check\n\n- Original\n  - Child'
    for stage in ('edited', *actions):
        tree = json.loads((folder / f'{stage}.json').read_text(encoding='utf-8'))
        targets = {c['name']: c for c in tree['inputTargets']}
        assert targets['AiPreview']['value'] == RETRY_DRAFT + '-edited', stage
        assert targets['AiBranch1']['text'].endswith('Verify results-edited'), stage
        assert [targets[f'AiBranch{i}']['isChecked'] for i in range(2)] == ['false', 'true'], stage
        assert all(targets[name]['enabled'] for name in actions), stage
    unchanged = json.loads((folder / 'unchanged.json').read_text(encoding='utf-8'))
    assert not any(c['name'] == 'Undo' and c['enabled'] for c in unchanged['inputTargets'])
    doc = next(folder.rglob('original.xmind'))
    with zipfile.ZipFile(doc) as archive:
        assert 'manifest.json' in archive.namelist(), 'Expected a fresh save of the in-memory document'
        saved = json.loads(archive.read('content.json'))
    assert len(saved) == 1 and saved[0]['title'] == sheets[0]['title']
    root = saved[0]['rootTopic']
    assert root['title'] == original['title'] and root['notes']['plain']['content'] == 'Private note'
    assert [(t['id'], t['title']) for t in root['children']['attached']] == [('child', 'Child')]
    directory = doc.parent / 'snapshots'
    if damaged_index:
        assert (directory / 'index.json').read_bytes() == broken
        assert list(directory.glob('*.xmind')) == [directory / 'old.xmind']
        with zipfile.ZipFile(directory / 'old.xmind') as archive:
            assert json.loads(archive.read('content.json')) == sheets
    else:
        assert directory.read_bytes() == b'blocked'


def branch_selection(server, open_studio, send):
    from test_workflows import click, targets

    client = None
    if os.name == 'nt':
        import ctypes
        from test_layout import narrow
        ctypes.windll.user32.SetProcessDPIAware()
        client = narrow

    def setup(profile):
        path = profile / 'branches.xmind'
        original = {'id': 'sheet', 'title': 'Original', 'rootTopic': {'id': 'root', 'title': 'Root'}}
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr('content.json', json.dumps([original]))
        return path

    def outline(topic):
        return topic['title'], [outline(c) for c in topic.get('children', {}).get('attached', [])]

    expected = ('Local plan', [('Check', [('Keep', [('Detail', [])])]), ('Finish', [('Review-edited', [])])])
    cases = [
        ('en', 'Select all', 'Select none', 'AiInsert', 'Save'),
        ('es', 'Todas', 'Ninguna', 'AiNewSheet', 'Guardar'),
        ('zh-CN', '全选', '全不选', 'AiAppendNote', '保存'),
        ('zh-TW', '全選', '全不選', 'AiDiscard', '儲存'),
    ]
    for lang, all_text, none_text, action, save in cases:
        steps = ['wait 2600'] + open_studio + send + click('AiBranchNone', 'AiInsert')
        # A blocked insert returns focus to the editor. Editing a leaf must not select everything again.
        steps += ['type -edited', 'redraw full'] + click('AiNewSheet') + ['dump tree empty.json']
        steps += click('AiBranchAll', 'AiBranchNext') + ['dump tree all.json']
        steps += click('AiBranchNone', 'AiBranch4', 'AiBranchPrev', 'AiBranch1') + ['dump tree picked.json']
        steps += click(action)
        if lang == 'en':
            steps += click('Undo') + ['dump tree undone.json'] + click('Redo')
        steps += click(save) + ['wait 1600']
        folder = run(server, 'branches', steps, lang=lang, client=client, setup=setup, timeout=50)
        assert len(server.requests) == 1, 'Preview edits and retries must stay local'
        first = targets(folder, 'reply', 'Ai', 'AiPreview', 'AiBranchAll', 'AiBranchNone', 'AiBranchNext',
                        'AiInsert', 'AiNewSheet', 'AiAppendNote', 'AiDiscard')
        assert first['AiBranchAll']['text'] == all_text and first['AiBranchNone']['text'] == none_text
        assert all(c['w'] >= c['prefW'] for c in first.values() if c['kind'] == 'Button'), first
        assert all(first[f'AiBranch{i}']['isChecked'] == 'true' for i in range(4))
        assert first['AiBranch0']['text'] == '1. (+2) Check'
        assert first['AiBranch1']['text'] == '2. (+3) Check'
        assert first['AiBranch2']['text'].endswith('...'), first['AiBranch2']
        empty = targets(folder, 'empty', 'Ai', 'AiPreview')
        assert all(empty[f'AiBranch{i}']['isChecked'] == 'false' for i in range(4))
        assert targets(folder, 'all', 'Ai', 'AiBranchPrev', 'AiBranch4')['AiBranch4']['isChecked'] == 'true'
        picked = targets(folder, 'picked', 'Ai', 'AiPreview', 'AiBranchNext')
        assert picked['AiPreview']['value'] == BRANCH_DRAFT + '-edited'
        assert [picked[f'AiBranch{i}']['isChecked'] for i in range(4)] == ['false', 'true', 'false', 'false']
        if lang == 'en':
            undone = json.loads((folder / 'undone.json').read_text(encoding='utf-8'))['inputTargets']
            assert not any(c['name'] == 'Undo' and c['enabled'] for c in undone)
        assert len(list(folder.rglob('snapshots/*.xmind'))) == (0 if action == 'AiDiscard' else 1)
        with zipfile.ZipFile(next(folder.rglob('branches.xmind'))) as archive:
            sheets = json.loads(archive.read('content.json'))
        root = sheets[0]['rootTopic']
        assert len(sheets) == (2 if action == 'AiNewSheet' else 1)
        assert outline(root) == ('Root', [expected] if action == 'AiInsert' else [])
        if action == 'AiNewSheet':
            assert sheets[1]['title'] == 'Local plan' and outline(sheets[1]['rootTopic']) == expected
        if action == 'AiAppendNote':
            assert root['notes']['plain']['content'] == BRANCH_DRAFT + '-edited'


def tests(server):
    open_studio = ['clickid BtnAiBranch', 'wait 350', 'redraw full', 'dump tree studio.json']
    send = ['clickid AiSend', 'wait 1600', 'redraw full', 'dump tree reply.json']
    restore = ['clickid BtnSnapshots', 'wait 300', 'redraw full', 'clickid SnapshotRestore0', 'wait 300', 'redraw full']
    folder = run(server, 'openai', open_studio + ['dump pixels studio.zpx'] + send + [
        'dump pixels preview.zpx', 'clickid AiNewSheet', 'wait 300', 'redraw full', 'dump tree applied.json'] + restore + [
        'clickid DocumentCancel', 'wait 250', 'redraw full', 'dump tree cancelled.json'] + restore + [
        'clickid DocumentDiscard', 'wait 250', 'redraw full', 'dump tree restored.json'])
    assert len(server.requests) == 1, server.requests
    path, body = server.requests[0]
    assert path == '/v1/chat/completions' and body['model'] == 'offline-demo'
    assert [m['role'] for m in body['messages']] == ['system', 'user']
    assert body['messages'][1]['content'].startswith('- ') and '  > ' not in body['messages'][1]['content']
    assert 'Local plan' in (folder / 'applied.json').read_text(encoding='utf-8')
    assert 'Local plan' in (folder / 'cancelled.json').read_text(encoding='utf-8')
    assert 'Local plan' not in (folder / 'restored.json').read_text(encoding='utf-8')
    assert len(list(folder.rglob('snapshots/*.xmind'))) == 1
    branch_selection(server, open_studio, send)
    snapshot_failure(server, open_studio, send, damaged_index=False)
    snapshot_failure(server, open_studio, send, damaged_index=True)
    run(server, 'anthropic', open_studio + send + ['clickid AiDiscard'], 'anthropic')
    assert len(server.requests) == 1 and server.requests[0][0] == '/v1/messages'
    assert server.requests[0][1]['system'] and server.requests[0][1]['messages'][0]['role'] == 'user'
    run(server, 'invalid', open_studio + send + ['clickid AiInsert', 'redraw full', 'clickid AiDiscard'])
    folder = run(server, 'limited', open_studio + send + ['clickid AiCancel'])
    assert 'synthetic detail' not in (folder / 'reply.json').read_text(encoding='utf-8')
    assert len(server.requests) == 1, 'A failed generation must not automatically retry'
    run(server, 'changed-scope', open_studio + ['clickid AiIncludeNotes', 'wait 200', 'clickid AiSend',
        'wait 600', 'redraw full', 'clickid AiCancel'])
    assert not server.requests, 'Do not send a draft after the source options change without refilling'
    run(server, 'notes', open_studio + ['clickid AiIncludeNotes', 'clickid AiFill'] + send + ['clickid AiAppendNote'])
    assert len(server.requests) == 1 and '  > ' in server.requests[0][1]['messages'][-1]['content']
    run(server, 'slow', open_studio + ['clickid AiSend', 'wait 120', 'clickid AiCancel', 'wait 1800',
        'redraw full', 'clickid BtnZoomReset'])
    assert len(server.requests) == 1
    run(server, 'settings', ['wait 3600'] + open_studio + ['clickid AiSettings', 'wait 300', 'redraw full',
        'dump pixels settings.zpx', 'clickid AiTest', 'wait 1000', 'redraw full', 'dump tree test.json',
        'clickid AiSaveSettings'], legacy=True)
    assert len(server.requests) == 1 and server.requests[0][1]['messages'][-1]['content'] == 'ping'
    print('PASS: offline AI desktop integration')


if __name__ == '__main__':
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with ThreadingHTTPServer(('127.0.0.1', 0), MockModel) as httpd:
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            tests(httpd)
        finally:
            httpd.shutdown()
