"""Cattura dello schermo e codifica JPEG. Un'istanza va usata sempre dallo stesso thread."""

from __future__ import annotations

import io
from dataclasses import dataclass

import mss
from PIL import Image

from .desktop import DesktopFollower

# Le versioni recenti di mss usano mss.MSS, le precedenti mss.mss
_MSS = getattr(mss, "MSS", None) or mss.mss


@dataclass
class Frame:
    width: int
    height: int
    jpeg: bytes


def _describe(mons: list[dict]) -> list[dict]:
    """Monitor fisici numerati da 1 come in mss; quello con left=top=0 e' il principale."""
    out = [{"id": i, "width": m["width"], "height": m["height"], "left": m["left"], "top": m["top"],
            "primary": m["left"] == 0 and m["top"] == 0} for i, m in enumerate(mons, start=1)]
    if out and not any(m["primary"] for m in out):
        out[0]["primary"] = True
    return out


def list_monitors() -> list[dict]:
    with _MSS() as sct:
        return _describe(sct.monitors[1:])


class Capturer:
    def __init__(self, follow_desktop: bool = False) -> None:
        # Nel servizio (SYSTEM) il thread deve seguire il desktop di input: login, blocco, UAC.
        self._follower = DesktopFollower() if follow_desktop else None
        if self._follower:
            self._follower.sync(force=True)
        self._sct = _MSS()
        self._prev: bytes | None = None
        self._prev_key: tuple | None = None

    @property
    def desktop(self) -> str:
        return (self._follower.name if self._follower else None) or "Default"

    def close(self) -> None:
        self._sct.close()
        if self._follower:
            self._follower.close()

    def monitors(self) -> list[dict]:
        return _describe(self._sct.monitors[1:])

    def _reset(self) -> None:
        """Dopo un cambio di desktop gli handle grafici di mss non valgono piu': si ricreano."""
        try:
            self._sct.close()
        except Exception:
            pass
        self._sct = _MSS()
        self._prev = None
        self._prev_key = None

    def grab(self, monitor_id: int, max_width: int, quality: int, force: bool = False) -> Frame | None:
        """Cattura il monitor. Ritorna None se l'immagine e' identica alla precedente."""
        if self._follower and self._follower.sync():
            self._reset()
            force = True
        mons = self._sct.monitors
        if not 1 <= monitor_id < len(mons):
            monitor_id = 1
        shot = self._sct.grab(mons[monitor_id])
        raw = shot.bgra
        key = (monitor_id, shot.size, max_width, quality)
        if not force and raw == self._prev and key == self._prev_key:
            return None
        self._prev = raw
        self._prev_key = key

        img = Image.frombytes("RGB", shot.size, raw, "raw", "BGRX")
        if img.width > max_width:
            h = max(1, round(img.height * max_width / img.width))
            img = img.resize((max_width, h), Image.BILINEAR)
        buf = io.BytesIO()
        # Sopra il 85 si mantiene il colore pieno: il testo resta nitido
        img.save(buf, format="JPEG", quality=quality, subsampling=0 if quality >= 85 else 2)
        return Frame(img.width, img.height, buf.getvalue())
