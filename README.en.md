# HpOmenLight

[Русский](README.md) · **English**

Native GTK 3 RGB keyboard controller for HP OMEN laptops on Linux.
Choose zone colors, save presets, run animated effects, or match your screen
with Ambilight. Switch between Russian and English without restarting.

**Author: Pavel Olifir (Олифир Павел)** · [Telegram: OpaGenn](https://t.me/OpaGenn)  
App **0.3.0** · Kernel module **0.1.0** · **GPL-2.0-or-later**

![English interface](docs/screenshot-en.png)

## Features

- Click a key to select its lighting zone: left, center, right, or WASD.
- Color picker, HEX input, RGB brightness, and a single color for all zones.
- Fourteen built-in presets, including Cyberpunk, FPS / WASD, seasonal themes,
  Wednesday, Cosmos, and Arctic Ice. Save your own color combinations.
- Snake, Matrix, RGB wave, and Neon pulse animations.
- X11 screen ambient lighting with smoothed transitions.
- Configurable mapping between UI zones and firmware zone numbers.
- Optional login autostart with saved mode restoration.
- A small DKMS module that keeps the stock `hp_wmi` driver in place.

Snake moves across hardware zones, rather than individual keys. Brightness
scales RGB values and does not control the separate Fn-key brightness level.

## Tested hardware

**HP OMEN 15-en1xxx, board 88D2**, Linux Mint 22.3, Cinnamon **X11**,
kernel **7.0.0-43-generic**. RGB write/readback, restoration, and screen-based
frames have been tested on this laptop. Other HP FourZone WMI models are
unconfirmed. The installer probes firmware support before enabling writes.

Do not run another lighting controller for the same zones simultaneously.
Ambilight captures the entire X11 desktop, including connected monitors.
Wayland capture and selecting an individual monitor are not implemented.
Frames stay local and are neither saved nor uploaded.

## Install on Linux Mint / Ubuntu / Debian

Extract the source into a permanent directory and open a terminal there:

```bash
sudo apt install python3-gi gir1.2-gtk-3.0 python3-pil python3-cairo build-essential dkms linux-headers-$(uname -r)
sudo ./scripts/install-driver.sh
./scripts/install-launcher.sh
./run.sh
```

The GUI runs as your normal user. Only driver installation requires root.
Use distribution Python packages; pip is not required. `./run.sh --demo`
previews the app without accessing the driver.

The installer stops when Secure Boot is enabled. Configure DKMS signing
and MOK enrollment using your distribution's procedure first.

To update an existing installation, replace app files and reinstall the menu
launcher. The module version has not changed, so a working driver does not
need reinstalling for this app update.

## Usage and autostart

Select a zone and set its color. Choosing a static color or preset stops the
current animation or Ambilight. Clicking an active effect again stops it.
Original colors restores the state captured before the first write of the
current session. Closing the app stops effects and leaves the last color.

Use the language selector at the bottom to choose Russian or English.
Your selection is saved without changing lighting or effects.

Enable **Launch at login** to open the app and restore its saved colors or
effect at your next graphical login. No root password is required. Keep
the application directory in place; after moving it, toggle autostart off
and on from its new location.

Settings: `~/.config/hpomenlight/settings.json`. Autostart entry:
`~/.config/autostart/hpomenlight.desktop`. `XDG_CONFIG_HOME` is respected.
Normal manual launches read current colors. `./run.sh --autostart` explicitly
restores the saved mode.

## Diagnostics and removal

```bash
dkms status -m hpomen-light
cat /sys/devices/platform/hpomen_light/colors
./run.sh
```

`run.sh` uses `sg` for the granted `hpomenlight` group, so a new desktop
login is not required immediately after installation. Report your model,
board, distribution, kernel, session type, app version, and error text.

Disable autostart and close the app before removing the module:

```bash
sudo ./scripts/uninstall-driver.sh
rm -f ~/.local/share/applications/hpomenlight.desktop
```

Settings and source files are kept. Remove `~/.config/hpomenlight` separately
if desired. Removing the module leaves the last keyboard color unchanged.

## Development

```bash
make test
make test-gui
make driver
python3 scripts/build-release.py
```

GUI tests use temporary settings and a file in place of the keyboard.
They require a graphical session; CI runs them under Xvfb. The source
release excludes compiled modules, personal settings, and session files.
See [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md).

## Protocol and credits

The module uses HP FourZone WMI command `0x20009`, GET 2 / SET 3. It reads
the full 128-byte state, changes only RGB bytes 25–36, and writes it back.
Incomplete responses and malformed frames are rejected. Its interface is
`/sys/devices/platform/hpomen_light/colors`. It does not change fan settings,
power settings, or firmware.

Protocol references: [pelrun/hp-omen-linux-module](https://github.com/pelrun/hp-omen-linux-module)
and [Alez22/omenkey](https://github.com/Alez22/omenkey). Thanks to their authors
for their work on Linux support. HpOmenLight is independent and is not an HP product.

Copyright © 2026 Олифир Павел · [GPL-2.0-or-later](LICENSE)
