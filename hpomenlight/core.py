"""Color processing and the narrow sysfs interface; no GUI or root required."""

import json
import math
import os
import re
import tempfile
from pathlib import Path

from PIL import ImageStat

DEVICE = Path('/sys/devices/platform/hpomen_light/colors')
ZONE_NAMES = ['Левая часть', 'Центр', 'Правая часть', 'WASD']
DEFAULT_COLORS = ['#A48BFF', '#58CDEB', '#ED8EB9', '#F1C66D']
PRESETS = {
    'Северное сияние': ['#9D80FF', '#4CCFBC', '#55A6EE', '#B4A0FF'],
    'Закат': ['#F19B52', '#ED6E83', '#AC7BDE', '#F4B45E'],
    'Океан': ['#4F8CEF', '#49BADB', '#4ED0B1', '#7ADFDb'],
    'Белый': ['#FFFFFF'] * 4,
    'OMEN': ['#ED5861', '#ED5861', '#ED5861', '#FFFFFF'],
    'Cyberpunk': ['#FCEE09', '#00E5FF', '#FF238C', '#FCEE09'],
    'FPS / WASD': ['#243149', '#243149', '#243149', '#39FF14'],
    'Новогодняя': ['#E63946', '#19B56B', '#FFD166', '#F1FAFF'],
    'Летняя': ['#FFCA28', '#00C9A7', '#00B8F0', '#FF6B6B'],
    'Осенняя': ['#D35400', '#E5A020', '#923B22', '#E9C46A'],
    'Весенняя': ['#89D66F', '#FF9AC1', '#B49BE8', '#FFF0A6'],
    'Уэнсдей': ['#32104F', '#7445A5', '#C7CBD9', '#E8EAF0'],
    'Космос': ['#32127A', '#6D28D9', '#2563EB', '#F472B6'],
    'Северный лёд': ['#8DE4FF', '#C9F4FF', '#4B88E8', '#F0FCFF'],
}


def normalize_color(value):
    if not isinstance(value, str) or not re.fullmatch(r'#?[0-9a-fA-F]{6}', value):
        raise ValueError('Цвет должен иметь формат #RRGGBB')
    return '#' + value.lstrip('#').upper()


def validate_colors(colors):
    if not isinstance(colors, (list, tuple)) or len(colors) != 4:
        raise ValueError('Необходимо ровно четыре цвета')
    return [normalize_color(c) for c in colors]


def validate_mapping(mapping):
    if (not isinstance(mapping, (list, tuple)) or len(mapping) != 4
            or any(type(n) is not int for n in mapping) or sorted(mapping) != [0, 1, 2, 3]):
        raise ValueError('Каждая зона драйвера 0–3 должна использоваться ровно один раз')
    return list(mapping)


def channels(color):
    color = normalize_color(color)
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def rgb_hex(rgb):
    return '#' + ''.join(f'{round(v):02X}' for v in rgb)


def scale_colors(colors, brightness):
    if (not isinstance(brightness, (int, float)) or not math.isfinite(brightness)
            or not 0 <= brightness <= 100):
        raise ValueError('Яркость должна быть от 0 до 100%')
    return [rgb_hex([v * brightness / 100 for v in channels(c)])
            for c in validate_colors(colors)]


def smooth_colors(previous, target, alpha=.25):
    if not 0 < alpha <= 1:
        raise ValueError('Коэффициент сглаживания должен быть от 0 до 1')
    return [rgb_hex([a + (b - a) * alpha for a, b in zip(channels(old), channels(new))])
            for old, new in zip(validate_colors(previous), validate_colors(target))]


def sample_screen(image):
    """Average three vertical screen regions; WASD follows the left region."""
    image = image.convert('RGB')
    width, height = image.size
    if width < 3 or height < 1:
        raise ValueError('Изображение слишком маленькое')
    colors = []
    for i in range(3):
        region = image.crop((width * i // 3, 0, width * (i + 1) // 3, height))
        region.thumbnail((96, 54))
        colors.append(rgb_hex(ImageStat.Stat(region).mean))
    return colors + [colors[0]]


class SysfsBackend:
    def __init__(self, path=DEVICE):
        self.path = Path(path)

    def read(self, mapping):
        mapping = validate_mapping(mapping)
        firmware = validate_colors(self.path.read_text().split())
        return [firmware[index] for index in mapping]

    def write(self, colors, mapping):
        colors, mapping = validate_colors(colors), validate_mapping(mapping)
        firmware = [''] * 4
        for logical, physical in enumerate(mapping):
            firmware[physical] = colors[logical][1:]
        # A single write makes the entire frame atomic in the kernel module.
        with self.path.open('w') as node:
            node.write(' '.join(firmware) + '\n')


class Settings:
    def __init__(self, path=None):
        self.path = Path(path) if path else Path(os.environ.get('XDG_CONFIG_HOME',
                              str(Path.home() / '.config'))) / 'hpomenlight/settings.json'
        self.colors = list(DEFAULT_COLORS)
        self.mapping = [0, 1, 2, 3]
        self.brightness = 80
        self.presets = {}
        self.mode = 'static'
        self.effect = 'snake'
        self.language = 'ru'
        self.error = None
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text())
            colors = validate_colors(data.get('colors', self.colors))
            mapping = validate_mapping(data.get('mapping', self.mapping))
            brightness = data.get('brightness', self.brightness)
            scale_colors(colors, brightness)
            presets = data.get('presets', {})
            if not isinstance(presets, dict) or any(
                    not isinstance(name, str) or not name.strip() or len(name) > 60
                    for name in presets):
                raise ValueError('Некорректные имена пресетов')
            presets = {name: validate_colors(values) for name, values in presets.items()}
            mode = data.get('mode', 'static')
            effect = data.get('effect', 'snake')
            language = data.get('language', 'ru')
            if language not in ('ru', 'en'):
                raise ValueError('Unknown language')
            if mode not in ('static', 'ambient', 'effect') or effect not in ('snake', 'matrix', 'wave', 'pulse'):
                raise ValueError('Неизвестный режим подсветки')
            self.colors, self.mapping = colors, mapping
            self.brightness, self.presets = brightness, presets
            self.mode, self.effect = mode, effect
            self.language = language
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            self.error = f'Настройки не загружены: {exc}'

    def save(self):
        data = {'colors': validate_colors(self.colors), 'mapping': validate_mapping(self.mapping),
                'brightness': self.brightness, 'presets': self.presets,
                'mode': self.mode, 'effect': self.effect, 'language': self.language}
        scale_colors(self.colors, self.brightness)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix='.settings-', dir=self.path.parent)
        try:
            with os.fdopen(fd, 'w') as stream:
                json.dump(data, stream, ensure_ascii=False, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, self.path)
        finally:
            if os.path.exists(name):
                os.unlink(name)
