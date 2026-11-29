#!/usr/bin/env bash
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo 'Запуск: sudo ./scripts/uninstall-driver.sh' >&2; exit 1; }
if [[ -d /sys/module/hpomen_light ]]; then
    modprobe -r hpomen_light
fi
if dkms status -m hpomen-light -v 0.1.0 | grep -q .; then
    dkms remove -m hpomen-light -v 0.1.0 --all
fi
rm -f /etc/udev/rules.d/99-hpomenlight.rules /etc/modprobe.d/hpomen-light.conf \
    /etc/modules-load.d/hpomen-light.conf
udevadm control --reload-rules
echo 'Драйвер удалён. Пресеты и исходники сохранены. Цвет клавиатуры остался последним установленным.'
