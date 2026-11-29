"""Freedesktop menu and per-user autostart entries. No elevated privileges."""
import os
from pathlib import Path


def desktop_entry(launcher, autostart=False):
    launcher = str(Path(launcher).resolve())
    if any(char in launcher for char in '\n\r\t='):
        raise ValueError('Путь к приложению содержит неподдерживаемые символы')
    # Exec quoting is decoded after Desktop Entry string escaping (two layers).
    escaped = ''.join('\\' + char if char in '\\"`$' else char for char in launcher)
    escaped = escaped.replace('\\', '\\\\').replace('%', '%%')
    # Gio validates the executable before expanding %% codes. A fixed env
    # executable keeps paths containing a literal percent sign launchable.
    command = f'/usr/bin/env "{escaped}"' + (' --autostart' if autostart else '')
    return ('[Desktop Entry]\nType=Application\nName=HpOmenLight\n'
            'Comment=Подсветка клавиатуры HP OMEN\n'
            f'Exec={command}\nIcon=input-keyboard\nTerminal=false\n'
            'Categories=Settings;HardwareSettings;\n'
            + ('X-GNOME-Autostart-enabled=true\nX-GNOME-Autostart-Delay=5\n' if autostart else ''))


class Autostart:
    def __init__(self, launcher=None):
        self.launcher = Path(launcher) if launcher else Path(__file__).resolve().parent.parent / 'run.sh'
        config = Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home() / '.config')))
        self.path = config / 'autostart/hpomenlight.desktop'

    @property
    def enabled(self):
        return self.path.is_file() and 'Hidden=true' not in self.path.read_text()

    def set_enabled(self, enabled):
        if enabled:
            if not self.launcher.is_file() or not os.access(self.launcher, os.X_OK):
                raise ValueError('Не найден исполняемый run.sh; оставь приложение в постоянной папке')
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(desktop_entry(self.launcher, autostart=True))
        else:
            self.path.unlink(missing_ok=True)
