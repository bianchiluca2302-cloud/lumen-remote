"""Stato del server leggibile da chi non e' amministratore (per l'icona nella barra di Windows).

Il server (che nel servizio gira come SYSTEM) scrive ogni pochi secondi un piccolo file con il numero
di sessioni collegate. Contiene solo numeri, nessun segreto. Dentro il servizio il file sta in
%ProgramData%\\LumenRemoteStatus, una cartella creata dall'installer: scrivibile solo da SYSTEM e
amministratori, leggibile da tutti. Il servizio non la crea mai da solo (evita che un utente
normale la prepari in anticipo con collegamenti ingannevoli).
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from .config import CONFIG_ENV, config_dir, in_service, machine_dir, user_dir

FILE = "status.json"
STALE_AFTER = 8.0   # secondi senza aggiornamenti = server non attivo


def public_dir() -> Path:
    return machine_dir().with_name(machine_dir().name + "Status")


def write_path() -> Path | None:
    """Dove scrive questo processo (None = da nessuna parte)."""
    if os.environ.get(CONFIG_ENV):
        return config_dir() / FILE
    if in_service():
        d = public_dir()
        return d / FILE if d.is_dir() else None
    return user_dir() / FILE


def read_paths() -> list[Path]:
    if os.environ.get(CONFIG_ENV):
        return [config_dir() / FILE]
    return [public_dir() / FILE, user_dir() / FILE]


def write(active: int, version: str, bind: list[str], port: int, sessions: list[dict] | None = None) -> None:
    p = write_path()
    if p is None:
        return
    data = {"ts": time.time(), "active": int(active), "version": version, "bind": bind, "port": port,
            "pid": os.getpid(), "sessions": sessions or []}
    tmp = p.with_suffix(".tmp")
    try:
        tmp.write_text(json.dumps(data), encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass


def clear() -> None:
    p = write_path()
    if p is not None:
        try:
            p.unlink(missing_ok=True)
        except OSError:
            pass


def read() -> dict | None:
    """Lo stato piu' recente, oppure None se nessun server e' attivo."""
    best = None
    for p in read_paths():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(d, dict) or time.time() - float(d.get("ts", 0)) > STALE_AFTER:
            continue
        if best is None or d["ts"] > best["ts"]:
            best = d
    return best
