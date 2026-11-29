"""Deterministic FourZone animation frames. Time is monotonic seconds."""
import colorsys
import math

from .core import rgb_hex, scale_colors

EFFECTS = {
    'snake': ('Змейка', 'Зелёный след бежит по четырём зонам'),
    'matrix': ('Матрица', 'Поток зелёного света'),
    'wave': ('RGB-волна', 'Плавная радуга'),
    'pulse': ('Неоновый пульс', 'Дыхание киберпанка'),
}


def effect_frame(name, elapsed):
    if name == 'snake':
        head = int(elapsed / .5) % 4
        levels = [100, 7, 2, 28]
        return [scale_colors(['#39FF14'] * 4, levels[(zone - head) % 4])[0]
                for zone in range(4)]
    if name == 'matrix':
        return [rgb_hex((8 * level, 255 * level, 35 * level)) for level in
                [.08 + .92 * max(0, math.sin(elapsed * 2.8 - zone * 1.5)) ** 3
                 for zone in range(4)]]
    if name == 'wave':
        return [rgb_hex([255 * channel for channel in
                         colorsys.hsv_to_rgb((elapsed / 7 + zone / 4) % 1, 1, 1)])
                for zone in range(4)]
    if name == 'pulse':
        level = 25 + 75 * (.5 - .5 * math.cos(elapsed * math.pi))
        return scale_colors(['#A855FF', '#00E5FF', '#FF238C', '#FF238C'], level)
    raise ValueError(f'Неизвестный эффект: {name}')
