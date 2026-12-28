import subprocess
import sys

import pytest

# In un processo a parte: il minimo riservato resterebbe a tutta la sessione di test.
CODE = """
import ctypes
from ctypes import wintypes as w
from lumen_remote import memory
assert memory.keep_in_ram()
k = ctypes.WinDLL("kernel32")
k.GetCurrentProcess.restype = w.HANDLE
lo, hi, flags = ctypes.c_size_t(), ctypes.c_size_t(), w.DWORD()
get = k.GetProcessWorkingSetSizeEx
get.argtypes = [w.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
assert get(k.GetCurrentProcess(), ctypes.byref(lo), ctypes.byref(hi), ctypes.byref(flags))
assert lo.value == memory.MIN_BYTES
assert flags.value & memory.HARDWS_MIN_ENABLE
"""


@pytest.mark.skipif(sys.platform != "win32", reason="solo Windows")
def test_keep_in_ram_reserves_minimum():
    r = subprocess.run([sys.executable, "-c", CODE], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
