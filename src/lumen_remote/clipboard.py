"""Appunti di Windows (solo testo) via ctypes."""

from __future__ import annotations

import ctypes
import sys
import time
from ctypes import wintypes as wt

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
MAX_CLIP_CHARS = 1_000_000

if sys.platform == "win32":
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.OpenClipboard.argtypes = [wt.HWND]
    user32.OpenClipboard.restype = wt.BOOL
    user32.CloseClipboard.restype = wt.BOOL
    user32.EmptyClipboard.restype = wt.BOOL
    user32.GetClipboardData.argtypes = [wt.UINT]
    user32.GetClipboardData.restype = ctypes.c_void_p
    user32.SetClipboardData.argtypes = [wt.UINT, ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p
    user32.IsClipboardFormatAvailable.argtypes = [wt.UINT]
    user32.GetClipboardSequenceNumber.restype = wt.DWORD
    kernel32.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalSize.argtypes = [ctypes.c_void_p]
    kernel32.GlobalSize.restype = ctypes.c_size_t


def _open(retries: int = 8) -> bool:
    for _ in range(retries):
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.01)
    return False


def sequence() -> int:
    if sys.platform != "win32":
        return 0
    return int(user32.GetClipboardSequenceNumber())


def get_text() -> str | None:
    if sys.platform != "win32" or not _open():
        return None
    try:
        if not user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            return None
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return None
        try:
            max_chars = kernel32.GlobalSize(handle) // 2
            text = ctypes.wstring_at(ptr, max_chars)
        finally:
            kernel32.GlobalUnlock(handle)
        return text.split("\x00", 1)[0][:MAX_CLIP_CHARS]
    finally:
        user32.CloseClipboard()


def set_text(text: str) -> bool:
    if sys.platform != "win32":
        return False
    text = text[:MAX_CLIP_CHARS]
    data = (text + "\x00").encode("utf-16-le")
    if not _open():
        return False
    try:
        user32.EmptyClipboard()
        handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not handle:
            return False
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return False
        ctypes.memmove(ptr, data, len(data))
        kernel32.GlobalUnlock(handle)
        return bool(user32.SetClipboardData(CF_UNICODETEXT, handle))
    finally:
        user32.CloseClipboard()
