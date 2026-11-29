#!/usr/bin/env python3
"""Build a source release from an allowlist; never package local session data."""
import hashlib
import sys
import tarfile
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root))
from hpomenlight import __version__

paths = [root / name for name in ('README.md', 'README.en.md', 'LICENSE', 'CHANGELOG.md',
         'CONTRIBUTING.md', 'Makefile', 'run.sh', '.gitignore')]
patterns = {
    'hpomenlight': ('*.py',),
    'driver': ('*.c', '*.h', 'Makefile', 'dkms.conf'),
    'scripts': ('*.py', '*.sh', '*.rules'),
    'tests': ('*.py', '*.c'),
    '.github': ('**/*.yml',),
    'docs': ('*.png',),
}
for directory, globs in patterns.items():
    for pattern in globs:
        paths.extend((root / directory).glob(pattern))
# Generated *.mod.c files match *.c but are not source.
paths = sorted(set(path for path in paths if not path.name.endswith('.mod.c')))
dist = root / 'dist'
dist.mkdir(exist_ok=True)
name = f'HpOmenLight-{__version__}'
archive = dist / f'{name}.tar.gz'
with tarfile.open(archive, 'w:gz') as tar:
    for path in paths:
        if path.is_symlink() or not path.is_file():
            raise ValueError(f'Недопустимый файл: {path.relative_to(root)}')
        info = tar.gettarinfo(str(path), arcname=f'{name}/{path.relative_to(root)}')
        info.uid = info.gid = 0
        info.uname = info.gname = ''
        with path.open('rb') as stream:
            tar.addfile(info, stream)
digest = hashlib.sha256(archive.read_bytes()).hexdigest()
(dist / f'{name}.sha256').write_text(f'{digest}  {archive.name}\n')
print(archive)
print(f'SHA256: {digest}')
