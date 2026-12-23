"""Packs dist/mongpoe2assist into one file that installs it on another computer: dist/mongpoe2assist-setup-VERSION.exe

    python tools/make_setup.py [ISCC.EXE]       (after tools/build.py)

ISCC.exe is the compiler of Inno Setup, 6.5 or later, free from https://jrsoftware.org. Without a path it is looked for where it is usually installed.
"""
import hashlib
import os
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).parents[1]
NAME = 'mongpoe2assist'
OUT = ROOT / 'dist' / NAME


def compiler():
    """The path of ISCC.exe."""
    places = [pathlib.Path(p) for p in (*sys.argv[1:2], shutil.which('iscc')) if p]
    for base in 'ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA':
        home = pathlib.Path(os.environ.get(base, ''), 'Programs' if base == 'LOCALAPPDATA' else '')
        places += sorted(home.glob('Inno Setup */ISCC.exe'), reverse=True)
    found = next((p for p in places if p.is_file()), None)
    if not found:
        sys.exit('ISCC.exe of Inno Setup not found: give its path, or install it from https://jrsoftware.org')
    return found


def main():
    if not (OUT / f'{NAME}.exe').is_file():
        sys.exit(f'{OUT} is not there: run tools/build.py first')
    sys.path.insert(0, str(ROOT))
    from mongpoe2assist import __version__
    done = subprocess.run([compiler(), f'/DVersion={__version__}', ROOT / 'tools' / 'setup.iss'], capture_output=True, text=True, encoding='utf-8', errors='replace')
    if done.returncode:
        sys.exit(done.stdout[-3000:] + done.stderr)
    file = ROOT / 'dist' / f'{NAME}-setup-{__version__}.exe'
    packed = [line for line in done.stdout.splitlines() if str(OUT) in line]
    if not packed or any(str(OUT / 'data') in line for line in packed):         # the player's own things are nobody else's business
        file.unlink(missing_ok=True)
        sys.exit('nothing was packed, or something from the data folder: ' + '\n'.join(packed[:5]))
    print(file, f'{file.stat().st_size / 1e6:.0f} MB, {len(packed)} files')
    print('SHA-256', hashlib.sha256(file.read_bytes()).hexdigest())           # to be given along with the file: who gets it can see that nobody has changed it


if __name__ == '__main__':
    main()
