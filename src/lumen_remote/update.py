"""Aggiornamenti: controlla l'ultima release su GitHub e, se richiesto dal telefono, la installa.

Una release valida contiene due file:
    lumen_remote-<versione>-py3-none-any.whl
    lumen_remote-<versione>-py3-none-any.whl.sha256     (prodotti da tools/make_release.py)

L'installazione automatica e' possibile solo dentro il servizio, con Lumen nel suo ambiente dedicato
(C:\\Program Files\\LumenRemote\\venv): la wheel viene scaricata, verificata con lo SHA-256 e installata
con pip; poi l'helper si chiude e il servizio lo riavvia gia' aggiornato (il telefono si riconnette da solo).
In tutti gli altri casi il telefono mostra solo il link alla pagina della release.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from . import __version__
from .config import in_service

log = logging.getLogger("lumen.update")

DEFAULT_REPO = "bianchiluca2302-cloud/lumen-remote"
CHECK_TTL = 6 * 3600
TIMEOUT = 10
MAX_WHEEL = 50 * 1024 * 1024
_ALLOWED_HOSTS = ("github.com", "api.github.com", "objects.githubusercontent.com",
                  "release-assets.githubusercontent.com")


def parse_version(v: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", v.split("+")[0].split("-")[0])
    return tuple(int(n) for n in nums[:4]) or (0,)


def newer(remote: str, local: str = __version__) -> bool:
    return parse_version(remote) > parse_version(local)


@dataclass
class Release:
    version: str
    url: str                  # pagina della release
    notes: str = ""
    wheel_url: str | None = None
    sha_url: str | None = None


def _certifi_context() -> ssl.SSLContext | None:
    for mod in ("certifi", "pip._vendor.certifi"):
        try:
            m = __import__(mod, fromlist=["where"])
            return ssl.create_default_context(cafile=m.where())
        except Exception:  # noqa: S112
            continue
    return None


@dataclass
class Updater:
    repo: str = DEFAULT_REPO
    _cache: tuple[float, Release | None] | None = None
    _busy: bool = False
    last_error: str = ""

    @property
    def configured(self) -> bool:
        return bool(self.repo) and "OWNER" not in self.repo and re.fullmatch(r"[\w.-]+/[\w.-]+", self.repo) is not None

    # ------------------------------------------------------------------ controllo

    def _get(self, url: str, limit: int = 1 << 20) -> bytes:
        host = urlparse(url).hostname or ""
        if not url.startswith("https://") or host not in _ALLOWED_HOSTS:
            raise ValueError(f"indirizzo non ammesso: {url}")
        req = urllib.request.Request(url, headers={"User-Agent": f"lumen-remote/{__version__}",
                                                   "Accept": "application/vnd.github+json, */*"})
        try:
            r = urllib.request.urlopen(req, timeout=TIMEOUT)  # noqa: S310 (solo https verso GitHub)
        except Exception as exc:
            # L'archivio certificati di Windows a volte non ha l'emittente: si riprova con quelli di certifi.
            ctx = _certifi_context() if "CERTIFICATE_VERIFY_FAILED" in str(exc) else None
            if ctx is None:
                raise
            r = urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx)  # noqa: S310
        with r:
            final = urlparse(r.geturl()).hostname or ""
            if final not in _ALLOWED_HOSTS:
                raise ValueError(f"reindirizzamento non ammesso: {final}")
            data = r.read(limit + 1)
        if len(data) > limit:
            raise ValueError("file troppo grande")
        return data

    def latest(self, force: bool = False) -> Release | None:
        """Ultima release pubblicata (con cache). None se non configurato o non raggiungibile."""
        if not self.configured:
            return None
        now = time.monotonic()
        if not force and self._cache and now - self._cache[0] < CHECK_TTL:
            return self._cache[1]
        rel = None
        try:
            data = json.loads(self._get(f"https://api.github.com/repos/{self.repo}/releases/latest"))
            ver = str(data.get("tag_name", "")).lstrip("vV")
            rel = Release(version=ver, url=str(data.get("html_url", "")), notes=str(data.get("body") or "")[:2000])
            for a in data.get("assets", []):
                name = str(a.get("name", ""))
                if name.startswith("lumen_remote-") and name.endswith(".whl"):
                    rel.wheel_url = a.get("browser_download_url")
                elif name.startswith("lumen_remote-") and name.endswith(".whl.sha256"):
                    rel.sha_url = a.get("browser_download_url")
            self.last_error = ""
        except Exception as exc:  # rete assente, limite API, JSON inatteso: non e' un errore grave
            log.info("controllo aggiornamenti non riuscito: %s", exc)
            self.last_error = str(exc)
            rel = None
        self._cache = (now, rel)
        return rel

    # -------------------------------------------------------------- installazione

    @staticmethod
    def can_install() -> tuple[bool, str]:
        if sys.platform != "win32":
            return False, "not_windows"
        if not in_service():
            return False, "no_service"
        if sys.prefix == sys.base_prefix:  # non e' l'ambiente dedicato creato dall'installer
            return False, "no_venv"
        return True, ""

    def status(self, force: bool = False) -> dict:
        rel = self.latest(force)
        ok, why = self.can_install()
        available = bool(rel and rel.version and newer(rel.version))
        return {
            "current": __version__,
            "configured": self.configured,
            "latest": rel.version if rel else None,
            "available": available,
            "url": rel.url if rel else None,
            "notes": rel.notes if rel else "",
            "canInstall": ok and available and bool(rel and rel.wheel_url and rel.sha_url),
            "reason": why if not ok else ("no_assets" if available and not (rel.wheel_url and rel.sha_url) else ""),
            "busy": self._busy,
            "error": self.last_error,
        }

    def install(self) -> None:
        """Scarica, verifica e installa. Solleva un'eccezione con un messaggio leggibile se qualcosa va storto."""
        ok, why = self.can_install()
        if not ok:
            raise RuntimeError(why)
        rel = self.latest(force=True)
        if not rel or not newer(rel.version):
            raise RuntimeError("no_update")
        if not rel.wheel_url or not rel.sha_url:
            raise RuntimeError("no_assets")
        if self._busy:
            raise RuntimeError("busy")
        self._busy = True
        try:
            expected = self._get(rel.sha_url, 4096).decode("ascii", "replace").split()[0].lower()
            if not re.fullmatch(r"[0-9a-f]{64}", expected):
                raise RuntimeError("bad_checksum_file")
            wheel = self._get(rel.wheel_url, MAX_WHEEL)
            if hashlib.sha256(wheel).hexdigest() != expected:
                raise RuntimeError("checksum_mismatch")
            name = Path(urlparse(rel.wheel_url).path).name
            if not re.fullmatch(r"lumen_remote-[\w.]+-py3-none-any\.whl", name):
                raise RuntimeError("bad_wheel_name")
            with tempfile.TemporaryDirectory(prefix="lumen-update-") as tmp:
                path = Path(tmp) / name
                path.write_bytes(wheel)
                py = os.path.join(sys.prefix, "Scripts", "python.exe")
                # senza --upgrade: le dipendenze gia' presenti restano (pywin32 e' in uso dal servizio)
                res = subprocess.run([py, "-m", "pip", "install", "--disable-pip-version-check", "--no-input",
                                      str(path)], capture_output=True, text=True, timeout=600,
                                     creationflags=0x08000000)
                if res.returncode != 0:
                    log.error("pip: %s", (res.stderr or res.stdout)[-2000:])
                    raise RuntimeError("pip_failed")
            log.warning("aggiornato a %s: riavvio dell'helper", rel.version)
        finally:
            self._busy = False
