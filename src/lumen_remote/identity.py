"""Identita' per le operazioni sui file.

Nel servizio il processo gira come SYSTEM, che puo' leggere e scrivere quasi tutto il disco. Chi si
collega dal telefono non deve avere piu' poteri dell'utente seduto al PC: finche' un thread esegue
operazioni sui file dentro `as_console_user()`, Windows le valuta con i diritti dell'utente che ha
effettuato l'accesso alla console, non con quelli di SYSTEM. Fuori dal servizio non cambia nulla.
"""

from __future__ import annotations

import ctypes
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from ctypes import wintypes as wt

from .config import in_service

IS_WINDOWS = sys.platform == "win32"
NO_SESSION = 0xFFFFFFFF


class NoConsoleUser(Exception):
    """Nessun utente ha effettuato l'accesso (siamo alla schermata di accesso di Windows)."""


if IS_WINDOWS:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    wtsapi32 = ctypes.WinDLL("wtsapi32", use_last_error=True)
    userenv = ctypes.WinDLL("userenv", use_last_error=True)
    kernel32.WTSGetActiveConsoleSessionId.restype = wt.DWORD
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    wtsapi32.WTSQueryUserToken.argtypes = [wt.ULONG, ctypes.POINTER(ctypes.c_void_p)]
    wtsapi32.WTSQueryUserToken.restype = wt.BOOL
    advapi32.ImpersonateLoggedOnUser.argtypes = [ctypes.c_void_p]
    advapi32.ImpersonateLoggedOnUser.restype = wt.BOOL
    advapi32.RevertToSelf.restype = wt.BOOL
    userenv.GetUserProfileDirectoryW.argtypes = [ctypes.c_void_p, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
    userenv.GetUserProfileDirectoryW.restype = wt.BOOL


def _profile_dir(token) -> str | None:
    size = wt.DWORD(1024)
    buf = ctypes.create_unicode_buffer(size.value)
    if userenv.GetUserProfileDirectoryW(token, buf, ctypes.byref(size)):
        return buf.value
    return None


@contextmanager
def as_console_user() -> Iterator[str | None]:
    """Esegue il blocco con i diritti dell'utente della console. Fornisce la cartella del suo profilo
    (None se non e' nel servizio). Solleva NoConsoleUser se nessuno ha fatto l'accesso."""
    if not (IS_WINDOWS and in_service()):
        yield None
        return
    session = kernel32.WTSGetActiveConsoleSessionId()
    token = ctypes.c_void_p()
    if session == NO_SESSION or not wtsapi32.WTSQueryUserToken(session, ctypes.byref(token)):
        raise NoConsoleUser()
    try:
        home = _profile_dir(token)
        if not advapi32.ImpersonateLoggedOnUser(token):
            raise OSError(ctypes.get_last_error(), "impersonazione dell'utente non riuscita")
        try:
            yield home
        finally:
            advapi32.RevertToSelf()
    finally:
        kernel32.CloseHandle(token)
