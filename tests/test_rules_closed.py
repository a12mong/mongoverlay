"""What tests/test_rules.py cannot see, because a list of what is forbidden never ends: here stands all that is in use.

Whoever adds something new has to look at what it does, and then writes it down here.
"""
import ast
import ctypes
import re
import unittest

from .test_rules import CODE, given, strings, where

# another name here is another way to keys, memory, the screen or the internet: look at what it does before it is added
IMPORTS = set('argparse base64 collections colorsys concurrent.futures copy csv ctypes cv2 dataclasses functools gzip hashlib html http.client io itertools json math mongpoe2assist.app numpy onnxruntime os pathlib queue random rapidfuzz '
              'rapidfuzz.distance re shutil ssl struct subprocess sys threading time tkinter traceback typing unicodedata urllib.parse uuid wave webbrowser winsound zipfile zlib'.split())
# the functions of Windows that are called, whether as user32.Name or by their name as a text
CALLS = set('BitBlt ClientToScreen CloseClipboard CloseHandle CoTaskMemFree CreateCompatibleDC CreateDIBSection CreateMutexW CreateWindowExW DeleteDC DeleteObject DestroyWindow DispatchMessageW DwmGetWindowAttribute '
            'DwmSetWindowAttribute EnumWindows FindWindowExW GdiFlush GetAsyncKeyState GetClassNameW GetClientRect GetClipboardData GetClipboardOwner GetClipboardSequenceNumber GetCurrentProcess GetCurrentThread GetCursorPos GetDC '
            'GetForegroundWindow GetParent GetRawInputData GetSystemMetrics GetWindowLongPtrW GetWindowThreadProcessId GlobalLock GlobalSize GlobalUnlock IsIconic IsWindow IsWindowVisible MessageBoxW OpenClipboard PeekMessageW '
            'RegisterClipboardFormatW RegisterRawInputDevices ReleaseDC SHGetKnownFolderPath SHQueryUserNotificationState SelectObject SetCurrentProcessExplicitAppUserModelID SetPriorityClass SetProcessDPIAware '
            'SetProcessDpiAwarenessContext SetThreadPriority SetWindowLongPtrW SetWindowPos ShowWindow'.split())
LIBRARIES = 'user32', 'gdi32', 'kernel32', 'ntdll', 'shell32', 'advapi32', 'ole32', 'dwmapi', 'psapi', 'win32u', 'wininet', 'winhttp', 'ws2_32'


def nodes(kind):
    return [(f, n) for f, text in CODE.items() for n in ast.walk(ast.parse(text)) if isinstance(n, kind)]


class Closed(unittest.TestCase):
    def test_what_is_brought_in(self):
        found = {a.name for _, n in nodes(ast.Import) for a in n.names} | {n.module for _, n in nodes(ast.ImportFrom) if not n.level}
        self.assertEqual((found - IMPORTS, IMPORTS - found), (set(), set()))

    def test_what_windows_is_asked(self):
        libraries = [ctypes.WinDLL(name) for name in LIBRARIES]
        words = {n.attr for _, n in nodes(ast.Attribute)} | {s for s in strings() if s.isidentifier()}
        self.assertEqual({w for w in words if w[0].isupper() and any(hasattr(lib, w) for lib in libraries)} - CALLS, {'SetTextColor'})         # a word of loot filters, too
        self.assertEqual((where(r'self\._Device\('), where(r'self\._Device\(1, 2, flags, hwnd\)')), ({'core/screen.py': 1},) * 2)            # 2 is the mouse, 6 would be the keyboard

    def test_what_is_started(self):
        self.assertEqual(where(r'\b(?:subprocess\.\w+|os\.(?:system|popen|startfile|exec\w+|spawn\w+))\('), {'app.py': 3, 'brain/models.py': 3})
        self.assertEqual(where(r'\bwebbrowser\.\w+\('), {'app.py': 2})
        self.assertEqual(given('startfile') | given('Popen') | {x for x in given('run') if x[0] == 'brain/models.py'},
                         {('app.py', 'paths.folder()'), ('app.py', 'f'), ('app.py', "['notepad', paths.HOME / LICENCES]"), ('brain/models.py', '[*command, *args]'), ('brain/models.py', "[*command, 'auth', 'status']"),
                          ('brain/models.py', "['taskkill', '/F', '/T', '/PID', str(p.pid)]")})

    def test_which_libraries_are_loaded(self):
        """Only parts of Windows: any other library could press keys or play a controller, and the test above does not know its functions."""
        self.assertEqual(where(r"\b(?:CDLL|OleDLL|PyDLL|LoadLibrary\w*|cdll|oledll|pydll)\b"), {})
        self.assertEqual({ast.literal_eval(name) for _, name in given('WinDLL') if name != 'n'} | {n.attr for _, n in nodes(ast.Attribute) if ast.unparse(n.value) == 'ctypes.windll'},
                         {'combase', 'd3d11', 'dwmapi', 'kernel32', 'ole32', 'shell32', 'user32', 'xinput1_4'})
        self.assertEqual(where(r"WinDLL\(n, use_last_error=True\) for n in \('user32', 'gdi32', 'kernel32', 'shell32', 'dwmapi'\)"), {'core/screen.py': 1})

    def test_every_look_hangs_on_a_press(self):
        self.assertEqual((where(r'\.press\('), where(r"put\(\('look', "), where(r'self\._look\(')), ({'overlay/engine.py': 1},) * 3)
        self.assertEqual(where(r'\.craft_paste\('), {'ui/craft.py': 2})            # the button, and Ctrl+V
        self.assertEqual(where(r'\bscreen\.down\b'), {'overlay/engine.py': 11})         # the keys for a look, those of the copy key, what moves the view, and while prices stand on a stash the keys that open something over it

    def test_where_files_are_written(self):
        self.assertEqual(where(r"write_text|write_bytes|\bos\.open\(|\bopen\([^)]*'[wax]b?'|shutil\.(?:copy|move)"), {'app.py': 1, 'core/paths.py': 2, 'core/sound.py': 1})
        self.assertEqual(where(r'\blootfilter\.(?:files|used)\b'), {'ui/window.py': 1})          # the names of the filters, for a list: who has the files themselves could write to them, by paths.save() too


if __name__ == '__main__':
    unittest.main()
