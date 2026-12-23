"""Builds dist/mongpoe2assist: a folder with the .exe and all it needs, to be copied anywhere.

    python tools/build.py       (in an environment with requirements-dev.txt)
"""
import importlib.metadata
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).parents[1]
NAME = 'mongpoe2assist'
OUT = ROOT / 'dist' / NAME
PACKAGES = 'numpy', 'opencv-python-headless', 'onnxruntime', 'rapidfuzz'
UNUSED = 'cv2/opencv_videoio_ffmpeg*.dll',      # only for video files
KEEP = 'data',                                  # what the player has there: settings, prices, pictures


def licences():
    """The licence texts of everything inside, as they came with it."""
    for name in PACKAGES:
        dist = importlib.metadata.distribution(name)
        for f in dist.files:
            if f.suffix != '.pyc' and any(w in f.name.lower() for w in ('licen', 'notice', 'copying')) and 'tests' not in f.parts:
                to = OUT / 'licences' / name / '_'.join(p for p in f.parts if not p.endswith('.dist-info') and p != 'licenses')
                to.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(dist.locate_file(f), to)
    shutil.copyfile(pathlib.Path(sys.base_prefix) / 'LICENSE.txt', OUT / 'licences' / 'python.txt')


def main():
    work = ROOT / 'build'
    work.mkdir(exist_ok=True)
    start = work / 'start.py'               # with the name of the package it would hide the package
    start.write_text(f'import sys\nfrom {NAME}.app import main\nsys.exit(main())\n', encoding='utf-8')
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--log-level', 'WARN', '--onedir', '--windowed', '--noupx', '--name', NAME,
                    '--icon', ROOT / NAME / 'assets' / 'icon.ico', '--add-data', f'{ROOT / NAME / "assets"}:{NAME}/assets', '--paths', ROOT,
                    '--specpath', work, '--workpath', work / 'work', '--distpath', work / 'dist', start], check=True, cwd=ROOT)
    OUT.mkdir(parents=True, exist_ok=True)
    for f in OUT.iterdir():         # a new build replaces the program, never the player's data
        if f.name not in KEEP:
            shutil.rmtree(f) if f.is_dir() else f.unlink()
    for f in (work / 'dist' / NAME).iterdir():
        shutil.move(f, OUT / f.name)
    for pattern in UNUSED:
        for f in (OUT / '_internal').glob(pattern):
            f.unlink()
    for f in 'README.md', 'THIRD_PARTY.md':
        shutil.copyfile(ROOT / f, OUT / f)
    shutil.copytree(ROOT / 'docs', OUT / 'docs')
    licences()
    shutil.rmtree(work)
    print(OUT, f'{sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file()) / 1e6:.0f} MB')


if __name__ == '__main__':
    main()
