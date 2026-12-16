"""Copia della password rileggibile dal PC (`lumen password --show`).

La configurazione contiene solo l'hash. Per poter rivedere la password, una copia viene cifrata con
DPAPI di Windows nel profilo dell'utente: solo quell'account Windows, su questo PC, puo' decifrarla.
Il file non viene mai copiato nella configurazione del servizio.
"""

from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes
from pathlib import Path

from .config import CONFIG_ENV, user_dir

FILE_NAME = "password.dpapi"
_ENTROPY = b"LumenRemote/password/v1"


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes) -> tuple[_Blob, ctypes.Array]:
    buf = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def _call(fn_name: str, data: bytes) -> bytes:
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    src, _keep1 = _blob(data)
    ent, _keep2 = _blob(_ENTROPY)
    out = _Blob()
    fn = getattr(crypt32, fn_name)
    ui_forbidden = 0x1
    if fn_name == "CryptProtectData":
        ok = fn(ctypes.byref(src), "Lumen Remote", ctypes.byref(ent), None, None, ui_forbidden, ctypes.byref(out))
    else:
        ok = fn(ctypes.byref(src), None, ctypes.byref(ent), None, None, ui_forbidden, ctypes.byref(out))
    if not ok:
        raise OSError(ctypes.GetLastError(), f"{fn_name} non riuscita")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def available() -> bool:
    return sys.platform == "win32"


def path() -> Path:
    base = Path(os.environ[CONFIG_ENV]) if os.environ.get(CONFIG_ENV) else user_dir()
    return base / FILE_NAME


def remember(password: str) -> bool:
    """Salva la copia cifrata. Ritorna False se non e' possibile (non Windows o errore DPAPI)."""
    if not available():
        return False
    try:
        data = _call("CryptProtectData", password.encode("utf-8"))
        p = path()
        tmp = p.with_suffix(".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, p)
        return True
    except OSError:
        return False


def recall() -> str | None:
    """La password salvata, oppure None se non c'e' o non e' decifrabile da questo account."""
    if not available():
        return None
    p = path()
    if not p.exists():
        return None
    try:
        return _call("CryptUnprotectData", p.read_bytes()).decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def forget() -> None:
    try:
        path().unlink(missing_ok=True)
    except OSError:
        pass
