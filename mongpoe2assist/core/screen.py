"""The window of the game: where it is, whether the player is looking at it, and a picture of it.

Everything here only looks. The game is never touched: no handle to its process, no hook, no input sent to it.
"""
import ctypes
import struct
import time
from ctypes import wintypes
from typing import NamedTuple

import numpy as np

from . import capture

user32, gdi32, kernel32, shell32, dwmapi = (ctypes.WinDLL(n, use_last_error=True) for n in ('user32', 'gdi32', 'kernel32', 'shell32', 'dwmapi'))
TITLE = 'Path of Exile 2'
CLASS = 'POEWindowClass'
OTHERS = 'CabinetWClass', 'Chrome_WidgetWin_1', 'MozillaWindowClass', 'ConsoleWindowClass', 'CASCADIA_HOSTING_WINDOW_CLASS', 'Notepad'      # may show the same title
SRCCOPY = 0xCC0020
KEYS = {'alt': 0x12, 'ctrl': 0x11, 'shift': 0x10, 'capslock': 0x14, 'tab': 0x09, '`': 0xC0, 'mouse4': 0x05, 'mouse5': 0x06, 'insert': 0x2D, 'home': 0x24, 'end': 0x23,
        'pageup': 0x21, 'pagedown': 0x22, 'pause': 0x13, 'scrolllock': 0x91, **{f'f{n}': 0x6F + n for n in range(1, 13)},
        **{c: ord(c.upper()) for c in 'abcdefghijklmnopqrstuvwxyz0123456789'}}
CLICK, WALK, ROLL = 2 if user32.GetSystemMetrics(23) else 1, tuple(map(ord, 'WASD')), 0x20         # mouse buttons may be swapped for the left hand
MOVE = CLICK, *WALK, ROLL, 0x1B                 # these and Esc change what is on the screen
THROUGH = 0x80000 | 0x20                        # style of windows that clicks go through: they show something over others, like our prices
EACH = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def _declare():
    p, i = ctypes.c_void_p, ctypes.c_int
    for lib, name, back, args in (
            (user32, 'GetForegroundWindow', wintypes.HWND, ()), (user32, 'IsIconic', wintypes.BOOL, (wintypes.HWND,)),
            (user32, 'IsWindow', wintypes.BOOL, (wintypes.HWND,)), (user32, 'IsWindowVisible', wintypes.BOOL, (wintypes.HWND,)),
            (user32, 'FindWindowExW', wintypes.HWND, (wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR)),
            (user32, 'GetClassNameW', i, (wintypes.HWND, wintypes.LPWSTR, i)),
            (user32, 'GetClientRect', wintypes.BOOL, (wintypes.HWND, ctypes.POINTER(wintypes.RECT))),
            (user32, 'ClientToScreen', wintypes.BOOL, (wintypes.HWND, ctypes.POINTER(wintypes.POINT))),
            (user32, 'EnumWindows', wintypes.BOOL, (EACH, wintypes.LPARAM)), (user32, 'GetWindowLongPtrW', ctypes.c_ssize_t, (wintypes.HWND, i)),
            (dwmapi, 'DwmGetWindowAttribute', ctypes.c_long, (wintypes.HWND, wintypes.DWORD, p, wintypes.DWORD)),
            (user32, 'GetAsyncKeyState', ctypes.c_short, (i,)), (user32, 'GetCursorPos', wintypes.BOOL, (ctypes.POINTER(wintypes.POINT),)),
            (user32, 'GetDC', wintypes.HDC, (wintypes.HWND,)),
            (user32, 'ReleaseDC', i, (wintypes.HWND, wintypes.HDC)), (gdi32, 'CreateCompatibleDC', wintypes.HDC, (wintypes.HDC,)),
            (gdi32, 'SelectObject', wintypes.HGDIOBJ, (wintypes.HDC, wintypes.HGDIOBJ)), (gdi32, 'DeleteObject', wintypes.BOOL, (wintypes.HGDIOBJ,)),
            (gdi32, 'DeleteDC', wintypes.BOOL, (wintypes.HDC,)),
            (gdi32, 'CreateDIBSection', wintypes.HBITMAP, (wintypes.HDC, p, wintypes.UINT, ctypes.POINTER(p), wintypes.HANDLE, wintypes.DWORD)),
            (user32, 'CreateWindowExW', wintypes.HWND, (wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, i, i, i, i,
                                                        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, p)),
            (user32, 'DestroyWindow', wintypes.BOOL, (wintypes.HWND,)), (user32, 'RegisterRawInputDevices', wintypes.BOOL, (p, wintypes.UINT, wintypes.UINT)),
            (user32, 'PeekMessageW', wintypes.BOOL, (p, wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT)), (user32, 'DispatchMessageW', p, (p,)),
            (user32, 'GetRawInputData', wintypes.UINT, (p, wintypes.UINT, p, p, wintypes.UINT)),
            (kernel32, 'CreateMutexW', wintypes.HANDLE, (p, wintypes.BOOL, wintypes.LPCWSTR)), (kernel32, 'GetCurrentProcess', wintypes.HANDLE, ()),
            (kernel32, 'SetPriorityClass', wintypes.BOOL, (wintypes.HANDLE, wintypes.DWORD)), (kernel32, 'CloseHandle', wintypes.BOOL, (wintypes.HANDLE,)),
            (kernel32, 'GetCurrentThread', wintypes.HANDLE, ()), (kernel32, 'SetThreadPriority', wintypes.BOOL, (wintypes.HANDLE, i)),
            (gdi32, 'BitBlt', wintypes.BOOL, (wintypes.HDC, i, i, i, i, wintypes.HDC, i, i, wintypes.DWORD))):
        f = getattr(lib, name)
        f.restype, f.argtypes = back, args


_declare()


def real_pixels():
    """Ask Windows for true pixels on screens that are set to 125 % and more. Before any window is made."""
    user32.SetProcessDpiAwarenessContext.argtypes = (ctypes.c_void_p,)
    if not user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):       # per monitor, version 2
        user32.SetProcessDPIAware()


def running(name):
    """Is another copy of the program running? If not, this one is marked as the one that is, until it ends."""
    mark = kernel32.CreateMutexW(None, False, name)
    there = ctypes.get_last_error() in (5, 183)         # it existed before; 5: and belongs to a copy that runs as administrator
    if there and mark:
        kernel32.CloseHandle(mark)
    return there


def step_back():
    """The game comes first whenever the processor is busy: reading and planning wait for it. But not this thread, which draws: it has little to do, and a window that hangs behind helps nobody."""
    kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), 0x4000)         # below normal
    kernel32.SetThreadPriority(kernel32.GetCurrentThread(), 2)              # which makes this one like those of any other program


def exclusive():
    """Has a game taken the whole screen for itself (true Fullscreen)? Then no other window can be seen on it."""
    state = ctypes.c_int()
    return shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0 and state.value == 3


class Window(NamedTuple):
    hwnd: int
    x: int              # what the game draws on, without title bar and frame, in px of the desktop
    y: int
    w: int
    h: int


def _class(hwnd):
    b = ctypes.create_unicode_buffer(100)
    user32.GetClassNameW(hwnd, b, 100)
    return b.value


def _view(hwnd):
    r, p = wintypes.RECT(), wintypes.POINT()
    if user32.IsIconic(hwnd) or not user32.GetClientRect(hwnd, ctypes.byref(r)) or not user32.ClientToScreen(hwnd, ctypes.byref(p)):
        return None
    return Window(hwnd, p.x, p.y, r.right, r.bottom) if r.right >= 640 and r.bottom >= 480 else None


def _find():
    hwnd, spare = None, None
    while True:
        hwnd = user32.FindWindowExW(None, hwnd, None, TITLE)
        if not hwnd:
            return spare
        name = _class(hwnd)
        if name == CLASS:
            return hwnd
        if name not in OTHERS and user32.IsWindowVisible(hwnd):
            spare = spare or hwnd


def game():
    """The game's window, or None when it is not running or minimised."""
    hwnd = _find()
    return hwnd and _view(hwnd)


def minimised():
    """Is the game running, but minimised? Then there is no picture of it at all."""
    hwnd = _find()
    return bool(hwnd and user32.IsIconic(hwnd))


def in_front(window):
    return bool(window) and user32.GetForegroundWindow() == window.hwnd


def down(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def pointer():
    """Where the mouse pointer is, in px of the desktop."""
    p = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


class _Header(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('w', wintypes.LONG), ('h', wintypes.LONG), ('planes', wintypes.WORD), ('bits', wintypes.WORD),
                ('rest', wintypes.DWORD * 6)]


def grab(window):
    """What the screen shows inside a window: an array of BGR pixels. Raises OSError when Windows refuses."""
    x, y, w, h = window[1:]
    screen = user32.GetDC(None)
    memory = gdi32.CreateCompatibleDC(screen)
    pixels = ctypes.c_void_p()
    head = _Header(ctypes.sizeof(_Header), w, -h, 1, 32)
    bitmap = gdi32.CreateDIBSection(screen, ctypes.byref(head), 0, ctypes.byref(pixels), None, 0)
    try:
        if not bitmap:
            raise ctypes.WinError(ctypes.get_last_error())
        old = gdi32.SelectObject(memory, bitmap)
        done = gdi32.BitBlt(memory, 0, 0, w, h, screen, x, y, SRCCOPY)
        error = ctypes.get_last_error()
        gdi32.GdiFlush()
        out = np.ctypeslib.as_array(ctypes.cast(pixels, ctypes.POINTER(ctypes.c_uint8)), (h, w, 4))[:, :, :3].copy()
        gdi32.SelectObject(memory, old)
        if not done:
            raise ctypes.WinError(error)
        return out
    finally:
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memory)
        user32.ReleaseDC(None, screen)


def over(window):
    """[(x, y, w, h)] in px of its picture: where other windows lie over the game."""
    found, reached = [], []

    @EACH
    def each(hwnd, _):          # from the top one down
        if hwnd == window.hwnd:
            reached.append(True)
            return False
        if user32.IsWindowVisible(hwnd) and not user32.IsIconic(hwnd) and user32.GetWindowLongPtrW(hwnd, -20) & THROUGH != THROUGH:
            r, away = wintypes.RECT(), wintypes.DWORD()
            dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(away), 4)           # on another desktop, or an app that only seems to be closed
            if not away.value and dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)) == 0:
                x, y, right, bottom = max(r.left, window.x), max(r.top, window.y), min(r.right, window.x + window.w), min(r.bottom, window.y + window.h)
                if right - x > 2 and bottom - y > 2:
                    found.append((x - window.x, y - window.y, right - x, bottom - y))
        return True

    user32.EnumWindows(each, 0)
    return found if reached else []


def see(window):
    """A picture of the game and of nothing else. Where other windows lie over it, or it goes beyond the edge of the desktop, Windows is asked for the game's window alone."""
    x, y, w, h = map(user32.GetSystemMetrics, (76, 77, 78, 79))         # all screens together
    others = over(window)
    if others or window.x < x or window.y < y or window.x + window.w > x + w or window.y + window.h > y + h:
        try:
            return capture.picture(window)
        except OSError:         # an older Windows: then what others cover is left out, so that nothing of theirs is read
            pass
    img = grab(window)
    for x, y, w, h in others:
        img[y:y + h, x:x + w] = 0
    return img


class Wheel:
    """Tells whether the mouse wheel was turned, since the game may then have moved away under our tags, and whether something was clicked.

    Windows sends a copy of mouse events to a window of ours that nobody sees; the events themselves are not touched.
    To be used by one thread only.
    """
    INPUT, MOUSE_WHEEL, MOUSE_DOWN = 0xFF, 0x400, 0x1 | 0x4

    class _Device(ctypes.Structure):
        _fields_ = [('page', wintypes.USHORT), ('usage', wintypes.USHORT), ('flags', wintypes.DWORD), ('target', wintypes.HWND)]

    def __init__(self):
        self.hwnd = user32.CreateWindowExW(0, 'STATIC', None, 0, 0, 0, 0, 0, wintypes.HWND(-3), None, None, None)      # for messages only
        self._register(0x100, self.hwnd)        # also while another window is in front
        self.clicked = False

    def _register(self, flags, hwnd):
        user32.RegisterRawInputDevices(ctypes.byref(self._Device(1, 2, flags, hwnd)), 1, ctypes.sizeof(self._Device))

    def turned(self):
        """Was it turned since the last time? `clicked` says then whether the left or the right button went down, however short that was."""
        msg, flags = wintypes.MSG(), 0
        while user32.PeekMessageW(ctypes.byref(msg), self.hwnd, 0, 0, 1):
            if msg.message == self.INPUT:
                size, raw = wintypes.UINT(64), (ctypes.c_ubyte * 64)()
                if user32.GetRawInputData(msg.lParam, 0x10000003, raw, ctypes.byref(size), 24) not in (0, 0xFFFFFFFF):
                    flags |= int.from_bytes(bytes(raw[28:30]), 'little')
            user32.DispatchMessageW(ctypes.byref(msg))
        self.clicked = bool(flags & self.MOUSE_DOWN)
        return bool(flags & self.MOUSE_WHEEL)

    def close(self):
        self._register(1, None)                 # no more
        user32.DestroyWindow(self.hwnd)


class Pads:
    """Game controllers, asked about like the keys. Empty places are asked for only now and then, as Microsoft advises."""
    try:
        ask = staticmethod(ctypes.WinDLL('xinput1_4').XInputGetState)
    except OSError:
        ask = staticmethod(lambda n, raw: 1167)         # nothing there

    def __init__(self):
        self.there, self.again = (), 0.

    def used(self):
        """Is a button or trigger down on any of them, or the left stick pushed?"""
        now, out = time.monotonic(), False
        if now >= self.again:
            self.there, self.again = range(4), now + 5
        there, raw = [], (ctypes.c_ubyte * 16)()
        for n in self.there:
            if self.ask(n, raw) == 0:
                there.append(n)
                _, buttons, left, right, x, y, _, _ = struct.unpack('<IH2B4h', raw)
                out |= bool(buttons) or max(left, right) > 30 or max(abs(x), abs(y)) > 7849         # limits from XInput.h
        self.there = there
        return out


def black(img):
    """The game hides its picture in true Fullscreen mode: then there is nothing to read."""
    return int(img[::16, ::16].max()) < 6
