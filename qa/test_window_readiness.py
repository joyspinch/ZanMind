"""Simulated startup timing. No real application or windows are opened."""
import ctypes
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import test_layout


@unittest.skipUnless(sys.platform == 'win32', 'Uses Windows ctypes signatures')
class WindowReadiness(unittest.TestCase):
    pid = 1234

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.clock = 0
        self.visible_at = 1.2
        self.returncode = None
        self.size = None
        self.error = 0
        self.actual_width = 1440

    def poll(self):
        return self.returncode

    def monotonic(self):
        return self.clock

    def sleep(self, seconds):
        self.clock += seconds

    def EnumWindows(self, visit, param):
        if self.error:
            ctypes.set_last_error(self.error)
            return 0
        if self.clock < .5:
            return 0
        visit(10, param)
        if self.clock >= self.visible_at:
            visit(11, param)
        return 1

    def GetWindowThreadProcessId(self, hwnd, owner):
        owner._obj.value = self.pid if hwnd == 11 else self.pid + 1
        return 1

    def IsWindowVisible(self, hwnd):
        return True

    def GetDpiForWindow(self, hwnd):
        return 144

    def SetWindowPos(self, hwnd, after, x, y, width, height, flags):
        self.size = hwnd, width, height
        return 1

    def GetWindowRect(self, hwnd, bounds):
        bounds._obj.right = self.actual_width
        bounds._obj.bottom = 900
        return 1

    def exercise(self):
        with patch.object(test_layout, 'time', self), patch.object(ctypes, 'WinDLL', return_value=self):
            ctypes.set_last_error(122)
            test_layout.narrow(self, self.folder, 2)

    def test_delayed_start_and_empty_desktop(self):
        self.exercise()
        record = json.loads((self.folder / 'window.json').read_bytes())
        self.assertEqual(self.size, (11, 1440, 900))
        self.assertGreater(record['empty_polls'], 0)
        self.assertGreaterEqual(record['elapsed'], self.visible_at)
        self.assertTrue(record['resized'])

    def test_other_process_never_resized(self):
        self.visible_at = 3
        with self.assertRaisesRegex(AssertionError, 'deadline'):
            self.exercise()
        self.assertIsNone(self.size)

    def test_early_exit(self):
        self.returncode = 1
        with self.assertRaisesRegex(AssertionError, 'exited'):
            self.exercise()
        self.assertEqual(self.clock, 0)

    def test_missed_redraw(self):
        (self.folder / 'results.log').write_text('wait 1000\nredraw full\n')
        with self.assertRaisesRegex(AssertionError, 'redraw'):
            self.exercise()
        self.assertIsNone(self.size)

    def test_real_api_error(self):
        self.error = 5
        with self.assertRaises(OSError) as raised:
            self.exercise()
        self.assertEqual(raised.exception.winerror, self.error)

    def test_wrong_dimensions(self):
        self.actual_width = 1441
        with self.assertRaisesRegex(AssertionError, 'size'):
            self.exercise()


if __name__ == '__main__':
    unittest.main()
