import sys

import pytest

from lumen_remote import config as cfgmod
from lumen_remote.config import Config

win = pytest.mark.skipif(sys.platform != "win32", reason="solo Windows")


def test_machine_config_takes_precedence(tmp_path, monkeypatch):
    monkeypatch.delenv(cfgmod.CONFIG_ENV, raising=False)
    monkeypatch.setenv(cfgmod.MACHINE_ENV, str(tmp_path / "machine"))
    assert not cfgmod.machine_mode()
    (tmp_path / "machine").mkdir()
    (tmp_path / "machine" / "config.json").write_text("{}")
    assert cfgmod.machine_mode()
    assert cfgmod.config_dir() == tmp_path / "machine"


def test_env_override_wins(tmp_path, monkeypatch):
    monkeypatch.setenv(cfgmod.CONFIG_ENV, str(tmp_path / "x"))
    monkeypatch.setenv(cfgmod.MACHINE_ENV, str(tmp_path / "machine"))
    assert cfgmod.config_dir() == tmp_path / "x"


def test_config_save_load_explicit_path(tmp_path):
    c = Config(port=9000, tailscale_https=True, files_root="")
    c.save(tmp_path / "c.json")
    back = Config.load(tmp_path / "c.json")
    assert back.port == 9000 and back.tailscale_https is True and back.files_root == ""


def test_in_service_flag(monkeypatch):
    monkeypatch.delenv(cfgmod.SERVICE_ENV, raising=False)
    assert not cfgmod.in_service()
    monkeypatch.setenv(cfgmod.SERVICE_ENV, "1")
    assert cfgmod.in_service()


@win
def test_files_use_normal_identity_outside_service(monkeypatch):
    from lumen_remote.identity import as_console_user
    monkeypatch.delenv(cfgmod.SERVICE_ENV, raising=False)
    with as_console_user() as home:
        assert home is None


@win
def test_desktop_follower_on_normal_desktop():
    from lumen_remote.desktop import DesktopFollower
    f = DesktopFollower()
    f.sync(force=True)
    assert f.name and f.name.lower() == "default" and not f.secure
    f.close()


@win
def test_sas_only_in_service(monkeypatch):
    from lumen_remote.inputs import InputInjector
    monkeypatch.delenv(cfgmod.SERVICE_ENV, raising=False)
    assert not InputInjector.sas_available() and not InputInjector.send_sas()
    monkeypatch.setenv(cfgmod.SERVICE_ENV, "1")
    assert InputInjector.sas_available()


@win
def test_helper_command_uses_real_python():
    from lumen_remote.service import helper_command
    cmd = helper_command()
    assert cmd[0].lower().endswith("python.exe") and "lumen_remote" in cmd and "--quiet" in cmd


@win
def test_service_state_when_not_installed():
    from lumen_remote.setup import service_state
    assert service_state() in ("missing", "running", "stopped")
