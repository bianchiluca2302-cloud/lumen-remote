"""Tiene in RAM la memoria del server.

Quando il PC e' a corto di RAM Windows sposta nel file di paging i processi fermi. Se quel file sta su un
disco meccanico occupato, alla prima richiesta il server impiega molti secondi a rispondere e il telefono
resta su una pagina bianca. Chiedere un minimo garantito evita che succeda.
"""

from __future__ import annotations

import ctypes
import logging
import sys

log = logging.getLogger("lumen.memory")

MIN_BYTES = 96 * 1024 * 1024
MAX_BYTES = 512 * 1024 * 1024       # solo indicativo: il limite massimo rigido e' disattivato
HARDWS_MIN_ENABLE = 0x1
HARDWS_MAX_DISABLE = 0x8


def keep_in_ram() -> bool:
    """Chiede a Windows di non togliere dalla RAM i primi MIN_BYTES del processo. False se non riesce."""
    if sys.platform != "win32":
        return False
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    fn = k32.SetProcessWorkingSetSizeEx
    fn.argtypes = [wintypes.HANDLE, ctypes.c_size_t, ctypes.c_size_t, wintypes.DWORD]
    fn.restype = wintypes.BOOL
    if fn(k32.GetCurrentProcess(), MIN_BYTES, MAX_BYTES, HARDWS_MIN_ENABLE | HARDWS_MAX_DISABLE):
        return True
    log.warning("memoria minima in RAM non riservata (errore %d)", ctypes.get_last_error())
    return False
