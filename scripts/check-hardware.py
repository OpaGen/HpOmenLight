#!/usr/bin/env python3
"""Brief RGB roundtrip check. Always restore the colors read before the test."""
import json
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hpomenlight.core import SysfsBackend, sample_screen, scale_colors, smooth_colors

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--ambilight', action='store_true', help='Также проверить 10 кадров захвата экрана')
args = parser.parse_args()

backend = SysfsBackend()
mapping = [0, 1, 2, 3]
original = backend.read(mapping)
test = ['#FF0000', '#00FF00', '#0000FF', '#FFFFFF']
print('Исходные цвета:', ' '.join(original), flush=True)
try:
    backend.write(test, mapping)
    time.sleep(.3)
    actual = backend.read(mapping)
    print('После записи:', ' '.join(actual), flush=True)
    if actual != test:
        raise RuntimeError('Прочитанные цвета не совпали с отправленными')
    if args.ambilight:
        from PIL import ImageGrab
        previous = test
        for _ in range(10):
            previous = smooth_colors(previous, sample_screen(ImageGrab.grab()))
            frame = scale_colors(previous, 80)
            backend.write(frame, mapping)
            if backend.read(mapping) != frame:
                raise RuntimeError('Ошибка чтения кадра Ambilight')
            time.sleep(.1)
        print('Ambilight: 10 кадров записаны и подтверждены чтением.', flush=True)
finally:
    backend.write(original, mapping)
    restored = backend.read(mapping)
    if restored != original:
        raise RuntimeError('Не удалось подтвердить восстановление исходных цветов')
    print('Исходные цвета восстановлены.', flush=True)
print(json.dumps({'roundtrip': 'passed', 'restored': True}))
