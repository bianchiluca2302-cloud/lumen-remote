from lumen_remote.keymap import KEYMAP, MODIFIER_CODES, lookup


def test_letters_and_digits():
    assert lookup("KeyA") == (0x41, False)
    assert lookup("KeyZ") == (0x5A, False)
    assert lookup("Digit0") == (0x30, False)
    assert lookup("Numpad5") == (0x65, False)


def test_function_keys():
    assert lookup("F1") == (0x70, False)
    assert lookup("F12") == (0x7B, False)
    assert lookup("F24") == (0x87, False)


def test_extended_flags():
    assert lookup("ArrowLeft")[1] is True
    assert lookup("Delete")[1] is True
    assert lookup("Enter")[1] is False
    assert lookup("NumpadEnter")[1] is True


def test_unknown_code():
    assert lookup("NopeKey") is None


def test_modifiers_all_mapped():
    assert all(code in KEYMAP for code in MODIFIER_CODES)


def test_protocol_codes_are_supported():
    for code in ["Enter", "Escape", "Backspace", "Tab", "Space", "Home", "End", "PageUp", "PageDown",
                 "Insert", "Delete", "ContextMenu", "CapsLock", "Minus", "Equal", "BracketLeft",
                 "BracketRight", "Backslash", "Semicolon", "Quote", "Backquote", "Comma", "Period",
                 "Slash", "IntlBackslash", "PrintScreen", "ScrollLock", "Pause", "NumLock",
                 "NumpadAdd", "NumpadSubtract", "NumpadMultiply", "NumpadDivide", "NumpadDecimal"]:
        assert lookup(code) is not None, code
