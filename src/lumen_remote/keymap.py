"""Da KeyboardEvent.code del browser a codice virtuale Windows (VK)."""

from __future__ import annotations

# code -> (vk, extended)
KEYMAP: dict[str, tuple[int, bool]] = {}

for _i, _c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ"):
    KEYMAP[f"Key{_c}"] = (0x41 + _i, False)
for _n in range(10):
    KEYMAP[f"Digit{_n}"] = (0x30 + _n, False)
    KEYMAP[f"Numpad{_n}"] = (0x60 + _n, False)
for _n in range(1, 25):
    KEYMAP[f"F{_n}"] = (0x70 + _n - 1, False)

KEYMAP.update({
    "Enter": (0x0D, False), "Escape": (0x1B, False), "Backspace": (0x08, False),
    "Tab": (0x09, False), "Space": (0x20, False),
    "ArrowLeft": (0x25, True), "ArrowUp": (0x26, True), "ArrowRight": (0x27, True), "ArrowDown": (0x28, True),
    "Home": (0x24, True), "End": (0x23, True), "PageUp": (0x21, True), "PageDown": (0x22, True),
    "Insert": (0x2D, True), "Delete": (0x2E, True),
    "ShiftLeft": (0xA0, False), "ShiftRight": (0xA1, False),
    "ControlLeft": (0xA2, False), "ControlRight": (0xA3, True),
    "AltLeft": (0xA4, False), "AltRight": (0xA5, True),
    "MetaLeft": (0x5B, True), "MetaRight": (0x5C, True), "ContextMenu": (0x5D, True),
    "CapsLock": (0x14, False), "NumLock": (0x90, True), "ScrollLock": (0x91, False),
    "Pause": (0x13, False), "PrintScreen": (0x2C, True),
    "Minus": (0xBD, False), "Equal": (0xBB, False), "BracketLeft": (0xDB, False),
    "BracketRight": (0xDD, False), "Backslash": (0xDC, False), "Semicolon": (0xBA, False),
    "Quote": (0xDE, False), "Backquote": (0xC0, False), "Comma": (0xBC, False),
    "Period": (0xBE, False), "Slash": (0xBF, False), "IntlBackslash": (0xE2, False),
    "NumpadMultiply": (0x6A, False), "NumpadAdd": (0x6B, False), "NumpadSubtract": (0x6D, False),
    "NumpadDecimal": (0x6E, False), "NumpadDivide": (0x6F, True), "NumpadEnter": (0x0D, True),
})

MODIFIER_CODES = {
    "ShiftLeft", "ShiftRight", "ControlLeft", "ControlRight",
    "AltLeft", "AltRight", "MetaLeft", "MetaRight",
}


def lookup(code: str) -> tuple[int, bool] | None:
    return KEYMAP.get(code)
