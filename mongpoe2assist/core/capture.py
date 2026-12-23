"""A picture of one window alone, whatever lies over it.

Windows has this since version 1903 for programs that record the screen (Windows.Graphics.Capture).  The picture comes from the
part of Windows that puts all windows together: the game is not asked for it and gets no message.  There is none of a
minimised window.  On Windows 10 a yellow line around the window shows for a moment that it is being looked at.

All of it is plain COM: _call(object, number of the method, ...), with the numbers and the marks from the Windows SDK.
"""
import ctypes
import functools
import time
import uuid
from ctypes import POINTER, byref, c_int, c_void_p, wintypes

import numpy as np

UINT, PP = wintypes.UINT, POINTER(c_void_p)
BGRA, STAGING, CPU_READ = 87, 3, 0x20000
FRAME = 9               # DWMWA_EXTENDED_FRAME_BOUNDS: the window as it is seen, without the room for its shadow


class _Guid(ctypes.Structure):
    _fields_ = [('raw', ctypes.c_ubyte * 16)]


class _Size(ctypes.Structure):
    _fields_ = [('w', c_int), ('h', c_int)]


class _Texture(ctypes.Structure):
    _fields_ = [(n, UINT) for n in ('w', 'h', 'mips', 'array', 'format', 'samples', 'quality', 'usage', 'bind', 'cpu', 'misc')]


class _Mapped(ctypes.Structure):
    _fields_ = [('data', c_void_p), ('row', UINT), ('depth', UINT)]


def _guid(text):
    return _Guid.from_buffer_copy(uuid.UUID(text).bytes_le)


ITEMS, ITEM = _guid('3628E81B-3CAC-4C60-B7F4-23CE0E0C3356'), _guid('79C3F95B-31F7-4EC2-A464-632EF5D30760')         # IGraphicsCaptureItemInterop, IGraphicsCaptureItem
POOLS, DEVICE = _guid('589B103F-6BBC-5DF5-A991-02E28B3B66D5'), _guid('A37624AB-8D5F-4650-9D3E-9EAE3D9BC670')       # IDirect3D11CaptureFramePoolStatics2, IDirect3DDevice
NO_POINTER, NO_LINE = _guid('2C39AE40-7D2E-5044-804E-8B6799D4CF9E'), _guid('F2CDD966-22AE-5EA1-9596-3A289344C3BE')           # IGraphicsCaptureSession2 and 3
CLOSABLE, ACCESS = _guid('30D5A829-7FA4-4026-83BB-D75BAE4EA99E'), _guid('A9B3D012-3DF2-4EE3-B8D1-8695F457D3C1')    # IClosable, IDirect3DDxgiInterfaceAccess
TEXTURE, DXGI = _guid('6F15AAF2-D208-4E89-9AB4-489535D34F9C'), _guid('54EC77FA-1377-44E6-8C32-88FD5F44C84C')       # ID3D11Texture2D, IDXGIDevice


@functools.cache
def _windows():
    """The parts of Windows this needs. Raises OSError when they are missing."""
    combase, d3d11, dwmapi = ctypes.WinDLL('combase'), ctypes.WinDLL('d3d11'), ctypes.WinDLL('dwmapi')
    try:
        for f, args in ((combase.WindowsCreateString, (wintypes.LPCWSTR, UINT, PP)), (combase.WindowsDeleteString, (c_void_p,)), (combase.RoGetActivationFactory, (c_void_p, POINTER(_Guid), PP)),
                        (d3d11.D3D11CreateDevice, (c_void_p, c_int, c_void_p, UINT, c_void_p, UINT, UINT, PP, c_void_p, PP)), (d3d11.CreateDirect3D11DeviceFromDXGIDevice, (c_void_p, PP)),
                        (dwmapi.DwmGetWindowAttribute, (wintypes.HWND, wintypes.DWORD, c_void_p, wintypes.DWORD))):
            f.argtypes, f.restype = args, ctypes.HRESULT            # a bad one becomes an OSError
    except AttributeError as e:         # an older Windows
        raise OSError(str(e)) from e
    return combase, d3d11, dwmapi


def _call(this, n, *args, types=(), back=ctypes.HRESULT):
    """Method number n of a COM object."""
    table = ctypes.cast(this, POINTER(PP)).contents
    return ctypes.WINFUNCTYPE(back, c_void_p, *types)(table[n])(this, *args)


class Camera:
    """Takes pictures of one window. The device and the item are kept for the next one: that is faster, and Windows does not clean up after itself when these are made anew each time. What records is not."""

    def __init__(self, hwnd):
        self.hwnd, self.made = hwnd, []
        combase, d3d11, _ = _windows()
        combase.RoInitialize(1)             # it does no harm when this thread has done so before
        try:
            self.device, self.context = c_void_p(), c_void_p()
            d3d11.D3D11CreateDevice(None, 1, None, 0x20, None, 0, 7, byref(self.device), None, byref(self.context))
            self.made += self.device, self.context
            self.ours = self._ask(self._new(d3d11.CreateDirect3D11DeviceFromDXGIDevice, self._ask(self.device, DXGI)), DEVICE)
            self.item = self._new(lambda out: _call(self._factory('GraphicsCaptureItem', ITEMS), 3, hwnd, byref(ITEM), out, types=(wintypes.HWND, POINTER(_Guid), PP)))
            self.pools = self._factory('Direct3D11CaptureFramePool', POOLS)
        except OSError:
            self.close()
            raise

    def _new(self, f, *args):
        out = c_void_p()
        f(*args, byref(out))
        self.made.append(out)
        return out

    def _ask(self, this, mark):
        """Another side of the same object."""
        return self._new(lambda out: _call(this, 0, byref(mark), out, types=(POINTER(_Guid), PP)))

    def _factory(self, name, mark):
        combase, s, name = _windows()[0], c_void_p(), 'Windows.Graphics.Capture.' + name
        combase.WindowsCreateString(name, len(name), byref(s))
        try:
            return self._new(combase.RoGetActivationFactory, s, byref(mark))
        finally:
            combase.WindowsDeleteString(s)

    def _back(self, keep=0):
        """Give back what was made last."""
        while len(self.made) > keep:
            _call(self.made.pop(), 2, back=wintypes.ULONG)

    def close(self):
        self._back()

    def shoot(self, wait):
        """The whole window with its frame. Raises OSError when nothing comes."""
        keep, size, end = len(self.made), _Size(), time.perf_counter() + wait
        open_ = []              # what has to be closed besides, or it goes on recording
        try:
            _call(self.item, 7, byref(size), types=(POINTER(_Size),))
            pool = self._new(lambda out: _call(self.pools, 6, self.ours, BGRA, 1, size, out, types=(c_void_p, c_int, c_int, _Size, PP)))
            open_.append(pool)
            session = self._new(lambda out: _call(pool, 10, self.item, out, types=(c_void_p, PP)))
            open_.append(session)
            for mark in NO_POINTER, NO_LINE:            # not every Windows can leave these out
                try:
                    _call(self._ask(session, mark), 7, 0, types=(ctypes.c_ubyte,))
                except OSError:
                    pass
            _call(session, 6)
            frame = c_void_p()
            while not frame:
                if time.perf_counter() > end:
                    raise OSError('no picture of the window came')
                time.sleep(.002)
                _call(pool, 7, byref(frame), types=(PP,))
            self.made.append(frame)
            open_.append(frame)
            surface = self._ask(self._new(lambda out: _call(frame, 6, out, types=(PP,))), ACCESS)
            return self._pixels(self._new(lambda out: _call(surface, 3, byref(TEXTURE), out, types=(POINTER(_Guid), PP))))
        finally:
            for this in reversed(open_):
                _call(self._ask(this, CLOSABLE), 6)
            self._back(keep)

    def _pixels(self, texture):
        """A texture of the graphics card as an array."""
        d, m = _Texture(), _Mapped()
        _call(texture, 10, byref(d), types=(POINTER(_Texture),), back=None)
        d.usage, d.bind, d.cpu, d.misc = STAGING, 0, CPU_READ, 0
        copy = self._new(lambda out: _call(self.device, 5, byref(d), None, out, types=(POINTER(_Texture), c_void_p, PP)))
        _call(self.context, 47, copy, texture, types=(c_void_p, c_void_p), back=None)
        _call(self.context, 14, copy, 0, 1, 0, byref(m), types=(c_void_p, UINT, c_int, UINT, POINTER(_Mapped)))
        try:
            return np.ctypeslib.as_array(ctypes.cast(m.data, POINTER(ctypes.c_ubyte)), (d.h, m.row))[:, :4 * d.w].reshape(d.h, d.w, 4)[:, :, :3].copy()
        finally:
            _call(self.context, 15, copy, 0, types=(c_void_p, UINT), back=None)


_camera = None


def ready(window):
    """Have at hand what pictures of a window need: that takes half a second, and Windows may refuse a window that is new. Nothing is looked at yet. Raises OSError."""
    global _camera
    if not _camera or _camera.hwnd != window.hwnd:
        old, _camera = _camera, None
        if old:
            old.close()
        _camera = Camera(window.hwnd)


def picture(window, wait=1.):
    """What the game draws, as an array of BGR pixels. window: a screen.Window. To be used by one thread at a time. Raises OSError when Windows refuses or nothing comes."""
    global _camera
    img = None
    while img is None:
        fresh = not _camera or _camera.hwnd != window.hwnd
        ready(window)
        try:
            img = _camera.shoot(wait)
        except OSError:                 # the graphics card may have been reset since last time: then a new one does it
            _camera.close()
            _camera = None
            if fresh:
                raise
    r = wintypes.RECT()
    _windows()[2].DwmGetWindowAttribute(window.hwnd, FRAME, byref(r), ctypes.sizeof(r))
    x, y = window.x - r.left, window.y - r.top
    part, out = img[max(0, y):y + window.h, max(0, x):x + window.w], np.zeros((window.h, window.w, 3), np.uint8)
    out[:part.shape[0], :part.shape[1]] = part          # when the window has just changed there is less: no second picture is taken for the same press
    return out
