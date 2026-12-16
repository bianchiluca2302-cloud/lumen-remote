"""Rete: IP Tailscale, nome DNS, HTTPS con `tailscale serve` e QR code da terminale."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys

_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def _tailscale_exe() -> str | None:
    exe = shutil.which("tailscale")
    if exe:
        return exe
    for candidate in (r"C:\Program Files\Tailscale\tailscale.exe",
                      r"C:\Program Files (x86)\Tailscale\tailscale.exe"):
        try:
            import os
            if os.path.exists(candidate):
                return candidate
        except OSError:
            pass
    return None


def _run(args: list[str], timeout: int = 10) -> subprocess.CompletedProcess | None:
    exe = _tailscale_exe()
    if not exe:
        return None
    try:
        return subprocess.run([exe, *args], capture_output=True, text=True, timeout=timeout,
                              creationflags=_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None


def tailscale_ip() -> str | None:
    out = _run(["ip", "-4"], timeout=5)
    if not out:
        return None
    for line in out.stdout.splitlines():
        if line.strip().startswith("100."):
            return line.strip()
    return None


def tailscale_dns_name() -> str | None:
    """Nome tipo `pc-luca.tail1234.ts.net` (senza punto finale)."""
    out = _run(["status", "--json"], timeout=8)
    if not out or out.returncode != 0:
        return None
    try:
        name = json.loads(out.stdout)["Self"]["DNSName"]
    except (ValueError, KeyError, TypeError):
        return None
    return name.rstrip(".") or None


def tailscale_peers() -> dict[str, str]:
    """{ip tailscale: nome del dispositivo} per tutti i dispositivi della rete."""
    out = _run(["status", "--json"], timeout=8)
    if not out or out.returncode != 0:
        return {}
    try:
        data = json.loads(out.stdout)
    except ValueError:
        return {}
    names: dict[str, str] = {}
    for peer in (data.get("Peer") or {}).values():
        for ip in peer.get("TailscaleIPs") or []:
            names[ip] = peer.get("HostName") or peer.get("DNSName", "").split(".")[0]
    return names


def established_peers(port: int) -> list[str]:
    """Indirizzi (senza porta) di chi ha una connessione stabilita verso la porta, esclusi i collegamenti
    del PC verso se stesso (le sonde dell'icona). Ripiego per un servizio vecchio che non scrive le sessioni."""
    try:
        out = subprocess.run(["netstat", "-n", "-p", "TCP"], capture_output=True, text=True, timeout=6,
                             creationflags=_NO_WINDOW).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    peers: list[str] = []
    for ln in out.splitlines():
        parts = ln.split()
        if len(parts) >= 4 and parts[-1] == "ESTABLISHED" and parts[1].endswith(f":{port}"):
            local, remote = parts[1].rsplit(":", 1)[0], parts[2].rsplit(":", 1)[0]
            if remote != local and remote not in ("127.0.0.1", "::1") and remote not in peers:
                peers.append(remote)
    return peers


def established_count(port: int) -> int:
    return len(established_peers(port))


def enable_tailscale_https(port: int) -> tuple[bool, str]:
    """Pubblica la porta locale in HTTPS dentro la tailnet. Serve HTTPS attivo nel pannello Tailscale."""
    out = _run(["serve", "--bg", f"http://127.0.0.1:{port}"], timeout=30)
    if out is None:
        return False, "Tailscale non trovato"
    if out.returncode != 0:
        return False, (out.stderr or out.stdout).strip() or "tailscale serve ha fallito"
    return True, (out.stdout or "").strip()


def disable_tailscale_https() -> None:
    _run(["serve", "reset"], timeout=15)


def print_qr(url: str) -> None:
    try:
        import segno
        segno.make(url, error="m").terminal(compact=True, border=1)
    except Exception:
        pass
