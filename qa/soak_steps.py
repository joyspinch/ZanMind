"""Expected modal interactions and UI states shared by capture and offline verification."""
import json


def document_content():
    tasks = [{'id': f't{i}', 'title': f'Soak task {i:02d}', 'labels': [f'Tag-{i}'],
              'markers': [{'markerId': 'task-0'}]} for i in range(17)]
    root = {'id': 'root', 'title': 'Desktop soak', 'children': {'attached': tasks}}
    return json.dumps([{'id': 'sheet', 'title': 'Soak', 'rootTopic': root}]).encode('utf-8')


def click(*buttons):
    for name in buttons:
        yield 'clickid ' + name
        yield 'wait 350'
        yield 'redraw full'


# Each dump checks the state reached, not just successful dispatch of a click.
STAGES = [
    ('board', ('BtnBoard', 'Board1Next'), ('Board1Item4Locate', 'BoardClose')),
    ('filter', ('BoardClose', 'BtnFilter'), ('FilterJump0', 'FilterClear')),
    ('palette', ('FilterClear', 'BtnCmd'), ('PaletteItem0', 'PaletteClose')),
    ('ai', ('PaletteClose', 'BtnAiBranch'), ('AiSource', 'AiInstruction', 'AiCancel')),
    ('zoom', ('AiCancel', 'BtnZoomIn'), ('BtnZoomReset',)),
    ('end', ('BtnZoomOut',), ('BtnZoomReset', 'BtnBoard')),
]


def steps(total, idle_seconds=0, warmup=0, rest_seconds=0):
    yield 'wait 1000'
    yield 'redraw full'
    yield 'wait 250'
    yield 'wait 2600'
    yield from click('BtnZoomReset')
    for cycle in range(1, total + 1):
        if cycle > warmup and rest_seconds:
            yield f'wait {rest_seconds * 1000}'
        for stage, actions, _ in STAGES:
            yield from click(*actions)
            yield f'dump tree {cycle}-{stage}.json'
        yield 'wait 500'
    if idle_seconds:
        yield 'dump tree idle-start.json'
        yield f'wait {idle_seconds * 1000}'
        yield 'dump tree idle-end.json'
        yield 'wait 500'
    yield 'quit'


def verify_cycle(folder, cycle, reader=None):
    for stage, _, required in STAGES:
        path = folder / f'{cycle}-{stage}.json'
        tree = reader(path) if reader else json.loads(path.read_text(encoding='utf-8'))
        targets = {c['name']: c for c in tree['inputTargets'] if c['visible'] and c['enabled']}
        for name in required:
            if name not in targets:
                raise RuntimeError(f'{path.name}: missing or inactive {name}')
        if stage == 'ai' and targets['AiSource']['value'].splitlines() != [
                '- Desktop soak', *(f'  - Soak task {i:02d}' for i in range(17))]:
            raise RuntimeError(f'{path.name}: unexpected document outline')
        if stage in ('zoom', 'end'):
            expected = '120%' if stage == 'zoom' else '100%'
            if targets['BtnZoomReset']['text'] != expected:
                raise RuntimeError(f'{path.name}: expected {expected}')
