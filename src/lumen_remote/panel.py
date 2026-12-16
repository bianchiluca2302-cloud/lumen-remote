"""Pannello grande di Lumen Remote sul PC, nello stile di Prism (vetro, angoli stondati, riflessi).

L'interfaccia e' una pagina HTML (`panelui/index.html`) servita da un piccolo server locale (solo 127.0.0.1,
con un token casuale nell'indirizzo) e mostrata in una finestra "app" di Chrome senza barre del browser.
Una sola finestra: il clic sull'icona nella barra di Windows la mostra o la nasconde (nascosta sparisce dalla
barra delle app); "riduci a icona" la nasconde, la X la chiude e il clic successivo la riapre.
Solo libreria standard + Pillow/segno/pywin32 che Lumen usa gia'.
"""

from __future__ import annotations

import ctypes
import json
import os
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path

from . import __version__, status

TITLE = "Lumen Remote"


def _browser() -> str | None:
    cands = []
    for var in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData"):
        base = os.environ.get(var)
        if base:
            cands += [Path(base) / "Google/Chrome/Application/chrome.exe",
                      Path(base) / "Microsoft/Edge/Application/msedge.exe"]
    for c in cands:
        if c.exists():
            return str(c)
    return None


def _ago(since: float | None) -> int | None:
    return None if since is None else max(0, int(time.time() - since))


class PanelApp:
    """Dati del pannello + server locale."""

    def __init__(self) -> None:
        from .config import Config
        self.cfg = Config.load()
        self.token = secrets.token_urlsafe(16)
        self.ts = {"ip": None, "peers": {}, "conn": [], "t": 0.0}
        self.settings: dict | None = None
        self.settings_err = ""
        self._settings_t = 0.0
        self._lock = threading.Lock()
        self.httpd: ThreadingHTTPServer | None = None
        self.port = 0
        self.gen = 0                      # sale quando la pagina deve ricaricarsi (servizio riavviato)
        self.on_stale = None              # chiamata se il servizio e' piu' nuovo di questo programma
        self._stale_n = 0

    # ---------------------------------------------------------------- server

    def start(self) -> None:
        app = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):  # silenzioso
                pass

            def _ok_request(self) -> str | None:
                host = (self.headers.get("Host") or "").lower()
                if host not in (f"127.0.0.1:{app.port}", f"localhost:{app.port}"):
                    return None
                path = self.path.split("?", 1)[0]
                parts = path.split("/", 2)
                if len(parts) < 2 or parts[1] != app.token:
                    return None
                return parts[2] if len(parts) > 2 else ""

            def _send(self, code: int, body: bytes, ctype: str) -> None:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                sub = self._ok_request()
                if sub is None:
                    return self._send(403, b"forbidden", "text/plain")
                if sub in ("", "index.html"):
                    html = (resources.files("lumen_remote") / "panelui" / "index.html").read_bytes()
                    return self._send(200, html, "text/html; charset=utf-8")
                if sub == "api/state":
                    return self._send(200, json.dumps(app.state()).encode(), "application/json")
                if sub == "icon.png":
                    return self._send(200, app.icon_png(), "image/png")
                self._send(404, b"not found", "text/plain")

            def do_POST(self):
                sub = self._ok_request()
                origin = self.headers.get("Origin")
                if sub != "api/act" or (origin and origin != f"http://127.0.0.1:{app.port}"):
                    return self._send(403, b"forbidden", "text/plain")
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    body = json.loads(self.rfile.read(min(n, 65536)) or b"{}")
                except (ValueError, OSError):
                    return self._send(400, b"{}", "application/json")
                res = app.act(body if isinstance(body, dict) else {})
                self._send(200, json.dumps(res).encode(), "application/json")

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True, name="lumen-panel-http").start()
        threading.Thread(target=self._slow, daemon=True, name="lumen-panel-slow").start()
        try:
            _url_file().write_text(self.url, encoding="utf-8")
        except OSError:
            pass

    def bump(self, delay: float = 5.0) -> None:
        """Dopo un riavvio del servizio la finestra del pannello si ricarica da sola (vista aggiornata)."""
        def work():
            time.sleep(delay)
            self.gen += 1
        threading.Thread(target=work, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/{self.token}/"

    # ---------------------------------------------------------------- dati

    def _slow(self) -> None:
        from .netutil import established_peers, tailscale_ip, tailscale_peers
        n = 0
        while True:
            try:
                self.ts["ip"] = tailscale_ip()
                if n % 5 == 0:
                    self.ts["peers"] = tailscale_peers()
                s = status.read()
                port = s.get("port", self.cfg.port) if s else self.cfg.port
                self.ts["conn"] = established_peers(port)
            except Exception:
                pass
            n += 1
            time.sleep(3)

    def _load_settings(self) -> None:
        from . import control
        try:
            d = control.call()
            with self._lock:
                self.settings, self.settings_err = d, ""
            cur = ((d or {}).get("update") or {}).get("current")
            self._stale_n = self._stale_n + 1 if (cur and cur != __version__) else 0
            if self._stale_n >= 2 and self.on_stale:
                cb, self.on_stale = self.on_stale, None
                cb()
        except Exception as exc:
            with self._lock:
                self.settings_err = str(exc)

    def state(self) -> dict:
        s = status.read()
        now = time.monotonic()
        if now - self._settings_t > 10:
            self._settings_t = now
            threading.Thread(target=self._load_settings, daemon=True).start()
        port = s.get("port", self.cfg.port) if s else self.cfg.port
        ip = self.ts["ip"]
        address = f"http://{ip}:{port}/" if ip else ""
        if s is not None and s.get("sessions"):
            rows = [{"ip": x.get("ip", "?"), "since": _ago(float(x.get("since", time.time())))} for x in s["sessions"]]
        else:
            rows = [{"ip": i, "since": None} for i in self.ts["conn"]]
        for r in rows:
            r["name"] = self.ts["peers"].get(r["ip"]) or "Dispositivo sconosciuto"
        active = len(rows) if (s is None or rows) else int(s.get("active", 0))
        qr = None
        if address:
            try:
                import segno
                qr = [list(map(int, row)) for row in segno.make(address, error="m").matrix]
            except Exception:
                qr = None
        with self._lock:
            settings, err = self.settings, self.settings_err
        return {"version": __version__, "port": port, "address": address, "tsIp": ip, "tsOk": ip is not None,
                "service": s is not None, "active": active, "sessions": rows, "settings": settings,
                "settingsError": err, "update": (settings or {}).get("update"), "qr": qr, "gen": self.gen}

    def icon_png(self) -> bytes:
        import io

        from .tray import render_icon
        buf = io.BytesIO()
        render_icon(None, 256).save(buf, format="PNG")
        return buf.getvalue()

    def act(self, b: dict) -> dict:
        from . import clipboard, control, vault
        a = b.get("action")
        try:
            if a in ("kick", "settings", "restart"):
                payload = {k: v for k, v in b.items() if k in ("action", "ip", "port", "maxClients", "allowPower", "filesRoot")}
                r = control.call(payload)
                self._settings_t = 0.0
                if a == "restart":
                    self.bump()
                return {"ok": True, **r}
            if a in ("update_check", "update_install"):
                r = control.call({"action": a}, timeout=420 if a == "update_install" else 40)
                self._settings_t = 0.0
                if a == "update_install" and r.get("ok"):
                    self.bump(8.0)
                return {"ok": bool(r.get("ok")), **r}
            if a == "copy_address":
                st = self.state()
                return {"ok": bool(st["address"] and clipboard.set_text(st["address"]))}
            if a == "password":
                pw = vault.recall()
                return {"ok": bool(pw), "password": pw or ""}
            if a == "copy_password":
                pw = vault.recall()
                return {"ok": bool(pw and clipboard.set_text(pw))}
            if a == "doctor":
                py = sys.executable.replace("pythonw.exe", "python.exe")
                subprocess.Popen([py, "-m", "lumen_remote", "doctor"], creationflags=0x10)
                return {"ok": True}
            if a == "hide":
                hide_window()
                return {"ok": True}
            if a == "win":
                return {"ok": True, **window_action(str(b.get("op", "")))}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": False, "error": "azione sconosciuta"}


# -------------------------------------------------------------------- finestra

_user32 = ctypes.windll.user32 if sys.platform == "win32" else None
_icons_done: set[int] = set()


def _windows() -> list[int]:
    found: list[int] = []
    if _user32 is None:
        return found
    proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(hwnd, _):
        buf = ctypes.create_unicode_buffer(256)
        _user32.GetWindowTextW(hwnd, buf, 256)
        if buf.value == TITLE:
            cls = ctypes.create_unicode_buffer(64)
            _user32.GetClassNameW(hwnd, cls, 64)
            if cls.value.startswith("Chrome_WidgetWin"):
                found.append(hwnd)
        return True
    _user32.EnumWindows(proto(cb), 0)
    return found


def _set_icon(hwnd: int) -> None:
    """Il disegno di Lumen nella finestra e nel bottone della barra delle app (al posto di quello di Chrome)."""
    if hwnd in _icons_done:
        return
    try:
        from .tray import render_icon
        ico = Path(tempfile.gettempdir()) / "lumen_remote_panel.ico"
        render_icon(None, 256).save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (256, 256)])
        for which, size in ((1, 32), (0, 16)):
            h = _user32.LoadImageW(None, str(ico), 1, size, size, 0x10)
            _user32.SendMessageW(hwnd, 0x80, which, h)  # WM_SETICON
        _icons_done.add(hwnd)
    except Exception:
        pass


class _Rect(ctypes.Structure):
    _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long), ("b", ctypes.c_long)]


_clip_state: dict[int, tuple] = {}
_restore: dict[int, tuple] = {}     # finestre 'ingrandite' da noi: posizione e misura da ripristinare


def _region_ok(hwnd: int, key: tuple) -> bool:
    """Controlla la regione che la finestra ha DAVVERO adesso: Chrome puo' rimettere la sua (ad esempio dopo un
    ridimensionamento o a macchina lenta) lasciando la barra nativa, mentre la nostra memoria dice "fatto"."""
    gdi = ctypes.windll.gdi32
    rg = gdi.CreateRectRgn(0, 0, 0, 0)
    try:
        if _user32.GetWindowRgn(hwnd, rg) == 0:   # ERROR: nessuna regione
            return False
        b = _Rect()
        gdi.GetRgnBox(rg, ctypes.byref(b))
        return all(abs(a - e) <= 2 for a, e in zip((b.l, b.t, b.r, b.b), key, strict=True))
    finally:
        gdi.DeleteObject(rg)


def _clip_titlebar(hwnd: int) -> None:
    """Chrome disegna la sua barra del titolo dentro la finestra: la ritaglia con una regione, cosi' resta solo
    la pagina (che ha la barra in stile Prism). Si rifa' ad ogni cambio di dimensione."""
    box = {}
    proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(c, _):
        cls = ctypes.create_unicode_buffer(64)
        _user32.GetClassNameW(c, cls, 64)
        if cls.value == "Chrome_RenderWidgetHostHWND":
            r = _Rect()
            _user32.GetWindowRect(c, ctypes.byref(r))
            box["r"] = (r.l, r.t, r.r, r.b)
        return True
    _user32.EnumChildWindows(hwnd, proto(cb), 0)
    w = _Rect()
    _user32.GetWindowRect(hwnd, ctypes.byref(w))
    if "r" not in box:
        return
    cl, ct, cr, cb_ = box["r"]
    # la regione e' esattamente l'area della pagina: fuori restano barra di Chrome e bordi invisibili
    key = (cl - w.l, ct - w.t, cr - w.l, cb_ - w.t)
    if _clip_state.get(hwnd) == key and _region_ok(hwnd, key):
        return
    _clip_state[hwnd] = key
    # niente bordo/angoli di Windows 11 attorno al rettangolo intero (si vedrebbero sopra la parte tagliata)
    try:
        dwm = ctypes.windll.dwmapi
        for attr, val in ((2, 1),            # DWMWA_NCRENDERING_POLICY = DISABLED
                          (33, 1),           # DWMWA_WINDOW_CORNER_PREFERENCE = DONOTROUND
                          (34, 0xFFFFFFFE)):  # DWMWA_BORDER_COLOR = NONE
            v = ctypes.c_uint(val)
            dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:
        pass
    maxed = hwnd in _restore
    r = 0 if maxed else 18                   # angoli stondati come le schede del pannello
    rgn = ctypes.windll.gdi32.CreateRoundRectRgn(key[0], key[1], key[2] + 1, key[3] + 1, r, r)
    _user32.SetWindowRgn(hwnd, rgn, True)


class _Pt(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


_dragging = threading.Event()


def _drag_loop(hwnd: int) -> None:
    """Sposta la finestra seguendo il mouse finche' il tasto sinistro e' premuto."""
    if _dragging.is_set():
        return
    _dragging.set()
    try:
        if hwnd in _restore:
            return
        r = _Rect()
        _user32.GetWindowRect(hwnd, ctypes.byref(r))
        p0 = _Pt()
        _user32.GetCursorPos(ctypes.byref(p0))
        ox, oy = r.l, r.t
        end = time.time() + 30
        while time.time() < end and _user32.GetAsyncKeyState(0x01) & 0x8000:
            p = _Pt()
            _user32.GetCursorPos(ctypes.byref(p))
            _user32.SetWindowPos(hwnd, None, ox + p.x - p0.x, oy + p.y - p0.y, 0, 0, 0x0001 | 0x0004 | 0x0010)
            time.sleep(0.008)
    finally:
        _dragging.clear()


def _work_area(h: int | None = None) -> _Rect:
    """Area di lavoro (schermo senza barra delle applicazioni) del monitor della finestra, o del principale."""
    wa = _Rect()
    if h:
        class _MI(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("mon", _Rect), ("work", _Rect), ("flags", ctypes.c_ulong)]
        mi = _MI()
        mi.cb = ctypes.sizeof(_MI)
        mon = _user32.MonitorFromWindow(h, 2)  # MONITOR_DEFAULTTONEAREST
        if mon and _user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
            return mi.work
    _user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(wa), 0)  # SPI_GETWORKAREA
    return wa


def _toggle_max(h: int) -> None:
    """Ingrandisce la *pagina* (non la finestra di Chrome, che ha sopra la barra ritagliata): se si usasse il
    massimizza di Windows resterebbe una fascia vuota in alto. Si porta la finestra a coprire l'area di lavoro
    compensando i margini invisibili, e si ripristina la posizione di prima al secondo clic."""
    if h in _restore:
        x, y, w, hh = _restore.pop(h)
        _user32.SetWindowPos(h, None, x, y, w, hh, 0x0004 | 0x0010)
    else:
        r = _Rect()
        _user32.GetWindowRect(h, ctypes.byref(r))
        w, hh = r.r - r.l, r.b - r.t
        cl, ct, cr, cb = _clip_state.get(h, (0, 0, w, hh))
        wa = _work_area(h)
        _restore[h] = (r.l, r.t, w, hh)
        _user32.SetWindowPos(h, None, wa.l - cl, wa.t - ct, (wa.r - wa.l) + cl + (w - cr), (wa.b - wa.t) + ct + (hh - cb),
                             0x0004 | 0x0010)
    for _ in range(3):  # la regione si adatta alla nuova misura appena Chrome ha ridisegnato
        time.sleep(0.12)
        _clip_titlebar(h)


def window_action(op: str) -> dict:
    """Pulsanti della barra del titolo disegnata nella pagina."""
    wins = _windows()
    if not wins or _user32 is None:
        return {}
    h = wins[0]
    if op == "drag":
        threading.Thread(target=_drag_loop, args=(h,), daemon=True).start()
    elif op == "min":
        _user32.ShowWindow(h, 0)
    elif op == "max":
        _toggle_max(h)
    elif op == "close":
        _user32.PostMessageW(h, 0x10, 0, 0)
    return {"maximized": h in _restore}


def hide_window() -> None:
    for h in _windows():
        _user32.ShowWindow(h, 0)  # SW_HIDE: sparisce anche dalla barra delle app


def close_window() -> None:
    for h in _windows():
        _user32.PostMessageW(h, 0x10, 0, 0)  # WM_CLOSE


def _show(h: int) -> None:
    _user32.ShowWindow(h, 9)  # SW_RESTORE
    _user32.SetForegroundWindow(h)


def _url_file() -> Path:
    d = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "LumenRemote"
    d.mkdir(parents=True, exist_ok=True)
    return d / "panel-url.txt"


def _window_alive() -> bool:
    """La finestra aperta e' collegata a un pannello che risponde? Dopo il riavvio del programma resta orfana."""
    try:
        import urllib.request
        url = _url_file().read_text(encoding="utf-8").strip()
        with urllib.request.urlopen(url + "api/state", timeout=2) as r:  # noqa: S310 (127.0.0.1)
            return r.status == 200
    except Exception:
        return False


def _close_and_wait(secs: float = 3.0) -> None:
    close_window()
    end = time.time() + secs
    while _windows() and time.time() < end:
        time.sleep(0.1)


def _launch(url: str) -> bool:
    exe = _browser()
    if not exe:
        return False
    profile = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "LumenRemote" / "panel-profile"
    profile.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={profile}", "--no-first-run",
                             "--no-default-browser-check", "--window-size=1180,800", "--disable-extensions",
                             "--disable-features=Translate,TranslateUI", "--disable-direct-composition"],
                            creationflags=0x08000000)
    threading.Thread(target=_reveal, args=(proc.pid,), daemon=True, name="lumen-panel-reveal").start()
    return True


def _reveal(pid: int) -> None:
    """Chrome crea la finestra nascosta (con la pagina gia' dentro) e la mostra circa un quarto di secondo dopo.
    In quel momento le si toglie la barra del titolo, cosi' non compare nemmeno per un istante."""
    proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    tops: list[int] = []

    def cb(h, _):
        p = ctypes.c_ulong()
        _user32.GetWindowThreadProcessId(h, ctypes.byref(p))
        cls = ctypes.create_unicode_buffer(64)
        _user32.GetClassNameW(h, cls, 64)
        if p.value == pid and cls.value.startswith("Chrome_WidgetWin"):
            tops.append(h)
        return True
    end = time.time() + 6
    while time.time() < end:
        try:
            tops.clear()
            _user32.EnumWindows(proto(cb), 0)
            for h in tops:
                _clip_titlebar(h)
        except Exception:
            pass
        time.sleep(0.01)


def toggle(app: PanelApp) -> None:
    wins = _windows()
    if wins:
        h = wins[0]
        if _user32.IsWindowVisible(h) and not _user32.IsIconic(h):
            _user32.ShowWindow(h, 0)
        else:
            _show(h)
        return
    _launch(app.url)


def _watch() -> None:
    """Il tasto "riduci a icona" nasconde la finestra (resta solo l'icona nascosta vicino all'orologio)."""
    while True:
        try:
            for h in _windows():
                _set_icon(h)
                _clip_titlebar(h)
                if _user32.IsIconic(h):
                    _user32.ShowWindow(h, 0)
        except Exception:
            pass
        time.sleep(0.15)


class PanelHost:
    """Per l'icona nella barra: avvia il server del pannello e mostra/nasconde la finestra."""

    def __init__(self) -> None:
        orphans = _windows()              # finestre rimaste da un tray precedente: il loro server non c'e' piu'
        self.app = PanelApp()
        self.app.start()
        threading.Thread(target=_watch, daemon=True, name="lumen-panel-watch").start()
        if orphans:
            visible = any(_user32.IsWindowVisible(h) and not _user32.IsIconic(h) for h in orphans)

            def reopen():
                _close_and_wait()
                if visible:
                    _launch(self.app.url)
            threading.Thread(target=reopen, daemon=True, name="lumen-panel-reopen").start()

    def toggle(self) -> None:
        threading.Thread(target=toggle, args=(self.app,), daemon=True).start()


def run() -> int:
    """`lumen panel`: apre la finestra e aspetta che venga chiusa."""
    if sys.platform != "win32":
        print("Il pannello e' disponibile solo su Windows.")
        return 1
    if _windows():
        if _window_alive():
            _show(_windows()[0])
            return 0
        _close_and_wait()
    app = PanelApp()
    app.start()
    if not _launch(app.url):
        print("Serve Google Chrome (o Edge) per aprire il pannello.")
        return 2
    threading.Thread(target=_watch, daemon=True).start()
    seen = False
    for _ in range(100000):
        time.sleep(1)
        if _windows():
            seen = True
        elif seen:
            break
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
