"""Segue il desktop di input di Windows.

Windows ha piu' "desktop" nella stessa sessione: quello dell'utente (`Default`) e quello protetto
(`Winlogon`) che mostra la schermata di accesso, il blocco e le richieste UAC. Un thread vede solo il
desktop a cui e' collegato: per catturare e controllare anche quello protetto bisogna ricollegarlo
ogni volta che il desktop di input cambia. Serve girare come SYSTEM; da utente normale l'apertura del
desktop protetto viene negata e tutto resta com'e'.
"""

from __future__ import annotations

import ctypes
import sys
import time
from ctypes import wintypes as wt

IS_WINDOWS = sys.platform == "win32"
GENERIC_ALL = 0x10000000
UOI_NAME = 2

if IS_WINDOWS:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.OpenInputDesktop.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    user32.OpenInputDesktop.restype = ctypes.c_void_p
    user32.SetThreadDesktop.argtypes = [ctypes.c_void_p]
    user32.SetThreadDesktop.restype = wt.BOOL
    user32.CloseDesktop.argtypes = [ctypes.c_void_p]
    user32.CloseDesktop.restype = wt.BOOL
    user32.GetUserObjectInformationW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p,
                                                 wt.DWORD, ctypes.POINTER(wt.DWORD)]
    user32.GetUserObjectInformationW.restype = wt.BOOL


def _desktop_name(handle) -> str:
    buf = ctypes.create_unicode_buffer(256)
    needed = wt.DWORD()
    if user32.GetUserObjectInformationW(handle, UOI_NAME, buf, ctypes.sizeof(buf), ctypes.byref(needed)):
        return buf.value
    return ""


class DesktopFollower:
    """Un'istanza per thread: ricollega il thread chiamante al desktop di input corrente."""

    def __init__(self, min_interval: float = 0.0):
        self.name: str | None = None
        self._handle = None
        self._min_interval = min_interval
        self._last = 0.0

    def sync(self, force: bool = False) -> bool:
        """Ritorna True se il thread e' stato spostato su un desktop diverso."""
        if not IS_WINDOWS:
            return False
        now = time.monotonic()
        if not force and now - self._last < self._min_interval:
            return False
        self._last = now
        handle = user32.OpenInputDesktop(0, False, GENERIC_ALL)
        if not handle:  # transizione in corso o accesso negato (utente normale su Winlogon)
            return False
        name = _desktop_name(handle)
        if name == self.name:
            user32.CloseDesktop(handle)
            return False
        if not user32.SetThreadDesktop(handle):
            user32.CloseDesktop(handle)
            return False
        old, self._handle, self.name = self._handle, handle, name
        if old:
            user32.CloseDesktop(old)
        return True

    @property
    def secure(self) -> bool:
        """True se il desktop attuale e' quello protetto (login, blocco, UAC)."""
        return (self.name or "").lower() not in ("", "default")

    def close(self) -> None:
        if self._handle:
            user32.CloseDesktop(self._handle)
            self._handle = None
