"""Icona di Lumen Remote nella barra di Windows (vicino all'orologio).

    verde  = qualcuno e' collegato al PC
    giallo = pronto: si puo' collegare, ma ora non c'e' nessuno
    rosso  = non collegabile (server fermo o Tailscale non connesso)

Gira nella sessione dell'utente, avviata all'accesso a Windows. Legge lo stato scritto dal server
(vedi status.py): non apre nessuna porta e non ha diritti particolari.
"""

from __future__ import annotations

import ctypes
import logging
import math
import os
import subprocess
import sys
import threading
import time

from . import __version__, status

log = logging.getLogger("lumen.tray")

COLORS = {"green": (46, 204, 113), "yellow": (250, 190, 40), "red": (235, 64, 64)}
MUTEX = "Local\\LumenRemoteTray"


def render_icon(state: str | None, size: int = 64):
    """Icona dell'app (design 'Luce') con il pallino di stato in basso a destra."""
    from PIL import Image, ImageDraw

    ss = 4
    b = size * ss
    v1, v2 = (143, 150, 255), (181, 123, 255)
    base = Image.new("RGBA", (b, b))
    px = base.load()
    for y in range(b):
        for x in range(b):
            t = (x + y) / (2 * b)
            px[x, y] = (*[int(v1[i] + (v2[i] - v1[i]) * t) for i in range(3)], 255)
    mask = Image.new("L", (b, b), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, b - 1, b - 1], radius=int(b * .28), fill=255)
    base.putalpha(mask)
    d = ImageDraw.Draw(base)
    c = b / 2
    d.ellipse([c - b * .27, c - b * .27, c + b * .27, c + b * .27], outline="white", width=max(2, int(b * .075)))
    for k in range(8):
        a = k * math.pi / 4
        d.line([c + math.cos(a) * b * .33, c + math.sin(a) * b * .33,
                c + math.cos(a) * b * .41, c + math.sin(a) * b * .41], fill=(255, 255, 255, 210), width=max(2, int(b * .04)))
    d.ellipse([c - b * .09, c - b * .09, c + b * .09, c + b * .09], fill="white")
    if state:  # senza stato = icona pulita (finestra, barra delle app)
        r = b * .21  # pallino grande: a 16 px deve restare leggibile
        cx = cy = b * .73
        d.ellipse([cx - r * 1.3, cy - r * 1.3, cx + r * 1.3, cy + r * 1.3], fill=(12, 13, 24, 255))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(*COLORS[state], 255))
    return base.resize((size, size), Image.LANCZOS)


def current_state(ts_ok: bool | None = None, listening=None, connections=None) -> tuple[str, str, dict | None]:
    """(colore, descrizione, dati del server).

    `listening` e' una funzione che dice se la porta risponde: serve con un server che non scrive
    lo stato (versione vecchia). In quel caso si sa solo se e' raggiungibile, non se c'e' qualcuno."""
    st = status.read()
    if st is None:
        if ts_ok is not False and listening is not None and listening():
            n = connections() if connections is not None else 0
            if n > 0:
                return "green", "Collegato: qualcuno sta usando il PC", None
            return "yellow", "Pronto: puoi collegarti (non so se c'e' qualcuno)", None
        return "red", "Non collegabile: il servizio Lumen non e' attivo", None
    if ts_ok is False:
        return "red", "Non collegabile: Tailscale non e' connesso", st
    n = int(st.get("active", 0))
    if n > 0:
        return "green", ("Collegato: 1 persona sta usando il PC" if n == 1 else f"Collegato: {n} persone stanno usando il PC"), st
    return "yellow", "Pronto: puoi collegarti, ora non c'e' nessuno", st


def _message(title: str, text: str) -> None:
    ctypes.windll.user32.MessageBoxW(None, text, title, 0x40 | 0x10000 | 0x40000)


def _single_instance() -> bool:
    try:
        import win32api
        import win32event
        import winerror
        handle = win32event.CreateMutex(None, False, MUTEX)
        if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
            return False
        _single_instance.handle = handle  # tiene vivo il mutex
        return True
    except Exception:
        return True


def _icon_class(pystray):
    """Icona che sul tasto destro chiama il nostro menu in stile pannello invece di quello nativo di Windows."""
    class LumenIcon(pystray.Icon):
        right_click = None

        def _on_notify(self, wparam, lparam):
            if lparam == 0x205 and self.right_click:  # WM_RBUTTONUP
                import ctypes
                from ctypes import wintypes
                pt = wintypes.POINT()
                ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
                self.right_click(pt.x, pt.y)
                return
            super()._on_notify(wparam, lparam)
    return LumenIcon


def run() -> int:
    if sys.platform != "win32":
        print("L'icona nella barra e' disponibile solo su Windows.")
        return 1
    try:
        import pystray
    except ImportError:
        print("Manca il componente 'pystray': pip install pystray")
        return 2
    if not _single_instance():
        # gia' in esecuzione (per esempio avviata dal menu Start): apre il pannello invece di uscire in silenzio
        from .panel import run as open_panel_window
        return open_panel_window()

    from .config import Config
    from .netutil import tailscale_ip

    cfg = Config.load()
    stop = threading.Event()
    ts_cache = {"t": 0.0, "ok": True, "ip": None}

    def tailscale_ok() -> bool:
        if time.monotonic() - ts_cache["t"] > 15:
            ip = tailscale_ip()
            ts_cache.update(t=time.monotonic(), ok=ip is not None, ip=ip)
        return ts_cache["ok"]

    def listening() -> bool:
        import socket
        ip = ts_cache["ip"]
        if not ip:
            return False
        try:
            with socket.create_connection((ip, cfg.port), timeout=0.6):
                return True
        except OSError:
            return False

    def connections() -> int:
        from .netutil import established_count
        return established_count(cfg.port)

    def address() -> str:
        st = status.read()
        host = (st or {}).get("bind", [None])[0] if st else None
        host = host if host and host != "127.0.0.1" else ts_cache["ip"]
        port = (st or {}).get("port", cfg.port) if st else cfg.port
        return f"http://{host}:{port}/" if host else ""

    from .panel import PanelHost
    host = PanelHost()

    def open_panel(icon, item):
        host.toggle()  # un'unica finestra: se e' aperta si nasconde (sparisce anche dalla barra delle app)

    def copy_address(icon, item):
        from . import clipboard
        a = address()
        if a and clipboard.set_text(a):
            icon.notify(a, "Indirizzo copiato")
        else:
            icon.notify("Indirizzo non disponibile (Tailscale non connesso?)", "Lumen Remote")

    def show_password(icon, item):
        from . import vault
        pw = vault.recall()
        threading.Thread(target=_message, args=("Lumen Remote", f"Password di accesso:\n\n{pw}" if pw else
                         "Nessuna password salvata su questo PC.\nUsa:  lumen password --remember"), daemon=True).start()

    def doctor(icon, item):
        subprocess.Popen([sys.executable.replace("pythonw.exe", "python.exe"), "-m", "lumen_remote", "doctor"],
                         creationflags=0x00000010)  # CREATE_NEW_CONSOLE

    def control_call(payload: dict, ok_text: str):
        def work():
            from . import control
            try:
                control.call(payload)
                icon.notify(ok_text, "Lumen Remote")
            except Exception as exc:
                icon.notify(f"Non riuscito: {exc}", "Lumen Remote")
        threading.Thread(target=work, daemon=True).start()

    def kick_all(icon_, item):
        control_call({"action": "kick", "ip": "*"}, "Tutti i dispositivi sono stati scollegati.")

    def restart_service(icon_, item):
        control_call({"action": "restart"}, "Riavvio del servizio in corso...")
        host.app.bump()

    def quit_(icon, item):
        from .panel import close_window
        close_window()
        stop.set()
        icon.stop()

    color, text, _ = current_state(tailscale_ok(), listening, connections)
    menu = pystray.Menu(
        pystray.MenuItem(lambda item: current_state(tailscale_ok(), listening, connections)[1], None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Apri il pannello", open_panel, default=True),
        pystray.MenuItem("Scollega tutti", kick_all),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Copia l'indirizzo per il telefono", copy_address),
        pystray.MenuItem("Mostra la password", show_password),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Controlla che tutto funzioni", doctor),
        pystray.MenuItem("Riavvia il servizio", restart_service),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Chiudi tutto (icona e pannello)", quit_),
    )
    icon = _icon_class(pystray)("LumenRemote", render_icon(color), f"Lumen Remote {__version__} - {text}", menu)

    from .traymenu import GlassMenu

    def glass_items() -> list[dict]:
        c, t, _ = current_state(tailscale_ok(), listening, connections)
        try:
            rows = host.app.state()["sessions"]
        except Exception:
            rows = []
        it = [{"k": "status", "text": t, "color": c}, {"k": "sep"},
              {"k": "item", "text": "Apri il pannello", "icon": "", "fn": host.toggle},
              {"k": "sep"}, {"k": "label", "text": "DISPOSITIVI COLLEGATI"}]
        if rows:
            for r in rows:
                it.append({"k": "dev", "text": r["name"], "icon": "", "sub": "Scollega",
                           "fn": lambda ip=r["ip"]: control_call({"action": "kick", "ip": ip}, "Dispositivo scollegato.")})
        else:
            it.append({"k": "item", "text": "Nessuno collegato", "icon": "", "disabled": True})
        it += [{"k": "item", "text": "Scollega tutti", "icon": "", "danger": True, "disabled": not rows,
                "fn": lambda: kick_all(icon, None)},
               {"k": "sep"},
               {"k": "item", "text": "Copia l'indirizzo per il telefono", "icon": "", "fn": lambda: copy_address(icon, None)},
               {"k": "item", "text": "Mostra la password", "icon": "", "fn": lambda: show_password(icon, None)},
               {"k": "sep"},
               {"k": "item", "text": "Controlla che tutto funzioni", "icon": "", "fn": lambda: doctor(icon, None)},
               {"k": "item", "text": "Riavvia il servizio", "icon": "", "fn": lambda: restart_service(icon, None)},
               {"k": "sep"},
               {"k": "item", "text": "Chiudi tutto (icona e pannello)", "icon": "", "danger": True,
                "fn": lambda: quit_(icon, None)}]
        return it

    glass = GlassMenu(glass_items)
    icon.right_click = glass.show

    def watcher() -> None:
        last = color
        while not stop.wait(2.0):
            try:
                c, t, _ = current_state(tailscale_ok(), listening, connections)
            except Exception:
                log.exception("controllo dello stato non riuscito")
                continue
            icon.title = f"Lumen Remote {__version__} - {t}"
            if c != last:
                icon.icon = render_icon(c)
                if c == "green":
                    icon.notify("Qualcuno si e' collegato al tuo PC.", "Lumen Remote")
                elif last == "green" and c == "yellow":
                    icon.notify("Collegamento terminato.", "Lumen Remote")
                last = c

    relaunch = []

    def stale() -> None:
        # il servizio e' stato aggiornato: anche questo programma riparte, cosi' usa il codice nuovo
        if os.environ.get("LUMEN_TRAY_RELAUNCHED"):
            return
        relaunch.append(True)
        stop.set()
        icon.stop()

    host.app.on_stale = stale
    icon.run(setup=lambda i: (setattr(i, "visible", True), threading.Thread(target=watcher, daemon=True).start()))
    if relaunch:
        code = ("import time,subprocess,sys;time.sleep(2);"
                "subprocess.Popen([sys.executable,'-m','lumen_remote','tray'])")
        subprocess.Popen([sys.executable, "-c", code], env={**os.environ, "LUMEN_TRAY_RELAUNCHED": "1"},
                         creationflags=0x08000000)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
