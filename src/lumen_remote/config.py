"""Configurazione salvata su disco (password in hash, porta, cartelle accessibili).

Due posizioni:
- per utente:  %APPDATA%\\LumenRemote            (uso normale, senza servizio)
- di sistema:  %ProgramData%\\LumenRemote        (creata da `lumen service install`, leggibile solo da
                                                  SYSTEM e amministratori). Se esiste, ha la precedenza.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

APP_DIR_NAME = "LumenRemote"
DEFAULT_PORT = 7755
CONFIG_ENV = "LUMEN_CONFIG_DIR"   # forza una cartella (test, uso avanzato)
MACHINE_ENV = "LUMEN_MACHINE_DIR"  # sposta la cartella di sistema (test)
SERVICE_ENV = "LUMEN_SERVICE"      # impostata nel processo che gira dentro il servizio


def user_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / APP_DIR_NAME
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "lumen-remote"
    base.mkdir(parents=True, exist_ok=True)
    return base


def machine_dir() -> Path:
    override = os.environ.get(MACHINE_ENV)
    if override:
        return Path(override)
    return Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / APP_DIR_NAME


def machine_mode() -> bool:
    """True se esiste la configurazione di sistema (servizio installato)."""
    try:
        return (machine_dir() / "config.json").exists()
    except OSError:
        return False


def in_service() -> bool:
    return os.environ.get(SERVICE_ENV) == "1"


def config_dir() -> Path:
    override = os.environ.get(CONFIG_ENV)
    if override:
        base = Path(override)
        base.mkdir(parents=True, exist_ok=True)
        return base
    if machine_mode():
        return machine_dir()
    return user_dir()


def log_dir() -> Path:
    """Dove scrivere il log: il servizio scrive nella cartella di sistema, gli altri nella propria."""
    if os.environ.get(CONFIG_ENV):
        return config_dir()
    if in_service() or sys.executable.lower().startswith(r"c:\windows\system32"):
        d = machine_dir()
        d.mkdir(parents=True, exist_ok=True)
        return d
    return user_dir()


@dataclass
class Config:
    port: int = DEFAULT_PORT
    bind: str = "auto"  # "auto" = IP Tailscale, altrimenti un IP esplicito
    password: dict | None = None  # record di hash, vedi auth.hash_password
    # Cartella radice del file manager. "" = nessun limite (tutto il disco),
    # None = profilo dell'utente (nel servizio: dell'utente che ha effettuato l'accesso a Windows).
    files_root: str | None = None
    max_upload_mb: int = 4096
    max_clients: int = 2
    allow_power: bool = True
    tailscale_https: bool = False  # pubblica anche https://<pc>.<tailnet>.ts.net con `tailscale serve`
    extra: dict = field(default_factory=dict)

    @property
    def path(self) -> Path:
        return config_dir() / "config.json"

    @classmethod
    def load(cls, path: Path | None = None) -> Config:
        p = path or (config_dir() / "config.json")
        if not p.exists():
            return cls()
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    def save(self, path: Path | None = None) -> None:
        p = path or self.path
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        os.replace(tmp, p)
        try:
            os.chmod(p, 0o600)
        except OSError:
            pass

    def effective_files_root(self) -> str:
        """Radice del file manager come stringa. Vuota = nessun limite."""
        if self.files_root is None:
            return str(Path.home())
        return self.files_root
