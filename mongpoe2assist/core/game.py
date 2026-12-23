"""What the game's own settings file says. It is only read, never changed."""
import ctypes
import pathlib
import re
from ctypes import wintypes

FILE = 'poe2_production_Config.ini'
allowed = True                  # False: the player wants no file of the game to be opened


def folder():
    """Where the game keeps its settings and looks for loot filters; None when it is not to be looked at."""
    if not allowed:
        return None
    guid = (ctypes.c_byte * 16).from_buffer_copy(bytes.fromhex('d09ad3fd8f23af46adb46c85480369c7'))        # Documents, also when moved to OneDrive
    p = ctypes.c_wchar_p()
    shell, ole = ctypes.WinDLL('shell32'), ctypes.WinDLL('ole32')
    if shell.SHGetKnownFolderPath(guid, wintypes.DWORD(0), None, ctypes.byref(p)) != 0:
        return None
    docs = p.value
    ole.CoTaskMemFree(p)
    return pathlib.Path(docs, 'My Games', 'Path of Exile 2')


def settings():
    """The whole text, '' when there is none."""
    try:
        return (folder() / FILE).read_text(encoding='utf-8-sig', errors='replace')
    except (OSError, TypeError):
        return ''


def exclusive():
    """Is the game set to true Fullscreen? Then nothing can be drawn over it."""
    text = settings()
    return bool(re.search(r'^fullscreen=true\b', text, re.M) and not re.search(r'^borderless_windowed_fullscreen=true\b', text, re.M))


def steps():
    """(key codes of the steps, does the player walk with them?) and not with the mouse; None: the file does not say."""
    text = settings()
    keys = re.findall(r'^move_(?:up|down|left|right)=([1-9]\d{0,2})\b', text, re.M)
    mode = re.search(r'^last_selected_KBM_input_mode=(\w+)', text, re.M) or re.search(r'^user_input_mode=(\w+)', text, re.M)
    return tuple(map(int, keys)), mode and mode[1].lower() == 'wasd'
