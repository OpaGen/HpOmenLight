"""Native GTK window and a single background hardware/capture worker."""

import argparse
import fcntl
import os
import queue
import threading
import time
from pathlib import Path

import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, GLib, Gtk
from PIL import ImageGrab

from . import AUTHOR, TELEGRAM_URL, __version__
from .desktop import Autostart
from .effects import EFFECTS, effect_frame
from .i18n import translate, translate_tree

from .core import (DEVICE, PRESETS, ZONE_NAMES, Settings, SysfsBackend,
                   normalize_color, sample_screen, scale_colors, smooth_colors)

CSS = b'''
window { background: #101114; color: #eceef4; }
label { color: #eceef4; }
.muted { color: #949bac; font-size: 12px; }
.heading { font-size: 28px; font-weight: bold; }
.brand { font-size: 20px; font-weight: bold; }
.panel { background: #1b1d24; border: 1px solid #343741; border-radius: 12px; padding: 20px; }
.keyboard { background: #15171c; border: 1px solid #363a45; border-radius: 10px; padding: 15px; }
button { background: #24262f; color: #e0dfe9; border: 1px solid #3b3f4b; border-radius: 7px; box-shadow: none; text-shadow: none; padding: 9px 13px; }
button:hover { background: #34313f; border-color: #b4a3ff; }
button:checked { background: #3b3156; border-color: #b4a3ff; }
button.key { min-width: 22px; min-height: 26px; padding: 5px 3px; font-size: 10px; }
button.function { min-height: 16px; font-size: 9px; }
entry { background: #14161b; color: #efedf7; border: 1px solid #484353; padding: 8px; }
scale highlight { background: #b4a3ff; }
scale trough { background: #353640; }
checkbutton { color: #d8dbe5; }
dialog { background: #1b1d24; }
'''

ROWS = [
    [('Esc', 1), *[(f'F{i}', 1) for i in range(1, 13)], ('Del', 1)],
    [(x, 1) for x in ['~', '1', '2', '3', '4', '5', '6', '7', '8', '9', '0', '−', '=']] + [('⌫', 1.6)],
    [('Tab', 1.5)] + [(x, 1) for x in ['Q', 'W', 'E', 'R', 'T', 'Y', 'U', 'I', 'O', 'P', '[', ']']] + [('\\', 1)],
    [('Caps', 1.8)] + [(x, 1) for x in ['A', 'S', 'D', 'F', 'G', 'H', 'J', 'K', 'L', ';', "'"]] + [('Enter', 1.8)],
    [('Shift', 2.2)] + [(x, 1) for x in ['Z', 'X', 'C', 'V', 'B', 'N', 'M', ',', '.', '/']] + [('Shift', 1.5), ('↑', 1)],
    [('Ctrl', 1), ('Fn', 1), ('⊞', 1), ('Alt', 1), ('Пробел', 5.5), ('Alt', 1), ('Ctrl', 1), ('←', 1), ('↓', 1), ('→', 1)],
]


def label(text, css=None):
    widget = Gtk.Label(label=text, xalign=0)
    if css:
        widget.get_style_context().add_class(css)
    return widget


class Worker(threading.Thread):
    """Only this thread performs WMI I/O; frames are coalesced in a size-one queue."""
    def __init__(self, callback, demo=False, backend=None):
        super().__init__(daemon=True)
        self.callback, self.demo = callback, demo
        self.backend = backend if backend is not None else SysfsBackend()
        self.commands = queue.Queue(maxsize=1)
        self.stop_event = threading.Event()
        self.generation = 0
        self.generation_lock = threading.Lock()
        self.preview_pending = False
        self.last_status = None
        self.original = None
        self.start()

    def invalidate(self):
        """Invalidate old work immediately, including during the edit debounce."""
        with self.generation_lock:
            self.generation += 1
            try:
                self.commands.get_nowait()
            except queue.Empty:
                pass
            return self.generation

    def submit(self, command):
        generation = self.invalidate()
        self.commands.put_nowait((generation, command))

    def report(self, kind, value, generation):
        preview = kind in ('effect', 'ambient')
        if preview:
            if self.preview_pending:
                return
            self.preview_pending = True
        if kind == 'status':
            status = (generation, value)
            if status == self.last_status:
                return
            self.last_status = status
        def deliver():
            try:
                if generation == self.generation and not self.stop_event.is_set():
                    self.callback(kind, value)
            finally:
                if preview:
                    self.preview_pending = False
            return False
        GLib.idle_add(deliver)

    def write_frame(self, frame, mapping, generation):
        if self.stop_event.is_set() or generation != self.generation:
            return
        if not self.demo:
            # The initial read may have been superseded by an immediate edit.
            # Always preserve the real startup state before the first write.
            if self.original is None:
                self.original = self.backend.read([0, 1, 2, 3])
            if self.stop_event.is_set() or generation != self.generation:
                return
            self.backend.write(frame, mapping)

    def run(self):
        ambient = None
        animation_kind = 'ambient'
        started = 0
        previous = None
        last_written = None
        while not self.stop_event.is_set():
            try:
                command = self.commands.get(timeout=.1 if ambient else .5)
            except queue.Empty:
                command = None
            try:
                if command:
                    generation, command = command
                    if generation != self.generation:
                        continue
                    action, data = command
                    if action in ('read', 'startup'):
                        ambient = None
                        if self.demo:
                            if action == 'startup':
                                self.report('startup', None, generation)
                            else:
                                self.report('status', 'Демонстрация · оборудование не используется', generation)
                            continue
                        current = self.backend.read([0, 1, 2, 3])
                        if self.original is None:
                            self.original = list(current)
                        self.report(action, current, generation)
                        if action == 'read':
                            self.report('status', 'Драйвер подключён · цвета прочитаны', generation)
                        continue
                    if action in ('ambient', 'effect'):
                        if action == 'ambient' and os.environ.get('XDG_SESSION_TYPE') == 'wayland':
                            raise RuntimeError('Ambilight этой версии работает в сеансе X11')
                        ambient = (generation, data)
                        animation_kind = action
                        started = time.monotonic()
                        previous = None
                        last_written = None
                    elif action == 'restore':
                        ambient = None
                        if self.original is None:
                            raise RuntimeError('Исходные цвета ещё не прочитаны')
                        data = (self.original, 100, [0, 1, 2, 3])
                    else:
                        ambient = None
                    if action in ('frame', 'restore'):
                        colors, brightness, mapping = data
                        frame = scale_colors(colors, brightness)
                        if generation != self.generation or self.stop_event.is_set():
                            continue
                        self.write_frame(frame, mapping, generation)
                        if action == 'restore':
                            self.report('read', list(self.original), generation)
                        last_written = None
                        self.report('status', 'Предпросмотр · демонстрация' if self.demo else 'Цвета применены к клавиатуре', generation)
                        continue
                    if action == 'stop':
                        ambient = None
                        continue
                if ambient:
                    generation, animation_data = ambient
                    if generation != self.generation:
                        ambient = None
                        continue
                    if animation_kind == 'effect':
                        name, brightness, mapping = animation_data
                        previous = effect_frame(name, time.monotonic() - started)
                    else:
                        brightness, mapping = animation_data
                        target = sample_screen(ImageGrab.grab(xdisplay=os.environ.get('DISPLAY')))
                        previous = target if previous is None else smooth_colors(previous, target)
                    frame = scale_colors(previous, brightness)
                    if generation != self.generation or self.stop_event.is_set():
                        ambient = None
                        continue
                    if frame != last_written:
                        self.write_frame(frame, mapping, generation)
                        last_written = frame
                    self.report(animation_kind, previous, generation)
                    status = ('Эффект · ' + EFFECTS[name][0] if animation_kind == 'effect'
                              else 'Ambilight · синхронизация с экраном')
                    self.report('status', status + (' · демонстрация' if self.demo else ''), generation)
            except Exception as exc:
                ambient = None
                last_written = None
                if isinstance(exc, FileNotFoundError):
                    message = 'Драйвер не загружен. Доступен предпросмотр; см. README.'
                elif isinstance(exc, PermissionError):
                    message = 'Нет доступа к подсветке. Запусти через ./run.sh; проверь allow_writes.'
                else:
                    message = f'Ошибка: {exc}'
                self.report('error', message, generation)


class LightingWindow:
    def __init__(self, demo=False, preview=False, resume=False):
        self.settings = Settings()
        self.selected = 0
        self.updating = False
        self.closing = False
        self.pending = None
        self.ambient_colors = None
        self.active_effect = None
        self.save_read = False
        self.autostart = Autostart()
        self.worker = None
        self.window = Gtk.OffscreenWindow() if preview else Gtk.Window(title='HpOmenLight')
        self.window.set_default_size(1120, 720)
        self.window.set_position(Gtk.WindowPosition.CENTER)
        self.window.connect('destroy', self.close)
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.key_style = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), self.key_style,
                                                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        root.set_border_width(24)
        self.window.add(root)
        header = Gtk.Box(spacing=12)
        header.pack_start(label('◆  HpOmenLight', 'brand'), False, False, 0)
        header.pack_end(label('Предпросмотр' if demo else 'OMEN 15 · FourZone', 'muted'), False, False, 0)
        root.pack_start(header, False, False, 0)
        title = Gtk.Box(spacing=20)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        text.pack_start(label('Твоя клавиатура. Твой цвет.', 'heading'), False, False, 0)
        text.pack_start(label('Нажми на клавишу, чтобы выбрать её зону.', 'muted'), False, False, 0)
        title.pack_start(text, True, True, 0)
        self.ambient = Gtk.ToggleButton(label='Ambilight')
        self.ambient.set_valign(Gtk.Align.CENTER)
        self.ambient.connect('toggled', self.toggle_ambient)
        title.pack_end(self.ambient, False, False, 0)
        root.pack_start(title, False, False, 0)
        workspace = Gtk.Box(spacing=18)
        root.pack_start(workspace, True, True, 0)
        preview_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
        preview_box.get_style_context().add_class('panel')
        workspace.pack_start(preview_box, True, True, 0)
        preview_box.pack_start(label('OMEN 15 · ПРЕДПРОСМОТР ПОДСВЕТКИ', 'muted'), False, False, 0)
        keyboard = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        keyboard.get_style_context().add_class('keyboard')
        preview_box.pack_start(keyboard, True, False, 8)
        self.keys = []
        for row_number, row in enumerate(ROWS):
            grid = Gtk.Grid(column_spacing=4, column_homogeneous=True)
            keyboard.pack_start(grid, False, False, 0)
            total = sum(weight for _, weight in row)
            cursor = 0
            for index, (name, weight) in enumerate(row):
                start = round(cursor / total * 140)
                cursor += weight
                end = round(cursor / total * 140)
                midpoint = (start + end) / 280
                zone = 3 if name in ('W', 'A', 'S', 'D') else min(2, int(midpoint * 3))
                key = Gtk.Button(label=name)
                key.set_name(f'key{len(self.keys)}')
                key.get_style_context().add_class('key')
                if row_number == 0:
                    key.get_style_context().add_class('function')
                key.set_tooltip_text(ZONE_NAMES[zone])
                key.connect('clicked', lambda _, z=zone: self.select(z))
                grid.attach(key, start, 0, max(1, end - start), 1)
                self.keys.append((key, zone))
        zones = Gtk.Box(spacing=6)
        self.zone_buttons = []
        for zone, name in enumerate(ZONE_NAMES):
            button = Gtk.ToggleButton(label=name)
            button.connect('clicked', lambda _, z=zone: self.select(z))
            self.zone_buttons.append(button)
            zones.pack_start(button, True, True, 0)
        preview_box.pack_start(zones, False, False, 0)
        note = label('Границы зон уточняются на ноутбуке. Порядок можно изменить в настройках.', 'muted')
        note.set_line_wrap(True)
        preview_box.pack_start(note, False, False, 0)
        controls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        controls.set_size_request(218, -1)
        controls.get_style_context().add_class('panel')
        workspace.pack_end(controls, False, False, 0)
        controls.pack_start(label('ВЫБРАННАЯ ЗОНА', 'muted'), False, False, 0)
        self.zone_title = label(ZONE_NAMES[0], 'brand')
        controls.pack_start(self.zone_title, False, False, 0)
        self.color_button = Gtk.ColorButton()
        self.color_button.set_size_request(-1, 85)
        self.color_button.set_title('Цвет выбранной зоны')
        self.color_button.connect('color-set', self.choose_color)
        controls.pack_start(self.color_button, False, False, 0)
        self.hex_entry = Gtk.Entry()
        self.hex_entry.set_max_length(7)
        self.hex_entry.set_tooltip_text('Введи #RRGGBB и нажми Enter')
        self.hex_entry.connect('activate', self.enter_color)
        controls.pack_start(self.hex_entry, False, False, 0)
        swatches = Gtk.Box(spacing=3)
        for color in ['#FFFFFF', '#A48BFF', '#58CDEB', '#ED8EB9', '#F1C66D']:
            button = Gtk.Button()
            swatch = Gtk.Label()
            swatch.set_markup(f'<span foreground="{color}">●</span>')
            button.add(swatch)
            button.set_tooltip_text(color)
            button.set_size_request(30, 30)
            button.set_property('can-focus', True)
            button.connect('clicked', lambda _, c=color: self.set_color(c))
            swatches.pack_start(button, True, True, 0)
        controls.pack_start(swatches, False, False, 0)
        controls.pack_start(label('Яркость', 'muted'), False, False, 0)
        self.brightness = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.brightness.set_value(self.settings.brightness)
        self.brightness.set_value_pos(Gtk.PositionType.RIGHT)
        self.brightness.connect('value-changed', self.change_brightness)
        controls.pack_start(self.brightness, False, False, 0)
        self.all_zones = Gtk.CheckButton(label='Один цвет для всех зон')
        self.all_zones.connect('toggled', lambda button: self.set_color(self.settings.colors[self.selected])
                               if button.get_active() else None)
        controls.pack_start(self.all_zones, False, False, 0)
        preset_header = Gtk.Box(spacing=10)
        preset_header.pack_start(label('Готовые сочетания', 'brand'), True, True, 0)
        save = Gtk.Button(label='＋ Сохранить свои цвета')
        save.connect('clicked', self.save_preset)
        preset_header.pack_end(save, False, False, 0)
        root.pack_start(preset_header, False, False, 0)
        self.preset_box = Gtk.FlowBox()
        self.preset_box.set_selection_mode(Gtk.SelectionMode.NONE)
        self.preset_box.set_max_children_per_line(7)
        self.preset_box.set_min_children_per_line(7)
        self.preset_box.set_column_spacing(8)
        self.preset_box.set_row_spacing(8)
        preset_scroll = Gtk.ScrolledWindow()
        preset_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        preset_scroll.set_min_content_height(174)
        preset_scroll.set_max_content_height(180)
        preset_scroll.add(self.preset_box)
        root.pack_start(preset_scroll, False, True, 0)
        self.refresh_presets()
        effects_row = Gtk.Box(spacing=8)
        effects_row.pack_start(label('Эффекты', 'muted'), False, False, 0)
        self.effect_buttons = {}
        for name, (title, description) in EFFECTS.items():
            button = Gtk.ToggleButton(label=title)
            button.set_tooltip_text(description)
            button.connect('clicked', lambda _, effect=name: self.choose_effect(effect))
            effects_row.pack_start(button, True, True, 0)
            self.effect_buttons[name] = button
        root.pack_start(effects_row, False, False, 0)
        preferences = Gtk.Box(spacing=16)
        self.language_combo = Gtk.ComboBoxText()
        self.language_combo.append('ru', 'Русский')
        self.language_combo.append('en', 'English')
        self.language_combo.set_active_id(self.settings.language)
        self.language_combo.connect('changed', self.change_language)
        preferences.pack_start(self.language_combo, False, False, 0)
        self.autostart_button = Gtk.CheckButton(label='Запускать при входе в систему')
        self.autostart_button.set_tooltip_text('Восстанавливать выбранные цвета или эффект. Папку приложения нельзя удалять.')
        try:
            self.autostart_button.set_active(self.autostart.enabled)
        except OSError:
            pass
        self.autostart_button.connect('toggled', self.toggle_autostart)
        preferences.pack_start(self.autostart_button, True, True, 0)
        about = Gtk.Button(label='О программе')
        about.connect('clicked', self.show_about)
        preferences.pack_end(about, False, False, 0)
        root.pack_start(preferences, False, False, 0)
        footer = Gtk.Box(spacing=8)
        self.status = label('Подключение к драйверу…', 'muted')
        self.status.set_line_wrap(True)
        self.status.set_max_width_chars(70)
        footer.pack_start(self.status, True, True, 0)
        for text, handler in [('Прочитать', self.reconnect), ('Исходные цвета', self.restore),
                              ('Порядок зон', self.configure_mapping)]:
            button = Gtk.Button(label=text)
            button.connect('clicked', handler)
            footer.pack_end(button, False, False, 0)
        root.pack_start(footer, False, False, 0)
        self.render()
        self.window.show_all()
        if not preview:
            self.worker = Worker(self.on_worker, demo)
            self.worker.submit(('startup' if resume else 'read', None))
        else:
            self.status.set_text('Предпросмотр · оборудование не используется')
        if self.settings.error:
            self.status.set_text(self.settings.error)
        self.localize()

    def tr(self, text):
        return translate(text, self.settings.language)

    def localize(self):
        translate_tree(self.window, self.settings.language)
        self.color_button.set_title(self.tr('Цвет выбранной зоны'))

    def change_language(self, combo):
        language = combo.get_active_id()
        if language not in ('ru', 'en'):
            return
        self.settings.language = language
        self.persist()
        self.localize()

    def select(self, zone):
        if self.updating:
            return
        self.selected = zone
        self.render()

    def render(self):
        self.updating = True
        colors = self.ambient_colors or self.settings.colors
        scaled = scale_colors(colors, self.settings.brightness)
        rules = []
        for index, (_, zone) in enumerate(self.keys):
            color = scaled[zone]
            background = '#34313F' if zone == self.selected else '#14161B'
            rules.append(f'#key{index} {{ color: {color}; border-color: {color}; background: {background}; }}')
        self.key_style.load_from_data('\n'.join(rules).encode())
        for index, button in enumerate(self.zone_buttons):
            button.set_active(index == self.selected)
        for name, button in self.effect_buttons.items():
            button.set_active(name == self.active_effect)
        self.zone_title.set_text(self.tr(ZONE_NAMES[self.selected]))
        rgba = Gdk.RGBA()
        rgba.parse(colors[self.selected])
        self.color_button.set_rgba(rgba)
        self.hex_entry.set_text(colors[self.selected])
        self.updating = False

    def persist(self):
        try:
            self.settings.save()
        except (OSError, ValueError) as exc:
            self.status.set_text(self.tr(f'Не удалось сохранить настройки: {exc}'))

    def set_color(self, color):
        color = normalize_color(color)
        self.disable_ambient()
        if self.all_zones.get_active():
            self.settings.colors = [color] * 4
        else:
            self.settings.colors[self.selected] = color
        self.render()
        self.schedule_apply()

    def choose_color(self, button):
        rgba = button.get_rgba()
        self.set_color('#' + ''.join(f'{round(c * 255):02X}' for c in (rgba.red, rgba.green, rgba.blue)))

    def enter_color(self, entry):
        try:
            self.set_color(entry.get_text())
        except ValueError as exc:
            self.status.set_text(self.tr(str(exc)))

    def change_brightness(self, scale):
        if self.updating:
            return
        self.settings.brightness = round(scale.get_value())
        self.render()
        self.schedule_apply()

    def schedule_apply(self):
        self.remember_mode()
        if self.worker:
            self.worker.invalidate()
        if self.pending:
            GLib.source_remove(self.pending)
        self.pending = GLib.timeout_add(100, self.apply)

    def apply(self):
        if self.pending:
            GLib.source_remove(self.pending)
        self.pending = None
        self.remember_mode()
        self.persist()
        if self.worker:
            data = (self.settings.brightness, list(self.settings.mapping))
            if self.ambient.get_active():
                self.worker.submit(('ambient', data))
            elif self.active_effect:
                self.worker.submit(('effect', (self.active_effect, *data)))
            else:
                self.worker.submit(('frame', (list(self.settings.colors), *data)))
        return False

    def remember_mode(self):
        self.settings.mode = ('ambient' if self.ambient.get_active()
                              else 'effect' if self.active_effect else 'static')
        if self.active_effect:
            self.settings.effect = self.active_effect

    def disable_ambient(self):
        self.ambient.handler_block_by_func(self.toggle_ambient)
        self.ambient.set_active(False)
        self.ambient.handler_unblock_by_func(self.toggle_ambient)
        self.ambient_colors = None
        self.active_effect = None

    def toggle_ambient(self, button):
        self.active_effect = None
        if self.worker:
            if button.get_active():
                self.status.set_text(self.tr('Запускаю захват экрана…'))
                self.apply()
            else:
                self.ambient_colors = None
                self.apply()
        self.render()

    def on_worker(self, kind, value):
        if self.closing:
            return False
        if kind == 'startup':
            if self.settings.mode == 'ambient':
                self.ambient.handler_block_by_func(self.toggle_ambient)
                self.ambient.set_active(True)
                self.ambient.handler_unblock_by_func(self.toggle_ambient)
            elif self.settings.mode == 'effect':
                self.active_effect = self.settings.effect
            self.apply()
            self.render()
        elif kind == 'read':
            self.settings.colors = [value[i] for i in self.settings.mapping]
            self.settings.brightness = 100
            self.updating = True
            self.brightness.set_value(100)
            self.updating = False
            self.render()
            if self.save_read:
                self.save_read = False
                self.remember_mode()
                self.persist()
        elif kind in ('ambient', 'effect'):
            if self.ambient.get_active() or self.active_effect:
                self.ambient_colors = value
                self.render()
        else:
            self.status.set_text(self.tr(value))
            if kind == 'error' and (self.ambient.get_active() or self.active_effect):
                # Block toggled: an I/O error must not trigger another write.
                self.ambient.handler_block_by_func(self.toggle_ambient)
                self.ambient.set_active(False)
                self.ambient.handler_unblock_by_func(self.toggle_ambient)
                self.ambient_colors = None
                self.active_effect = None
                self.render()
        return False

    def choose_effect(self, name):
        if self.updating:
            return
        previous = self.active_effect
        self.disable_ambient()
        self.active_effect = None if previous == name else name
        self.apply()
        self.render()

    def toggle_autostart(self, button):
        try:
            self.remember_mode()
            self.persist()
            self.autostart.set_enabled(button.get_active())
            self.status.set_text(self.tr('Автозапуск включён · режим восстановится при входе'
                                 if button.get_active() else 'Автозапуск выключен'))
        except (OSError, ValueError) as exc:
            button.handler_block_by_func(self.toggle_autostart)
            button.set_active(not button.get_active())
            button.handler_unblock_by_func(self.toggle_autostart)
            self.status.set_text(self.tr(f'Не удалось изменить автозапуск: {exc}'))

    def show_about(self, _):
        dialog = Gtk.AboutDialog(transient_for=self.window, modal=True)
        dialog.set_program_name('HpOmenLight')
        dialog.set_version(__version__)
        dialog.set_authors([AUTHOR])
        dialog.set_copyright('© 2026 ' + AUTHOR)
        dialog.set_comments(self.tr('RGB-подсветка клавиатуры HP OMEN для Linux.\nЦвета зон, пресеты, эффекты и Ambilight.'))
        dialog.set_website(TELEGRAM_URL)
        dialog.set_website_label('Telegram · OpaGenn')
        dialog.set_license_type(Gtk.License.GPL_2_0)
        translate_tree(dialog, self.settings.language)
        dialog.run()
        dialog.destroy()

    def refresh_presets(self):
        for child in self.preset_box.get_children():
            self.preset_box.remove(child)
        for name, colors in {**PRESETS, **self.settings.presets}.items():
            button = Gtk.Button()
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            stripe = Gtk.Label()
            stripe.set_markup(''.join(f'<span foreground="{normalize_color(c)}">━━━━</span>' for c in colors))
            box.pack_start(stripe, False, False, 0)
            box.pack_start(label(name), False, False, 0)
            button.add(box)
            button.connect('clicked', lambda _, cs=colors: self.use_preset(cs))
            self.preset_box.add(button)
        self.preset_box.show_all()
        translate_tree(self.preset_box, self.settings.language)

    def use_preset(self, colors):
        self.disable_ambient()
        self.settings.colors = [normalize_color(c) for c in colors]
        self.render()
        self.schedule_apply()

    def save_preset(self, _):
        dialog = Gtk.Dialog(title=self.tr('Сохранить сочетание'), transient_for=self.window, modal=True)
        dialog.add_buttons('Отмена', Gtk.ResponseType.CANCEL, 'Сохранить', Gtk.ResponseType.OK)
        entry = Gtk.Entry()
        entry.set_max_length(60)
        entry.set_text(self.tr('Мои цвета'))
        entry.set_margin_start(20)
        entry.set_margin_end(20)
        entry.set_margin_top(20)
        entry.set_margin_bottom(20)
        dialog.get_content_area().add(entry)
        dialog.show_all()
        translate_tree(dialog, self.settings.language)
        if dialog.run() == Gtk.ResponseType.OK and entry.get_text().strip():
            self.settings.presets[entry.get_text().strip()] = list(self.ambient_colors or self.settings.colors)
            self.persist()
            self.refresh_presets()
        dialog.destroy()

    def reconnect(self, _):
        self.disable_ambient()
        self.save_read = True
        if self.pending:
            GLib.source_remove(self.pending)
            self.pending = None
        if self.worker:
            self.worker.submit(('read', None))

    def restore(self, _):
        self.disable_ambient()
        self.save_read = True
        if self.pending:
            GLib.source_remove(self.pending)
            self.pending = None
        if self.worker:
            self.worker.submit(('restore', None))

    def configure_mapping(self, _):
        dialog = Gtk.Dialog(title=self.tr('Порядок зон драйвера'), transient_for=self.window, modal=True)
        dialog.add_buttons('Отмена', Gtk.ResponseType.CANCEL, 'Применить', Gtk.ResponseType.OK)
        box = dialog.get_content_area()
        box.set_border_width(20)
        box.set_spacing(10)
        note = label('Задай соответствие после проверки цветов на клавиатуре.\nКаждый номер должен встречаться один раз.', 'muted')
        box.add(note)
        combos = []
        for i, name in enumerate(ZONE_NAMES):
            row = Gtk.Box(spacing=15)
            row.pack_start(label(name), True, True, 0)
            combo = Gtk.ComboBoxText()
            for n in range(4):
                combo.append_text(self.tr(f'Зона драйвера {n}'))
            combo.set_active(self.settings.mapping[i])
            row.pack_end(combo, False, False, 0)
            combos.append(combo)
            box.add(row)
        dialog.show_all()
        translate_tree(dialog, self.settings.language)
        while dialog.run() == Gtk.ResponseType.OK:
            mapping = [combo.get_active() for combo in combos]
            if sorted(mapping) == [0, 1, 2, 3]:
                self.settings.mapping = mapping
                self.schedule_apply()
                break
            note.set_text(self.tr('Номера не должны повторяться. Выбери четыре разных номера.'))
        dialog.destroy()

    def close(self, *_):
        self.closing = True
        if self.pending:
            self.persist()
        if self.pending:
            GLib.source_remove(self.pending)
        if self.worker:
            self.worker.stop_event.set()
            self.worker.join(timeout=2)
        if Gtk.main_level():
            Gtk.main_quit()


def main():
    parser = argparse.ArgumentParser(description='HP OMEN RGB keyboard lighting')
    parser.add_argument('--demo', action='store_true', help='Только предпросмотр без обращения к драйверу')
    parser.add_argument('--autostart', action='store_true', help='Восстановить сохранённый режим подсветки')
    parser.add_argument('--render-preview', type=Path, help='Сохранить изображение окна без доступа к драйверу')
    args = parser.parse_args()
    initialized, _ = Gtk.init_check([])
    if not initialized:
        parser.exit(1, 'Не удалось подключиться к графическому сеансу. Запускай из рабочего стола.\n')
    # A process-scoped advisory lock also works with sg in run.sh.
    if not args.render_preview:
        runtime = Path(os.environ.get('XDG_RUNTIME_DIR', '/tmp'))
        lock = (runtime / f'hpomenlight-{os.getuid()}.lock').open('a')
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.exit(1, 'HpOmenLight уже запущен.\n')
    app = LightingWindow(demo=args.demo, preview=bool(args.render_preview), resume=args.autostart)
    if args.render_preview:
        def render_preview():
            pixbuf = app.window.get_pixbuf()
            if pixbuf:
                pixbuf.savev(str(args.render_preview), 'png', [], [])
            app.window.destroy()
            return False
        GLib.timeout_add(500, render_preview)
    Gtk.main()


if __name__ == '__main__':
    main()
