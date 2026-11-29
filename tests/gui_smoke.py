"""Run with a graphical session: python3 -m unittest tests/gui_smoke.py -v.

Uses an offscreen GTK window and a temporary file in place of sysfs. No physical
keyboard writes. Tests operate the same widgets and callbacks as the user.
"""
import os
import tempfile
import time
import unittest
from pathlib import Path

from gi.repository import GLib
from hpomenlight.core import SysfsBackend
from hpomenlight.gui import Gtk, LightingWindow, Worker


class GuiTests(unittest.TestCase):
    def setUp(self):
        initialized, _ = Gtk.init_check([])
        if not initialized:
            self.skipTest('Нужен графический сеанс')
        self.folder = tempfile.TemporaryDirectory()
        self.previous_config = os.environ.get('XDG_CONFIG_HOME')
        os.environ['XDG_CONFIG_HOME'] = self.folder.name
        self.node = Path(self.folder.name) / 'colors'
        self.node.write_text('112233 445566 778899 AABBCC\n')
        self.app = LightingWindow(preview=True)
        self.app.worker = Worker(self.app.on_worker, backend=SysfsBackend(self.node))
        self.app.reconnect(None)
        self.wait_for(lambda: 'цвета прочитаны' in self.app.status.get_text())

    def wait_for(self, condition, timeout=3):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for _ in range(5):
                if not GLib.MainContext.default().iteration(False):
                    break
            if condition():
                return
            time.sleep(.005)
        self.fail('Не дождались результата: ' + self.app.status.get_text())

    def drain(self, seconds=.3):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            for _ in range(5):
                if not GLib.MainContext.default().iteration(False):
                    break
            time.sleep(.005)

    def tearDown(self):
        if hasattr(self, 'app'):
            self.app.window.destroy()
            self.drain(.02)
        if hasattr(self, 'folder'):
            self.folder.cleanup()
        if hasattr(self, 'previous_config'):
            if self.previous_config is None:
                os.environ.pop('XDG_CONFIG_HOME', None)
            else:
                os.environ['XDG_CONFIG_HOME'] = self.previous_config

    def test_read_does_not_rewrite_or_scale_current_colors(self):
        self.drain()
        self.assertEqual(self.node.read_text(), '112233 445566 778899 AABBCC\n')
        self.assertEqual(self.app.brightness.get_value(), 100)

    def test_selecting_wasd_and_entering_color_updates_only_that_zone(self):
        key = next(key for key, _ in self.app.keys if key.get_label() == 'W')
        key.clicked()
        self.assertEqual(self.app.zone_title.get_text(), 'WASD')
        self.app.hex_entry.set_text('#ff0080')
        self.app.hex_entry.emit('activate')
        self.wait_for(lambda: self.node.read_text() == '112233 445566 778899 FF0080\n')

    def test_read_cancels_timer_after_switching_modes(self):
        self.app.set_color('#FF0000')
        self.app.ambient.set_active(True)
        self.app.reconnect(None)
        self.wait_for(lambda: 'цвета прочитаны' in self.app.status.get_text())
        stamp = self.node.stat().st_mtime_ns
        self.drain()
        self.assertEqual(self.node.stat().st_mtime_ns, stamp,
                         'После «Прочитать» выполнилась отложенная запись')

    def test_preset_and_brightness_are_applied_together(self):
        self.app.use_preset(['#FF0000', '#00FF00', '#0000FF', '#FFFFFF'])
        self.app.brightness.set_value(50)
        self.wait_for(lambda: self.node.read_text() == '800000 008000 000080 808080\n')

    def test_ambient_captures_screen_and_stops_on_disable(self):
        self.app.ambient.set_active(True)
        self.wait_for(lambda: 'синхронизация с экраном' in self.app.status.get_text())
        self.assertEqual(len(self.node.read_text().split()), 4)
        self.app.ambient.set_active(False)
        self.wait_for(lambda: self.node.read_text() == '112233 445566 778899 AABBCC\n')
        stamp = self.node.stat().st_mtime_ns
        self.drain()
        self.assertEqual(self.node.stat().st_mtime_ns, stamp)

    def test_effect_animates_and_static_preset_stops_it(self):
        self.app.effect_buttons['snake'].clicked()
        self.wait_for(lambda: 'Змейка' in self.app.status.get_text())
        initial = self.node.read_text()
        self.drain(.6)
        self.assertNotEqual(self.node.read_text(), initial)
        self.app.use_preset(['#FF0000'] * 4)
        self.wait_for(lambda: self.node.read_text() == 'FF0000 FF0000 FF0000 FF0000\n')
        stamp = self.node.stat().st_mtime_ns
        self.drain()
        self.assertEqual(self.node.stat().st_mtime_ns, stamp)

    def test_autostart_checkbox_can_enable_and_disable(self):
        self.app.autostart_button.set_active(True)
        self.assertTrue(self.app.autostart.enabled)
        self.app.autostart_button.set_active(False)
        self.assertFalse(self.app.autostart.enabled)

    def test_startup_restores_saved_effect_and_brightness(self):
        self.app.settings.mode = 'effect'
        self.app.settings.effect = 'snake'
        self.app.settings.brightness = 50
        self.app.worker.submit(('startup', None))
        self.wait_for(lambda: 'Змейка' in self.app.status.get_text())
        self.assertEqual(self.app.active_effect, 'snake')
        self.assertEqual(self.app.settings.brightness, 50)
        values = bytes.fromhex(''.join(self.node.read_text().split()))
        self.assertLessEqual(max(values), 128)

    def test_restore_persists_static_mode_for_next_autostart(self):
        self.app.choose_effect('snake')
        self.wait_for(lambda: 'Змейка' in self.app.status.get_text())
        self.app.restore(None)
        # Effect frames do not change settings.colors, so checking those can
        # succeed before the asynchronous restore has even reached the worker.
        self.wait_for(lambda: self.app.status.get_text() == 'Цвета применены к клавиатуре'
                      and self.node.read_text() == '112233 445566 778899 AABBCC\n')
        from hpomenlight.core import Settings
        loaded = Settings()
        self.assertEqual(loaded.mode, 'static')
        self.assertEqual(loaded.colors, ['#112233', '#445566', '#778899', '#AABBCC'])

    def test_language_switch_updates_window_without_writing_keyboard(self):
        before = self.node.stat().st_mtime_ns
        self.app.language_combo.set_active_id('en')
        self.assertEqual(self.app.zone_title.get_text(), 'Left zone')
        self.assertEqual(self.app.zone_buttons[2].get_label(), 'Right zone')
        self.assertEqual(self.app.autostart_button.get_label(), 'Launch at login')
        self.app.language_combo.set_active_id('ru')
        self.assertEqual(self.app.zone_title.get_text(), 'Левая часть')
        self.assertEqual(self.node.stat().st_mtime_ns, before)


if __name__ == '__main__':
    unittest.main()
