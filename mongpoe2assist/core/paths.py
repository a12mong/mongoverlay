"""Where the program keeps its own files: bundled ones (read only) and the player's data."""
import os
import pathlib
import sys

FROZEN = getattr(sys, 'frozen', False)
PACKAGE = pathlib.Path(__file__).resolve().parents[1]
HOME = pathlib.Path(sys.executable).resolve().parent if FROZEN else PACKAGE.parent
_data = None


def asset(*parts):
    """A file that ships with the program."""
    return PACKAGE.joinpath('assets', *parts)


def folder():
    """The data folder: next to the program, or in the user's profile when that place cannot be written to."""
    global _data
    if _data is None:
        for d in (os.environ.get('MONGPOE2_DATA'), HOME / 'data', pathlib.Path(os.environ.get('LOCALAPPDATA', HOME), 'mongpoe2assist')):
            if not d:
                continue
            d = pathlib.Path(d)
            try:
                d.mkdir(parents=True, exist_ok=True)
                # may files be made here? Windows itself deletes this one when it is closed: a virus scanner that has it open is no "no"
                os.close(os.open(d / f'.write-test-{os.getpid()}', os.O_CREAT | os.O_RDWR | os.O_TEMPORARY))
            except OSError:
                continue
            _data = d
            break
        else:
            raise OSError('no folder to keep data in')
    return _data


def data(*parts):
    """A file of the player's data; its folder is made when missing."""
    f = folder().joinpath(*parts)
    f.parent.mkdir(parents=True, exist_ok=True)
    return f


def save(f, content):
    """Write under a temporary name first, so a crash cannot leave half a file."""
    tmp = f.with_name(f.name + '.tmp')
    tmp.write_bytes(content)
    tmp.replace(f)
