import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from hpomenlight.core import (Settings, SysfsBackend, normalize_color,
                              sample_screen, scale_colors, smooth_colors)


class ColorTests(unittest.TestCase):
    def test_invalid_colors_never_reach_hardware(self):
        for value in ('#abcd', '1234567', 'xx0000', '../foo', '', 42):
            with self.subTest(value=value), self.assertRaises(ValueError):
                normalize_color(value)
        self.assertEqual(normalize_color('#aBc012'), '#ABC012')

    def test_brightness_scales_channels_and_black_is_off(self):
        self.assertEqual(scale_colors(['#FF8040'] * 4, 50), ['#804020'] * 4)
        self.assertEqual(scale_colors(['#FFFFFF'] * 4, 0), ['#000000'] * 4)
        with self.assertRaises(ValueError):
            scale_colors(['#FFFFFF'] * 4, 101)

    def test_screen_regions_follow_physical_left_center_right_wasd(self):
        image = Image.new('RGB', (90, 30), 'red')
        image.paste((0, 255, 0), (30, 0, 60, 30))
        image.paste((0, 0, 255), (60, 0, 90, 30))
        self.assertEqual(sample_screen(image), ['#FF0000', '#00FF00', '#0000FF', '#FF0000'])

    def test_smoothing_limits_sudden_flash(self):
        self.assertEqual(smooth_colors(['#000000'] * 4, ['#FFFFFF'] * 4, .2),
                         ['#333333'] * 4)


class BackendTests(unittest.TestCase):
    def test_frame_maps_logical_zones_to_firmware_order(self):
        with tempfile.TemporaryDirectory() as folder:
            node = Path(folder) / 'colors'
            node.write_text('FFFFFF FFFFFF FFFFFF FFFFFF\n')
            backend = SysfsBackend(node)
            backend.write(['#FF0000', '#00FF00', '#0000FF', '#FFFFFF'], [2, 0, 3, 1])
            self.assertEqual(node.read_text(), '00FF00 FFFFFF FF0000 0000FF\n')
            self.assertEqual(backend.read([2, 0, 3, 1]),
                             ['#FF0000', '#00FF00', '#0000FF', '#FFFFFF'])

    def test_bad_frame_cannot_partially_update_device(self):
        with tempfile.TemporaryDirectory() as folder:
            node = Path(folder) / 'colors'
            node.write_text('original')
            backend = SysfsBackend(node)
            for colors, mapping in [(['#000000'] * 3, [0, 1, 2, 3]),
                                    (['#000000'] * 4, [0, 0, 2, 3]),
                                    (['#000000'] * 3 + ['bad'], [0, 1, 2, 3])]:
                with self.assertRaises(ValueError):
                    backend.write(colors, mapping)
                self.assertEqual(node.read_text(), 'original')

    def test_missing_driver_is_not_silently_treated_as_success(self):
        with self.assertRaises(FileNotFoundError):
            SysfsBackend(Path('/nonexistent/hpomenlight/colors')).read([0, 1, 2, 3])


class SettingsTests(unittest.TestCase):
    def test_preset_and_mapping_survive_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'settings.json'
            settings = Settings(path)
            settings.colors = ['#123456'] * 4
            settings.mapping = [3, 2, 1, 0]
            settings.presets['Мой пресет'] = list(settings.colors)
            settings.save()
            restored = Settings(path)
            self.assertEqual(restored.colors, ['#123456'] * 4)
            self.assertEqual(restored.mapping, [3, 2, 1, 0])
            self.assertEqual(restored.presets['Мой пресет'], ['#123456'] * 4)

    def test_corrupt_settings_report_error_and_use_defaults(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'settings.json'
            path.write_text(json.dumps({'mapping': [0, 0, 0, 0]}))
            settings = Settings(path)
            self.assertEqual(settings.mapping, [0, 1, 2, 3])
            self.assertTrue(settings.error)


if __name__ == '__main__':
    unittest.main()
