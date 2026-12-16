import json
import time

from lumen_remote import status, tray


def test_write_read_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("LUMEN_CONFIG_DIR", str(tmp_path))
    assert status.read() is None
    status.write(2, "0.1.0", ["100.1.1.1"], 7755)
    st = status.read()
    assert st["active"] == 2 and st["port"] == 7755
    status.clear()
    assert status.read() is None


def test_stale_status_is_ignored(tmp_path, monkeypatch):
    monkeypatch.setenv("LUMEN_CONFIG_DIR", str(tmp_path))
    (tmp_path / status.FILE).write_text(json.dumps({"ts": time.time() - 60, "active": 1}), encoding="utf-8")
    assert status.read() is None


def test_garbage_status_is_ignored(tmp_path, monkeypatch):
    monkeypatch.setenv("LUMEN_CONFIG_DIR", str(tmp_path))
    (tmp_path / status.FILE).write_text("{non json", encoding="utf-8")
    assert status.read() is None


def test_tray_colors(monkeypatch):
    monkeypatch.setattr(status, "read", lambda: None)
    assert tray.current_state(True)[0] == "red"
    monkeypatch.setattr(status, "read", lambda: {"ts": time.time(), "active": 0})
    assert tray.current_state(True)[0] == "yellow"
    assert tray.current_state(False)[0] == "red"   # Tailscale giu': non collegabile
    monkeypatch.setattr(status, "read", lambda: {"ts": time.time(), "active": 1})
    assert tray.current_state(True)[0] == "green"


def test_tray_icon_renders_all_sizes():
    for state in ("green", "yellow", "red"):
        for size in (16, 32, 64):
            assert tray.render_icon(state, size).size == (size, size)
