"""Exercise offline rejection of incomplete Xvfb presentation receipts."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'qa'))
from verify_delivery import desktop_evidence, verify_linux_inputs


class LinuxInputs(unittest.TestCase):
    def test_external_and_nested_sdk(self):
        icons = 'packages/Zan.Gui/src/Zan/Gui/icons/tabler.json'
        files = {'toolchain/zanc.exe': 'compiler', icons: 'icons'}
        app = {'src/ZanMindApp.html': 'html', 'src/ZanMindApp.zan': 'source'}
        windows = {**app, 'sdk/' + icons: files[icons]}
        for sdk in ['D:/sdk', 'D:/app/build/sdk']:
            actual = {'D:/app/' + k: v for k, v in app.items()}
            actual.update({sdk + '/' + k: v for k, v in files.items()})
            meta = {'inputs': actual, 'sdk': {'root': sdk}}
            self.assertEqual(verify_linux_inputs(meta, windows, files), 2)
            for name in [*actual, 'D:/external/injected.zan']:
                with self.subTest(sdk=sdk, name=name), self.assertRaises(ValueError):
                    verify_linux_inputs({**meta, 'inputs': {**actual, name: 'different'}}, windows, files)
            with self.assertRaises(ValueError):
                verify_linux_inputs(meta, {**windows, 'sdk/' + icons: 'different'}, files)


class LinuxEvidence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.exe = hashlib.sha256(b'ELF fixture').hexdigest()
        self.report = dict(result='PASS', backend='default', failures=[], sha256=self.exe)
        for name in ('presentation', 'document'):
            folder = self.root / name
            folder.mkdir()
            events = [f'dump tree -> {stage}.json' for stage in ('initial', 'reset', 'in', 'out')]
            log = ''.join('redraw full\n' + event + '\n' for event in events)
            (folder / 'results.log').write_text(log + 'quit\nDONE pass=0 fail=0 command_errors=0\n')
            (folder / 'stderr.log').write_text('')
            (folder / 'frame-initial.png').write_bytes(b'sample')
            self.report[name] = dict(
                wait_for_present=True, present_verified=True, presents=events, exit=0, timeout=False,
                viewable_windows=['0x200001'], nonblank=True, driver_done=True, runtime_error=False,
                zoom_verified=True, zoom={'reset': '100%', 'in': '120%', 'out': '100%'},
                frames={'initial': hashlib.sha256(b'sample').hexdigest()}, frame_levels={'initial': 253})
        self.doc = self.root / 'document'
        (self.doc / '原始文档.xmind').write_bytes(b'original')
        checksum = hashlib.sha256(b'original').hexdigest()
        self.report['document'].update(loaded=True, in_recent=True, unchanged=True,
                                       before_sha256=checksum, after_sha256=checksum)
        self.write()

    def write(self):
        (self.root / 'report.json').write_text(json.dumps(self.report))

    def test_two_sessions(self):
        self.assertEqual(desktop_evidence(self.root, self.exe)['presents_per_session'], 4)

    def test_no_legacy_document_bypass(self):
        self.report['document']['wait_for_present'] = False
        self.write()
        with self.assertRaises(ValueError):
            desktop_evidence(self.root, self.exe)

    def test_raw_evidence(self):
        log = self.doc / 'results.log'
        for path, value in (
            (log, log.read_bytes().replace(b'redraw full', b'wait 400', 1)),
            (self.doc / 'stderr.log', b'fatal (runtime failure)'),
            (self.root / 'presentation/frame-initial.png', b'changed'),
            (self.doc / '原始文档.xmind', b'rewritten'),
        ):
            with self.subTest(path=path):
                old = path.read_bytes()
                try:
                    path.write_bytes(value)
                    with self.assertRaises(ValueError):
                        desktop_evidence(self.root, self.exe)
                finally:
                    path.write_bytes(old)


if __name__ == '__main__':
    unittest.main()
