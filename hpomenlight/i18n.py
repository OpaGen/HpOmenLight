"""Small reversible UI catalog; stored preset/effect identifiers stay unchanged."""

ENGLISH = {
    'Твоя клавиатура. Твой цвет.': 'Your keyboard. Your color.',
    'Нажми на клавишу, чтобы выбрать её зону.': 'Click a key to select its lighting zone.',
    'Предпросмотр': 'Preview',
    'OMEN 15 · ПРЕДПРОСМОТР ПОДСВЕТКИ': 'OMEN 15 · LIGHTING PREVIEW',
    'Левая часть': 'Left zone', 'Центр': 'Center', 'Правая часть': 'Right zone',
    'Границы зон уточняются на ноутбуке. Порядок можно изменить в настройках.':
        'Zone boundaries are approximate. Adjust the mapping in settings.',
    'ВЫБРАННАЯ ЗОНА': 'SELECTED ZONE', 'Цвет выбранной зоны': 'Selected zone color',
    'Введи #RRGGBB и нажми Enter': 'Enter #RRGGBB and press Enter',
    'Яркость': 'Brightness', 'Один цвет для всех зон': 'One color for all zones',
    'Готовые сочетания': 'Color presets', '＋ Сохранить свои цвета': '＋ Save your colors',
    'Эффекты': 'Effects', 'Запускать при входе в систему': 'Launch at login',
    'Восстанавливать выбранные цвета или эффект. Папку приложения нельзя удалять.':
        'Restore saved colors or effect. Keep the application folder in place.',
    'О программе': 'About', 'Подключение к драйверу…': 'Connecting to the driver…',
    'Прочитать': 'Read colors', 'Исходные цвета': 'Original colors', 'Порядок зон': 'Zone mapping',
    'Пробел': 'Space', 'Сохранить сочетание': 'Save color preset',
    'Отмена': 'Cancel', 'Сохранить': 'Save', 'Мои цвета': 'My colors',
    'Порядок зон драйвера': 'Driver zone mapping', 'Применить': 'Apply',
    'Задай соответствие после проверки цветов на клавиатуре.\nКаждый номер должен встречаться один раз.':
        'Match the zones after checking colors on your keyboard.\nUse each driver zone number once.',
    'Номера не должны повторяться. Выбери четыре разных номера.':
        'Numbers must be unique. Select four different zone numbers.',
    'RGB-подсветка клавиатуры HP OMEN для Linux.\nЦвета зон, пресеты, эффекты и Ambilight.':
        'HP OMEN keyboard RGB lighting for Linux.\nZone colors, presets, effects and Ambilight.',
    'Северное сияние': 'Aurora', 'Закат': 'Sunset', 'Океан': 'Ocean', 'Белый': 'White',
    'Новогодняя': 'New Year', 'Летняя': 'Summer', 'Осенняя': 'Autumn',
    'Весенняя': 'Spring', 'Уэнсдей': 'Wednesday', 'Космос': 'Cosmos',
    'Северный лёд': 'Arctic Ice',
    'Змейка': 'Snake', 'Матрица': 'Matrix', 'RGB-волна': 'RGB wave',
    'Неоновый пульс': 'Neon pulse',
    'Зелёный след бежит по четырём зонам': 'A green trail moves through four zones',
    'Поток зелёного света': 'A flowing green glow', 'Плавная радуга': 'A smooth rainbow',
    'Дыхание киберпанка': 'A breathing cyberpunk glow',
    'Демонстрация': 'Demo', 'демонстрация': 'demo',
    'оборудование не используется': 'hardware is not used',
    'Драйвер подключён': 'Driver connected', 'цвета прочитаны': 'colors read',
    'Цвета применены к клавиатуре': 'Colors applied to the keyboard',
    'синхронизация с экраном': 'screen synchronization', 'Эффект': 'Effect',
    'Запускаю захват экрана…': 'Starting screen capture…',
    'Автозапуск включён': 'Autostart enabled', 'режим восстановится при входе': 'mode will resume at login',
    'Автозапуск выключен': 'Autostart disabled',
    'Драйвер не загружен. Доступен предпросмотр; см. README.':
        'Driver not loaded. Preview is available; see README.',
    'Нет доступа к подсветке. Запусти через ./run.sh; проверь allow_writes.':
        'Cannot access lighting. Launch with ./run.sh and check allow_writes.',
    'Ambilight этой версии работает в сеансе X11': 'This version of Ambilight requires an X11 session',
    'Исходные цвета ещё не прочитаны': 'Original colors have not been read yet',
    'Цвет должен иметь формат #RRGGBB': 'Color must use the #RRGGBB format',
    'Необходимо ровно четыре цвета': 'Exactly four colors are required',
    'Яркость должна быть от 0 до 100%': 'Brightness must be between 0 and 100%',
    'Каждая зона драйвера 0–3 должна использоваться ровно один раз':
        'Use each driver zone 0–3 exactly once',
    'Не найден исполняемый run.sh; оставь приложение в постоянной папке':
        'Executable run.sh not found; keep the application in a permanent folder',
    'Закрыть': 'Close',
}

PREFIXES = {
    'Ошибка: ': 'Error: ',
    'Не удалось сохранить настройки: ': 'Could not save settings: ',
    'Не удалось изменить автозапуск: ': 'Could not change autostart: ',
    'Настройки не загружены: ': 'Settings could not be loaded: ',
    'Зона драйвера ': 'Driver zone ',
}
RUSSIAN = {value: key for key, value in ENGLISH.items()}


def translate(text, language):
    source = RUSSIAN.get(text, text)
    if source in ENGLISH:
        return ENGLISH[source] if language == 'en' else source
    for russian, english in PREFIXES.items():
        if text.startswith(russian) or text.startswith(english):
            prefix = russian if text.startswith(russian) else english
            return (english if language == 'en' else russian) + translate(text[len(prefix):], language)
    if ' · ' in text:
        return ' · '.join(translate(part, language) for part in text.split(' · '))
    return text


def translate_tree(widget, language):
    """Update existing labels without rebuilding widgets or changing their state."""
    import gi
    gi.require_version('Gtk', '3.0')
    from gi.repository import Gtk
    if isinstance(widget, Gtk.Button):
        current = widget.get_label()
        if current is not None:
            translated = translate(current, language)
            if translated != current:
                widget.set_label(translated)
    if isinstance(widget, Gtk.Label):
        current = widget.get_text()
        translated = translate(current, language)
        if translated != current:
            widget.set_text(translated)
    tooltip = widget.get_tooltip_text()
    if tooltip:
        widget.set_tooltip_text(translate(tooltip, language))
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            translate_tree(child, language)
