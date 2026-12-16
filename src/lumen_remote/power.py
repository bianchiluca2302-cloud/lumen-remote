"""Azioni di alimentazione del PC."""

from __future__ import annotations

import ctypes
import subprocess
import sys

ACTIONS = ("lock", "sleep", "restart", "shutdown", "logoff")
_NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW


def perform(action: str) -> bool:
    """Esegue l'azione. Riavvio e spegnimento partono dopo 3 secondi, cosi' la risposta HTTP arriva."""
    if sys.platform != "win32" or action not in ACTIONS:
        return False
    if action == "lock":
        return bool(ctypes.windll.user32.LockWorkStation())
    if action == "sleep":
        powrprof = ctypes.WinDLL("powrprof")
        return bool(powrprof.SetSuspendState(False, False, False))
    args = {
        "restart": ["shutdown", "/r", "/t", "3"],
        "shutdown": ["shutdown", "/s", "/t", "3"],
        "logoff": ["shutdown", "/l"],
    }[action]
    subprocess.Popen(args, creationflags=_NO_WINDOW)
    return True
