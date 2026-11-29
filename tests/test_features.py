import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gi.repository import Gio

from hpomenlight.desktop import Autostart
from hpomenlight.effects import effect_frame
from hpomenlight.core import Settings, validate_colors
from hpomenlight.i18n import translate


class EffectTests(unittest.TestCase):
    def test_language_and_dynamic_status_translate_both_directions(self):
        self.assertEqual(translate('Исходные цвета', 'en'), 'Original colors')
        self.assertEqual(translate('Эффект · Змейка', 'en'), 'Effect · Snake')
        self.assertEqual(translate('Effect · Snake', 'ru'), 'Эффект · Змейка')
        self.assertEqual(translate('#FF0000', 'en'), '#FF0000')

    def test_language_setting_survives_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'settings.json'
            settings = Settings(path)
            settings.language = 'en'
            settings.save()
            self.assertEqual(Settings(path).language, 'en')

    def test_snake_head_moves_between_zones_and_repeats(self):
        self.assertEqual(effect_frame('snake', 0)[0], '#39FF14')
        self.assertEqual(effect_frame('snake', .5)[1], '#39FF14')
        self.assertEqual(effect_frame('snake', 2), effect_frame('snake', 0))
        self.assertNotEqual(effect_frame('snake', .5), effect_frame('snake', 0))

    def test_all_effects_produce_valid_frames_and_animate(self):
        for name in ('snake', 'matrix', 'wave', 'pulse'):
            with self.subTest(name=name):
                frame = effect_frame(name, 0)
                self.assertEqual(validate_colors(frame), frame)
                self.assertNotEqual(effect_frame(name, .5), frame)
        with self.assertRaises(ValueError):
            effect_frame('unknown', 0)

    def test_saved_effect_survives_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'settings.json'
            settings = Settings(path)
            settings.mode = 'effect'
            settings.effect = 'snake'
            settings.save()
            loaded = Settings(path)
            self.assertEqual((loaded.mode, loaded.effect), ('effect', 'snake'))


class AutostartTests(unittest.TestCase):
    def test_toggle_creates_only_our_entry_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'XDG_CONFIG_HOME': folder}):
            launcher = Path(folder) / 'project' / 'run.sh'
            launcher.parent.mkdir()
            launcher.write_text('#!/bin/sh\nexit 0\n')
            launcher.chmod(0o755)
            other = Path(folder) / 'autostart/other.desktop'
            other.parent.mkdir()
            other.write_text('keep')
            auto = Autostart(launcher)
            self.assertFalse(auto.enabled)
            auto.set_enabled(True)
            self.assertTrue(auto.enabled)
            app = Gio.DesktopAppInfo.new_from_filename(str(auto.path))
            self.assertIsNotNone(app)
            self.assertIn('--autostart', app.get_commandline())
            auto.set_enabled(False)
            auto.set_enabled(False)
            self.assertFalse(auto.enabled)
            self.assertEqual(other.read_text(), 'keep')

    def test_desktop_launch_handles_spaces_quotes_and_percent(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder) / 'Тест " % $ \\ folder'
            project.mkdir()
            result = project / 'result.txt'
            launcher = project / 'run.sh'
            launcher.write_text('#!/usr/bin/python3\nimport pathlib,sys\n'
                                'pathlib.Path(__file__).with_name("result.txt").write_text(sys.argv[1])\n')
            launcher.chmod(0o755)
            with patch.dict(os.environ, {'XDG_CONFIG_HOME': folder}):
                auto = Autostart(launcher)
                auto.set_enabled(True)
                app = Gio.DesktopAppInfo.new_from_filename(str(auto.path))
                self.assertIsNotNone(app)
                app.launch([], None)
                import time
                deadline = time.monotonic() + 2
                while not result.exists() and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertEqual(result.read_text(), '--autostart')
