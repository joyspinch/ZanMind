"""Two real ZanMind windows sharing only a disposable settings directory."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from test_ai import EXE, OUTPUT
from test_workflows import click, targets


def main():
    if not __debug__:
        raise RuntimeError('Run with Python assertions enabled')
    OUTPUT.mkdir(parents=True, exist_ok=True)
    profile = Path(tempfile.mkdtemp(prefix='preferences-gui-', dir=OUTPUT))
    print('Running', profile, flush=True)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('ZANMIND_', 'ZAN_UI_'))}
    for key in ('LOCALAPPDATA', 'HOME', 'XDG_CONFIG_HOME', 'XDG_STATE_HOME'):
        env[key] = str(profile)
    config = profile / 'ZanMind/settings.json'
    config.parent.mkdir()
    original = dict(language='en', aiProtocol='openai', aiModel='local', aiBaseUrl='http://127.0.0.1:1/v1',
                    extension={'preserve': True}, recentFiles=['older.xmind'])
    config.write_text(json.dumps(original), encoding='utf-8')
    procs = []

    def launch(name, steps):
        folder = profile / name
        folder.mkdir()
        script = folder / 'steps.txt'
        script.write_text('\n'.join(['wait 1750', 'redraw full', *steps, 'quit', '']), encoding='utf-8')
        with (folder / 'diagnostics.log').open('wb') as output:
            p = subprocess.Popen([str(EXE)], env=dict(env, ZAN_UI_SCRIPT=str(script), ZAN_UI_OUT=str(folder)),
                                 cwd=ROOT, stdout=output, stderr=subprocess.STDOUT)
        procs.append(p)
        return p, folder

    def check(p, folder):
        assert p.wait(timeout=35) == 0
        log = (folder / 'results.log').read_text(encoding='utf-8')
        assert 'fail=0 command_errors=0' in log, log
        errors = (folder / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
        assert 'guard (' not in errors and 'Unhandled exception' not in errors

    def read():
        raw = config.read_text(encoding='utf-8')
        assert 'session-test' not in raw and 'aiApiKey' not in raw
        return json.loads(raw)

    try:
        a, first = launch('first', ['dump tree ready.json', 'wait 10000'] + click('BtnLang', 'BtnAiBranch',
            'AiSettings', 'AiModel') + ['type stale'] + click('AiSaveSettings') + ['dump tree conflict.json'])
        deadline = time.monotonic() + 15
        while not (first / 'ready.json').exists():
            if time.monotonic() > deadline or a.poll() is not None:
                raise RuntimeError('First process did not initialize')
            time.sleep(.1)
        b, second = launch('second', click('Recent', 'RecentClear', 'BtnAiBranch', 'AiSettings', 'AiModel') +
            ['type updated'] + click('AiKey') + ['type session-test'] + click('AiSaveSettings') + ['dump tree saved.json'])
        check(b, second)
        saved = read()
        assert saved['language'] == 'en' and 'updated' in saved['aiModel'] and saved['recentFiles'] == []
        assert saved['extension'] == original['extension']
        assert 'AiSaveSettings' not in targets(second, 'saved', 'Ai')
        check(a, first)
        final = read()
        assert final['language'] != 'en' and final == dict(saved, language=final['language'])
        current = targets(first, 'conflict', 'Ai', 'AiSaveSettings', 'AiModel')
        assert 'stale' in current['AiModel']['value']
        print('PASS two settings sessions, history clear, language merge, stale provider rejection and key isolation')
    finally:
        for p in procs:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=10)


if __name__ == '__main__':
    main()
