#!/usr/bin/env bash
set -euo pipefail
project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export HPOMENLIGHT_PROJECT="$project_dir"
python3 - <<'PY'
import os
from pathlib import Path
import sys
project = Path(os.environ['HPOMENLIGHT_PROJECT'])
sys.path.insert(0, str(project))
from hpomenlight.desktop import desktop_entry
data = Path(os.environ.get('XDG_DATA_HOME', str(Path.home() / '.local/share')))
target = data / 'applications/hpomenlight.desktop'
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(desktop_entry(project / 'run.sh'))
print(f'Ярлык установлен: {target}')
PY
