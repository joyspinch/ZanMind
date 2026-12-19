"""Deterministic XMind fixtures shared by Windows and Linux canvas tests."""
from io import BytesIO
import json
import zipfile


def fixture(branch=False, offset=False):
    if branch:
        wall = dict(id='wall', title='Wall', position=dict(x=-41, y=52.3))
        root = dict(id='root', title='Root', structureClass='org.xmind.ui.org-chart.down',
                    children=dict(attached=[dict(id='child', title='Child')], detached=[wall]))
        return document(dict(id='sheet', title='Branch', rootTopic=root))
    positions = [(200, 250), (800, 250), (282, 250), (200, 285.32), (200, 214.68),
                 (718, 250), (800, 285.32), (800, 214.68)]
    if offset:
        positions[4] = (164, 214.68)
        positions[7] = (836, 214.68)
        positions.extend([(118, 250), (882, 250)])
    children = [dict(id=f'n{i}', title=('Start', 'End')[i] if i < 2 else 'Wall', position=dict(x=x, y=y))
                for i, (x, y) in enumerate(positions)]
    link = dict(id='line', end1Id='n0', end2Id='n1', title='Around')
    root = dict(id='root', title='Root', children=dict(detached=children))
    return document(dict(id='sheet', title='Ports', rootTopic=root, relationships=[link]))


def document(sheet):
    stream = BytesIO()
    with zipfile.ZipFile(stream, 'w') as archive:
        entry = zipfile.ZipInfo('content.json')
        entry.create_system = 0  # Use the same ZIP producer field on Windows and Linux.
        archive.writestr(entry, json.dumps([sheet]))
    return stream.getvalue()
