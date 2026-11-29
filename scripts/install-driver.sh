#!/usr/bin/env bash
set -euo pipefail
if [[ $EUID -ne 0 ]]; then
    echo 'Запуск: sudo ./scripts/install-driver.sh' >&2
    exit 1
fi
target_user="${SUDO_USER:-}"
if [[ -z "$target_user" || "$target_user" == root ]]; then
    echo 'Запусти через sudo из своего обычного пользователя.' >&2
    exit 1
fi
project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
for tool in dkms make gcc groupadd usermod udevadm modprobe; do
    command -v "$tool" >/dev/null || { echo "Не найден $tool; см. зависимости в README." >&2; exit 1; }
done
[[ -d "/lib/modules/$(uname -r)/build" ]] || { echo 'Нет заголовков текущего ядра.' >&2; exit 1; }
if command -v mokutil >/dev/null && mokutil --sb-state 2>/dev/null | grep -qi 'SecureBoot enabled'; then
    echo 'Secure Boot включён: сначала настрой подпись DKMS и регистрацию MOK; см. README.' >&2
    exit 1
fi
if dkms status -m hpomen-light -v 0.1.0 | grep -q .; then
    echo 'Версия 0.1.0 уже зарегистрирована. Для обновления сначала запусти uninstall-driver.sh.' >&2
    exit 1
fi
install -d /usr/src/hpomen-light-0.1.0
install -m 644 "$project_dir/driver/hpomen_light.c" "$project_dir/driver/protocol.h" \
    "$project_dir/driver/Makefile" "$project_dir/driver/dkms.conf" /usr/src/hpomen-light-0.1.0/
dkms add -m hpomen-light -v 0.1.0
dkms build -m hpomen-light -v 0.1.0
dkms install -m hpomen-light -v 0.1.0
# Verify firmware support read-only before enabling writes and autoload.
if [[ ! -d /sys/module/hpomen_light ]]; then
    modprobe hpomen_light allow_writes=0
fi
cat /sys/devices/platform/hpomen_light/colors
getent group hpomenlight >/dev/null || groupadd --system hpomenlight
usermod -aG hpomenlight "$target_user"
install -m 644 "$project_dir/scripts/99-hpomenlight.rules" /etc/udev/rules.d/99-hpomenlight.rules
printf '%s\n' 'options hpomen_light allow_writes=1' > /etc/modprobe.d/hpomen-light.conf
printf '%s\n' hpomen_light > /etc/modules-load.d/hpomen-light.conf
udevadm control --reload-rules
# A probe loaded read-only can be enabled without unloading it.
printf '%s\n' 1 > /sys/module/hpomen_light/parameters/allow_writes
chgrp hpomenlight /sys/devices/platform/hpomen_light/colors
chmod 0660 /sys/devices/platform/hpomen_light/colors
echo 'Драйвер установлен. Окно приложения запускается без sudo: ./run.sh'
