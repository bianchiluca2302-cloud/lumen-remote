"""Client del canale di controllo locale: il pannello sul PC parla col server (che e' SYSTEM nel servizio).

Entra con la password salvata dal PC (vault.py) e chiama /api/control, che il server accetta solo se la
richiesta parte dal PC stesso."""

from __future__ import annotations

import http.cookiejar
import json
import urllib.error
import urllib.request

from . import status, vault


class ControlError(Exception):
    pass


def _bases() -> list[str]:
    st = status.read() or {}
    from .config import Config
    from .netutil import tailscale_ip
    port = st.get("port") or Config.load().port
    hosts = [h for h in st.get("bind", []) if h not in ("0.0.0.0", "::")]
    if not hosts:  # nessuno stato (servizio vecchio): il server ascolta sull'IP Tailscale
        ip = tailscale_ip()
        hosts = [ip, "127.0.0.1"] if ip else ["127.0.0.1"]
    return [f"http://{h}:{port}" for h in hosts]


def call(payload: dict | None = None, timeout: float = 8) -> dict:
    """GET /api/control (payload None) oppure POST con l'azione indicata."""
    pw = vault.recall()
    if not pw:
        raise ControlError("Password non salvata su questo PC (lumen password --remember)")
    last: Exception | None = None
    for base in _bases():
        jar = http.cookiejar.CookieJar()
        op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        try:
            req = urllib.request.Request(base + "/api/login", json.dumps({"password": pw}).encode(),
                                         {"Content-Type": "application/json"})
            op.open(req, timeout=8).read()
            if payload is None:
                req = urllib.request.Request(base + "/api/control")
            else:
                req = urllib.request.Request(base + "/api/control", json.dumps(payload).encode(),
                                             {"Content-Type": "application/json"})
            return json.loads(op.open(req, timeout=timeout).read())
        except urllib.error.HTTPError as exc:
            try:
                err = json.loads(exc.read()).get("error")
            except Exception:
                err = None
            last = ControlError(err or f"Il server ha risposto {exc.code}")
        except (OSError, ValueError) as exc:
            last = exc
    raise ControlError(str(last) if last else "Server non raggiungibile")
