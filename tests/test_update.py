import hashlib
import json
import sys

import pytest

from lumen_remote import update, vault
from lumen_remote.update import Updater, newer, parse_version


def test_versions():
    assert parse_version("v0.2.0") == (0, 2, 0)
    assert newer("0.1.1", "0.1.0")
    assert newer("0.10.0", "0.9.9")
    assert not newer("0.1.0", "0.1.0")
    assert not newer("0.0.9", "0.1.0")


def test_not_configured_does_no_network(monkeypatch):
    u = Updater(repo="OWNER/lumen-remote")
    monkeypatch.setattr(u, "_get", lambda *a, **k: pytest.fail("rete usata"))
    st = u.status()
    assert st["configured"] is False and st["available"] is False and st["canInstall"] is False


def test_url_whitelist():
    u = Updater(repo="a/b")
    with pytest.raises(ValueError):
        u._get("http://github.com/x")
    with pytest.raises(ValueError):
        u._get("https://evil.example.com/x")


def _fake_release(wheel: bytes, digest: str | None = None):
    name = "lumen_remote-9.9.9-py3-none-any.whl"
    files = {
        "https://api.github.com/repos/a/b/releases/latest": json.dumps({
            "tag_name": "v9.9.9", "html_url": "https://github.com/a/b/releases/tag/v9.9.9", "body": "note",
            "assets": [
                {"name": name, "browser_download_url": f"https://github.com/a/b/releases/download/v9.9.9/{name}"},
                {"name": name + ".sha256",
                 "browser_download_url": f"https://github.com/a/b/releases/download/v9.9.9/{name}.sha256"},
            ]}).encode(),
        f"https://github.com/a/b/releases/download/v9.9.9/{name}": wheel,
        f"https://github.com/a/b/releases/download/v9.9.9/{name}.sha256":
            f"{digest or hashlib.sha256(wheel).hexdigest()}  {name}\n".encode(),
    }
    return lambda url, limit=0: files[url]


def test_status_available(monkeypatch):
    u = Updater(repo="a/b")
    monkeypatch.setattr(u, "_get", _fake_release(b"x"))
    monkeypatch.setattr(Updater, "can_install", staticmethod(lambda: (True, "")))
    st = u.status()
    assert st["available"] and st["latest"] == "9.9.9" and st["canInstall"]


def test_install_rejects_bad_checksum(monkeypatch):
    u = Updater(repo="a/b")
    monkeypatch.setattr(u, "_get", _fake_release(b"wheel", digest="0" * 64))
    monkeypatch.setattr(Updater, "can_install", staticmethod(lambda: (True, "")))
    monkeypatch.setattr(update.subprocess, "run", lambda *a, **k: pytest.fail("pip lanciato"))
    with pytest.raises(RuntimeError, match="checksum_mismatch"):
        u.install()


def test_install_outside_service_refused():
    with pytest.raises(RuntimeError):
        Updater(repo="a/b").install()


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI solo su Windows")
def test_vault_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("LUMEN_CONFIG_DIR", str(tmp_path))
    assert vault.recall() is None
    assert vault.remember("abcd-efgh-1234")
    assert (tmp_path / vault.FILE_NAME).read_bytes() != b"abcd-efgh-1234"
    assert vault.recall() == "abcd-efgh-1234"
    vault.forget()
    assert vault.recall() is None
