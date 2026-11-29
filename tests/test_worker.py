import tempfile
import time
import threading
import unittest
from pathlib import Path

from gi.repository import GLib

from hpomenlight.core import SysfsBackend
from hpomenlight.gui import Worker


class WorkerTests(unittest.TestCase):
    def test_slow_read_cannot_override_newer_edit(self):
        entered, release = threading.Event(), threading.Event()

        class SlowBackend(SysfsBackend):
            def read(self, mapping):
                result = super().read(mapping)
                entered.set()
                release.wait(timeout=3)
                return result

        with tempfile.TemporaryDirectory() as folder:
            node = Path(folder) / 'colors'
            node.write_text('112233 445566 778899 AABBCC\n')
            events = []
            worker = Worker(lambda kind, value: events.append((kind, value)),
                            backend=SlowBackend(node))
            try:
                worker.submit(('read', None))
                self.assertTrue(entered.wait(timeout=2))
                worker.invalidate()
                worker.submit(('frame', (['#FF0000'] * 4, 100, [0, 1, 2, 3])))
                release.set()
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline and not events:
                    while GLib.MainContext.default().iteration(False):
                        pass
                    time.sleep(.005)
                self.assertFalse(any(kind == 'read' for kind, _ in events), events)
                self.assertEqual(node.read_text(), 'FF0000 FF0000 FF0000 FF0000\n')
            finally:
                release.set()
                worker.stop_event.set()
                worker.join(timeout=2)

    def run_worker(self, backend, commands):
        events = []
        worker = Worker(lambda kind, value: events.append((kind, value)), backend=backend)
        try:
            for command, expected in commands:
                events.clear()
                worker.submit(command)
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline:
                    while GLib.MainContext.default().iteration(False):
                        pass
                    if any(kind == expected for kind, _ in events):
                        break
                    time.sleep(.005)
                self.assertTrue(any(kind == expected for kind, _ in events), events)
        finally:
            worker.stop_event.set()
            worker.join(timeout=2)
        return events

    def test_read_frame_restore_preserves_original_colors(self):
        with tempfile.TemporaryDirectory() as folder:
            node = Path(folder) / 'colors'
            original = '112233 445566 778899 AABBCC\n'
            node.write_text(original)
            events = self.run_worker(SysfsBackend(node), [
                (('read', None), 'read'),
                (('frame', (['#FF0000'] * 4, 50, [0, 1, 2, 3])), 'status'),
                (('restore', None), 'read'),
            ])
            self.assertEqual(node.read_text(), original)
            self.assertIn(('read', ['#112233', '#445566', '#778899', '#AABBCC']), events)

    def test_read_does_not_write_to_node(self):
        with tempfile.TemporaryDirectory() as folder:
            node = Path(folder) / 'colors'
            original = 'abcdef 010203 040506 070809\n'
            node.write_text(original)
            self.run_worker(SysfsBackend(node), [(('read', None), 'read')])
            self.assertEqual(node.read_text(), original)

    def test_failed_write_reports_error_instead_of_success(self):
        events = self.run_worker(SysfsBackend('/nonexistent/keyboard/colors'), [
            (('frame', (['#FF0000'] * 4, 100, [0, 1, 2, 3])), 'error'),
        ])
        self.assertFalse(any(kind == 'status' for kind, _ in events))

    def test_first_write_captures_original_even_without_initial_read(self):
        with tempfile.TemporaryDirectory() as folder:
            node = Path(folder) / 'colors'
            original = '112233 445566 778899 AABBCC\n'
            node.write_text(original)
            self.run_worker(SysfsBackend(node), [
                (('frame', (['#FF0000'] * 4, 100, [0, 1, 2, 3])), 'status'),
                (('restore', None), 'read'),
            ])
            self.assertEqual(node.read_text(), original)


if __name__ == '__main__':
    unittest.main()
