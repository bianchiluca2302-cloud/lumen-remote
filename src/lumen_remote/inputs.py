"""Iniezione di mouse e tastiera su Windows con SendInput."""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes as wt

from .config import in_service
from .desktop import DesktopFollower
from .keymap import lookup

IS_WINDOWS = sys.platform == "win32"

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0002, 0x0004
MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP = 0x0008, 0x0010
MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP = 0x0020, 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x1000

BUTTON_FLAGS = {
    "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
    "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
}

if IS_WINDOWS:
    ULONG_PTR = ctypes.c_size_t

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                    ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                    ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]

    class _UNION(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wt.DWORD), ("u", _UNION)]

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SetProcessDPIAware()  # coordinate in pixel reali
    user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    user32.SendInput.restype = wt.UINT
    user32.MapVirtualKeyW.argtypes = [wt.UINT, wt.UINT]
    user32.MapVirtualKeyW.restype = wt.UINT
    user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
    user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]


def cursor_pos() -> tuple[int, int]:
    if not IS_WINDOWS:
        return (0, 0)
    pt = wt.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def _send(inp) -> None:
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def _mouse(flags: int, data: int = 0) -> None:
    inp = INPUT(type=INPUT_MOUSE)
    inp.u.mi = MOUSEINPUT(0, 0, data & 0xFFFFFFFF, flags, 0, 0)
    _send(inp)


def _key(vk: int = 0, scan: int = 0, flags: int = 0) -> None:
    inp = INPUT(type=INPUT_KEYBOARD)
    inp.u.ki = KEYBDINPUT(vk, scan, flags, 0, 0)
    _send(inp)


class InputInjector:
    """Applica gli input del client e ricorda cosa e' premuto, per rilasciarlo se la sessione cade."""

    def __init__(self, follow_desktop: bool = False) -> None:
        self.held_keys: set[str] = set()
        self.held_buttons: set[str] = set()
        # Nel servizio: ogni input va al desktop che l'utente vede ora (anche login o UAC).
        self._follower = DesktopFollower() if follow_desktop else None

    def _sync(self) -> None:
        if self._follower:
            self._follower.sync()

    def sync_desktop(self) -> None:
        """Da chiamare anche prima di leggere il cursore, che vive sul desktop corrente."""
        self._sync()

    # ---------------------------------------------------------------- mouse

    def move_abs(self, x: int, y: int) -> None:
        self._sync()
        user32.SetCursorPos(int(x), int(y))

    def move_rel(self, dx: float, dy: float, bounds: tuple[int, int, int, int]) -> None:
        """bounds = (left, top, right, bottom) del monitor attivo."""
        self._sync()
        cx, cy = cursor_pos()
        left, top, right, bottom = bounds
        nx = min(max(cx + int(round(dx)), left), right - 1)
        ny = min(max(cy + int(round(dy)), top), bottom - 1)
        user32.SetCursorPos(nx, ny)

    def button(self, name: str, down: bool) -> None:
        flags = BUTTON_FLAGS.get(name)
        if not flags:
            return
        self._sync()
        _mouse(flags[0] if down else flags[1])
        if down:
            self.held_buttons.add(name)
        else:
            self.held_buttons.discard(name)

    def wheel(self, dx: float, dy: float) -> None:
        # Windows: valore positivo = verso l'alto. Il protocollo: dy positivo = verso il basso.
        self._sync()
        if dy:
            _mouse(MOUSEEVENTF_WHEEL, int(round(-dy * 120)))
        if dx:
            _mouse(MOUSEEVENTF_HWHEEL, int(round(dx * 120)))

    # ------------------------------------------------------------ tastiera

    def key(self, code: str, down: bool) -> bool:
        entry = lookup(code)
        if entry is None:
            return False
        vk, ext = entry
        self._sync()
        scan = user32.MapVirtualKeyW(vk, 0)
        flags = (KEYEVENTF_EXTENDEDKEY if ext else 0) | (0 if down else KEYEVENTF_KEYUP)
        _key(vk, scan, flags)
        if down:
            self.held_keys.add(code)
        else:
            self.held_keys.discard(code)
        return True

    def combo(self, codes: list[str]) -> None:
        pressed = []
        for c in codes:
            if self.key(c, True):
                pressed.append(c)
        for c in reversed(pressed):
            self.key(c, False)

    def text(self, s: str) -> None:
        self._sync()
        for ch in s[:2000]:
            if ch == "\n":
                self.combo(["Enter"])
            elif ch == "\t":
                self.combo(["Tab"])
            else:
                data = ch.encode("utf-16-le")
                for i in range(0, len(data), 2):
                    unit = int.from_bytes(data[i:i + 2], "little")
                    _key(0, unit, KEYEVENTF_UNICODE)
                    _key(0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)

    def release_all(self) -> None:
        for c in list(self.held_keys):
            self.key(c, False)
        for b in list(self.held_buttons):
            self.button(b, False)

    @staticmethod
    def sas_available() -> bool:
        """Ctrl+Alt+Canc: possibile solo con il servizio (il processo nella sessione dell'utente
        chiede al servizio, che gira in sessione 0, di chiamare SendSAS)."""
        return IS_WINDOWS and in_service()

    @staticmethod
    def send_sas() -> bool:
        if not InputInjector.sas_available():
            return False
        return request_sas()

    def close(self) -> None:
        if self._follower:
            self._follower.close()


# Evento con cui il processo nella sessione dell'utente chiede al servizio di inviare Ctrl+Alt+Canc.
SAS_EVENT = "Global\\LumenSAS"
EVENT_MODIFY_STATE = 0x0002


def request_sas() -> bool:
    if not IS_WINDOWS:
        return False
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenEventW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
    kernel32.OpenEventW.restype = ctypes.c_void_p
    kernel32.SetEvent.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel32.OpenEventW(EVENT_MODIFY_STATE, False, SAS_EVENT)
    if not handle:
        return False
    try:
        return bool(kernel32.SetEvent(handle))
    finally:
        kernel32.CloseHandle(handle)
