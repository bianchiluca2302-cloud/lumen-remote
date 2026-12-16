"""Accesso ai file con controllo dei percorsi: niente uscite dalla cartella radice."""

from __future__ import annotations

import os
import string
import sys
from pathlib import Path

MAX_ENTRIES = 5000
RESERVED_WIN = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


class OutsideRoot(Exception):
    pass


class FileAccess:
    def __init__(self, root: str):
        """root vuoto = nessun limite."""
        self.root: Path | None = Path(root).resolve() if root else None

    def resolve(self, path: str) -> Path:
        p = Path(path) if path else (self.root or Path.home())
        p = p.resolve()
        if self.root is not None and not _is_within(p, self.root):
            raise OutsideRoot(str(p))
        return p

    def drives(self) -> list[str]:
        if self.root is not None or sys.platform != "win32":
            return []
        import ctypes
        mask = ctypes.windll.kernel32.GetLogicalDrives()
        return [f"{c}:\\" for i, c in enumerate(string.ascii_uppercase) if mask & (1 << i)]

    def listing(self, path: str) -> dict:
        p = self.resolve(path)
        if not p.is_dir():
            raise FileNotFoundError(str(p))
        entries = []
        with os.scandir(p) as it:
            for e in it:
                if len(entries) >= MAX_ENTRIES:
                    break
                try:
                    st = e.stat()
                    entries.append({"name": e.name, "dir": e.is_dir(),
                                    "size": 0 if e.is_dir() else st.st_size, "mtime": int(st.st_mtime)})
                except OSError:
                    continue
        entries.sort(key=lambda x: (not x["dir"], x["name"].lower()))
        parent = ""
        if p.parent != p and (self.root is None or _is_within(p.parent, self.root)):
            parent = str(p.parent)
        return {"path": str(p), "parent": parent, "entries": entries, "drives": self.drives()}

    def safe_name(self, name: str) -> str:
        name = name.strip()
        if not name or name in {".", ".."} or any(c in name for c in '/\\:*?"<>|\x00'):
            raise ValueError("nome non valido")
        if name.split(".")[0].upper() in RESERVED_WIN:
            raise ValueError("nome riservato")
        if len(name) > 200:
            raise ValueError("nome troppo lungo")
        return name

    def upload_target(self, directory: str, name: str) -> Path:
        d = self.resolve(directory)
        if not d.is_dir():
            raise FileNotFoundError(str(d))
        target = (d / self.safe_name(name)).resolve()
        if target.parent != d:
            raise OutsideRoot(str(target))
        return target


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False
