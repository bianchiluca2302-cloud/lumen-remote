"""Rileva se sul PC e' attivo un campo in cui si scrive (per aprire da solo la tastiera del telefono).

Usa Windows UI Automation: chiede quale elemento ha il focus e guarda se e' un campo di testo
modificabile. Va usato sempre dallo stesso thread (COM e il desktop di input sono per thread).
Se UI Automation non e' disponibile vale "non so" (None) e la tastiera resta quella scelta a mano.
"""

from __future__ import annotations

import logging
import sys

from .desktop import DesktopFollower

log = logging.getLogger("lumen.textfocus")

UIA_EDIT = 50004
UIA_COMBOBOX = 50003
UIA_DOCUMENT = 50030
UIA_VALUE_PATTERN = 10002
UIA_ISPASSWORD = 30019


class TextFocusProbe:
    def __init__(self, follow_desktop: bool = False):
        self._uia = None
        self._ok = sys.platform == "win32"
        self._desktop = DesktopFollower(min_interval=0.5) if follow_desktop else None

    def _init(self) -> bool:
        if self._uia is not None:
            return True
        if not self._ok:
            return False
        try:
            import comtypes
            import comtypes.client
            try:
                comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
            except OSError:
                pass  # gia' inizializzato in questo thread
            comtypes.client.GetModule("UIAutomationCore.dll")
            from comtypes.gen import UIAutomationClient as uiac
            self._uiac = uiac
            self._uia = comtypes.client.CreateObject(uiac.CUIAutomation, interface=uiac.IUIAutomation)
            return True
        except Exception as exc:  # comtypes mancante o UI Automation non disponibile
            log.info("rilevamento campi di testo non disponibile: %s", exc)
            self._ok = False
            return False

    def check(self) -> bool | None:
        """True = campo di testo attivo, False = no, None = impossibile saperlo."""
        if self._desktop is not None:
            self._desktop.sync()
        if not self._init():
            return None
        try:
            el = self._uia.GetFocusedElement()
            if el is None:
                return False
            ctype = el.CurrentControlType
            if ctype not in (UIA_EDIT, UIA_COMBOBOX, UIA_DOCUMENT):
                return False
            writable = self._writable(el)
            if ctype == UIA_EDIT:
                return writable is not False
            return writable is True  # combo e documenti: solo se si dichiarano modificabili
        except Exception:
            return False  # nessun elemento con il focus (finestra appena chiusa) o desktop protetto

    def _writable(self, el) -> bool | None:
        """True/False secondo ValuePattern.IsReadOnly, None se l'elemento non lo espone."""
        try:
            pat = el.GetCurrentPattern(UIA_VALUE_PATTERN)
            if not pat:
                return None
            vp = pat.QueryInterface(self._uiac.IUIAutomationValuePattern)
            return not bool(vp.CurrentIsReadOnly)
        except Exception:
            return None

    def close(self) -> None:
        if self._desktop is not None:
            self._desktop.close()
        self._uia = None
