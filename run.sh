#!/usr/bin/env bash
set -euo pipefail
project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd -- "$project_dir"
# Group membership from usermod takes effect in new sessions. sg allows this
# launch to use an already granted group without restarting the desktop.
if [[ -e /sys/devices/platform/hpomen_light/colors && ! -w /sys/devices/platform/hpomen_light/colors ]] &&
   id -nG "$USER" | tr ' ' '\n' | grep -qx hpomenlight; then
    printf -v hp_command '%q ' /usr/bin/python3 -m hpomenlight "$@"
    exec sg hpomenlight -c "$hp_command"
fi
exec /usr/bin/python3 -m hpomenlight "$@"
