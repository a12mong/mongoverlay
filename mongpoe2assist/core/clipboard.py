"""What is on the clipboard: a picture (Win+Shift+S) or text.

It is looked at when the player pastes, and once for each press of the game's own copy key (see overlay/engine.py).
"""
import ctypes
import struct
import time
from ctypes import wintypes

import cv2
import numpy as np

user32, kernel32 = ctypes.WinDLL('user32', use_last_error=True), ctypes.WinDLL('kernel32', use_last_error=True)
TEXT, DIB = 13, 8
LARGEST = 200_000_000           # bytes
LONGEST = 20_000                # letters of a text that is read for the copy key: an item has one or two thousand

user32.OpenClipboard.argtypes = (wintypes.HWND,)
user32.GetClipboardSequenceNumber.restype, user32.GetClipboardSequenceNumber.argtypes = wintypes.DWORD, ()
user32.GetClipboardOwner.restype, user32.GetClipboardOwner.argtypes = wintypes.HWND, ()
user32.GetWindowThreadProcessId.restype, user32.GetWindowThreadProcessId.argtypes = wintypes.DWORD, (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
user32.GetClipboardData.restype, user32.GetClipboardData.argtypes = wintypes.HANDLE, (wintypes.UINT,)
user32.RegisterClipboardFormatW.argtypes = (wintypes.LPCWSTR,)
kernel32.GlobalLock.restype, kernel32.GlobalLock.argtypes = ctypes.c_void_p, (wintypes.HGLOBAL,)
kernel32.GlobalUnlock.argtypes = (wintypes.HGLOBAL,)
kernel32.GlobalSize.restype, kernel32.GlobalSize.argtypes = ctypes.c_size_t, (wintypes.HGLOBAL,)


def _raw(kind, most=LARGEST):
    h = user32.GetClipboardData(kind)
    size = kernel32.GlobalSize(h) if h else 0
    p = kernel32.GlobalLock(h) if 0 < size <= LARGEST else None
    if not p:
        return b''
    try:
        return ctypes.string_at(p, min(size, most))
    finally:
        kernel32.GlobalUnlock(h)


def counter():
    """Windows counts the changes of the clipboard: this tells that there is something new, and nothing of what it is."""
    return user32.GetClipboardSequenceNumber()


def _process(hwnd):
    pid = wintypes.DWORD()
    return pid.value if hwnd and user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)) else 0


def put_by(hwnd):
    """Has the program of this window put there what is on the clipboard now? None: Windows does not know who has."""
    who = _process(user32.GetClipboardOwner())
    return who == _process(hwnd) if who else None


def _open(tries=10):
    """Another program may have the clipboard open at this moment, so it is tried for a tenth of a second. As long as it does not open nothing of it is read: this is no second look."""
    while not user32.OpenClipboard(None):
        tries -= 1
        if tries < 1:
            return False
        time.sleep(.01)
    return True


def text():
    """The text on the clipboard and nothing else, '' when there is none; None: another program keeps the clipboard open."""
    if not _open():
        return None
    try:
        return _raw(TEXT, 2 * LONGEST).decode('utf-16-le', 'replace').split('\0')[0]
    finally:
        user32.CloseClipboard()


def picture(dib):
    """BGR picture from the bytes of a device independent bitmap, or None. Only what Windows makes itself: 24 or 32 bits, not packed."""
    if len(dib) < 40:
        return None
    head, w, h, _, bits, packing, _, _, _, used, _ = struct.unpack_from('<IiiHHIIiiII', dib)
    start, line = head + 4 * used + (12 if packing == 3 and head == 40 else 0), (w * bits + 31) // 32 * 4
    if bits not in (24, 32) or packing not in (0, 3) or not (0 < w <= 20000 and 0 < abs(h) <= 20000) or start + line * abs(h) > len(dib):
        return None
    img = np.frombuffer(dib, np.uint8, line * abs(h), start).reshape(abs(h), line)[:, :w * bits // 8].reshape(abs(h), w, bits // 8)[:, :, :3]
    return (img[::-1] if h > 0 else img).copy()         # the lines stand upside down, as a rule


def read():
    """('picture', BGR) or ('text', str), or None when there is neither."""
    if not _open():
        return None
    try:
        png = _raw(user32.RegisterClipboardFormatW('PNG'))
        img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR) if png else None
        if img is None:
            img = picture(_raw(DIB))
        if img is not None:
            return 'picture', img
        text = _raw(TEXT).decode('utf-16-le', 'replace').split('\0')[0]
        return ('text', text) if text.strip() else None
    finally:
        user32.CloseClipboard()
