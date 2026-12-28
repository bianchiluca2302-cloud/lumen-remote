"""Comando `lumen`."""

from __future__ import annotations

import argparse
import asyncio
import getpass
import logging
import logging.handlers
import os
import subprocess
import sys
import time

from . import __version__
from .auth import MIN_PASSWORD_LEN, generate_password, hash_password
from .config import DEFAULT_PORT, Config, log_dir

TASK_NAME = "LumenRemote"
log = logging.getLogger("lumen")


def out(*parts: str) -> None:
    """print che non esplode quando non c'e' una console (avvio automatico con pythonw)."""
    if sys.stdout is not None:
        try:
            print(*parts, flush=True)
        except UnicodeEncodeError:
            print(*(p.encode("ascii", "replace").decode() for p in parts), flush=True)


def setup_logging(quiet: bool, verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    handlers: list[logging.Handler] = [
        logging.handlers.RotatingFileHandler(log_dir() / "lumen.log", maxBytes=1_000_000,
                                             backupCount=3, encoding="utf-8")
    ]
    if not quiet and sys.stderr is not None:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=level, handlers=handlers,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s", force=True)


# --------------------------------------------------------------------------- password


def _prompt_new_password() -> str:
    while True:
        pw = getpass.getpass(f"Scegli una password (minimo {MIN_PASSWORD_LEN} caratteri, invio = generane una): ")
        if not pw:
            pw = generate_password()
            out(f"\n  Password generata: {pw}\n  Su questo PC la rivedi con:  lumen password --show\n")
            return pw
        if len(pw) < MIN_PASSWORD_LEN:
            out(f"  Troppo corta: servono almeno {MIN_PASSWORD_LEN} caratteri.")
            continue
        if getpass.getpass("Ripetila: ") != pw:
            out("  Le due password non coincidono.")
            continue
        return pw


def ensure_password(cfg: Config) -> bool:
    """Garantisce che esista una password. Ritorna False se non si puo' impostare."""
    if cfg.password:
        return True
    env = os.environ.get("LUMEN_PASSWORD")
    if env:
        if len(env) < MIN_PASSWORD_LEN:
            out(f"LUMEN_PASSWORD e' troppo corta (minimo {MIN_PASSWORD_LEN} caratteri).")
            return False
        cfg.password = hash_password(env)
    elif sys.stdin is not None and sys.stdin.isatty():
        out("Prima configurazione: serve una password per accedere dal telefono.\n")
        from . import vault
        pw = _prompt_new_password()
        vault.remember(pw)
        cfg.password = hash_password(pw)
    else:
        out("Nessuna password impostata. Esegui `lumen password` in un terminale.")
        return False
    cfg.save()
    return True


def _user_config() -> Config:
    """La configurazione dell'utente (quella di sistema non e' leggibile senza diritti di amministratore)."""
    from .config import CONFIG_ENV, user_dir
    if os.environ.get(CONFIG_ENV):
        return Config.load()
    return Config.load(user_dir() / "config.json")


def cmd_password_show() -> int:
    from . import vault
    from .auth import verify_password
    pw = vault.recall()
    if pw is None:
        out("Nessuna password salvata da rivedere su questo PC (o salvata da un altro account Windows).")
        out("Se la ricordi:   lumen password --remember")
        out("Altrimenti:      lumen password   (ne imposti una nuova)")
        return 1
    current = _user_config().password
    out(f"\n  Password di Lumen Remote:  {pw}\n")
    if current and not verify_password(pw, current):
        out("  ! Attenzione: non coincide piu' con la password configurata (e' stata cambiata altrove).")
        return 1
    return 0


def cmd_password_remember() -> int:
    from . import vault
    from .auth import verify_password
    current = _user_config().password
    if not current:
        out("Nessuna password configurata: esegui `lumen password`.")
        return 1
    pw = os.environ.get("LUMEN_PASSWORD") or getpass.getpass("Password attuale di Lumen Remote: ")
    if not verify_password(pw, current):
        out("Password non corretta: non salvata.")
        return 1
    if not vault.remember(pw):
        out("Non e' stato possibile salvarla (serve Windows).")
        return 1
    out("Fatto: da ora la rivedi con  lumen password --show")
    return 0


def cmd_password(args, cfg: Config) -> int:
    if args.show:
        return cmd_password_show()
    if args.remember:
        return cmd_password_remember()
    if args.generate:
        pw = generate_password()
        out(f"Nuova password: {pw}")
    else:
        pw = _prompt_new_password()
    cfg.password = hash_password(pw)
    from . import vault
    from .config import user_dir
    if vault.remember(pw):
        out("(La puoi rivedere su questo PC con  lumen password --show)")
    cfg.save(user_dir() / "config.json" if not os.environ.get("LUMEN_CONFIG_DIR") else None)
    from .setup import sync_if_service
    code = sync_if_service("Il servizio Lumen e' installato: lo aggiorno con la nuova password (finestra UAC).")
    out("Password aggiornata." if code == 0 else "Password salvata, ma il servizio non e' stato aggiornato.")
    return code


# ------------------------------------------------------------------------------ config


def apply_overrides(cfg: Config, args) -> None:
    if getattr(args, "port", None):
        cfg.port = args.port
    if getattr(args, "bind", None):
        cfg.bind = args.bind
    root = getattr(args, "files_root", None)
    if root is not None:
        cfg.files_root = "" if root.lower() == "any" else root
    if getattr(args, "no_power", False):
        cfg.allow_power = False
    if getattr(args, "max_clients", None):
        cfg.max_clients = args.max_clients


def cmd_config(args, cfg: Config) -> int:
    apply_overrides(cfg, args)
    cfg.save()
    out(f"Configurazione salvata in {cfg.path}")
    out(f"  porta: {cfg.port}   bind: {cfg.bind}   cartella file: {cfg.effective_files_root() or '(tutto il disco)'}")
    out(f"  alimentazione da remoto: {'si' if cfg.allow_power else 'no'}   client massimi: {cfg.max_clients}")
    return 0


# ---------------------------------------------------------------------------- avvio auto


def autostart_command() -> str:
    if getattr(sys, "frozen", False):
        windowless = os.path.join(os.path.dirname(sys.executable), "lumenw.exe")
        exe = windowless if os.path.exists(windowless) else sys.executable
        return f'"{exe}" run --quiet'
    py = sys.executable
    pyw = os.path.join(os.path.dirname(py), "pythonw.exe")
    if os.path.exists(pyw):
        py = pyw
    return f'"{py}" -m lumen_remote run --quiet'


def cmd_autostart(args, cfg: Config) -> int:
    if sys.platform != "win32":
        out("L'avvio automatico e' disponibile solo su Windows.")
        return 1
    no_window = 0x08000000
    if args.action == "enable":
        res = subprocess.run(["schtasks", "/Create", "/TN", TASK_NAME, "/TR", autostart_command(),
                              "/SC", "ONLOGON", "/RL", "LIMITED", "/F"],
                             capture_output=True, text=True, creationflags=no_window)
        ok = res.returncode == 0
        out("Avvio automatico attivato: Lumen parte quando accedi a Windows." if ok
            else f"Non riuscito: {(res.stderr or res.stdout).strip()}")
        return 0 if ok else 1
    if args.action == "disable":
        res = subprocess.run(["schtasks", "/Delete", "/TN", TASK_NAME, "/F"],
                             capture_output=True, text=True, creationflags=no_window)
        out("Avvio automatico disattivato." if res.returncode == 0 else "L'avvio automatico non era attivo.")
        return 0
    res = subprocess.run(["schtasks", "/Query", "/TN", TASK_NAME], capture_output=True, text=True,
                         creationflags=no_window)
    out("Avvio automatico: attivo" if res.returncode == 0 else "Avvio automatico: non attivo")
    return 0


# ------------------------------------------------------------------------------- run


def resolve_hosts(cfg: Config, tailscale_https: bool, wait: float = 0) -> list[str]:
    from .netutil import tailscale_ip

    if cfg.bind == "auto":
        ip = tailscale_ip()
        # All'avvio del PC Tailscale puo' arrivare dopo il servizio: aspetta invece di ripiegare
        # sul loopback (e restarci fino al riavvio successivo).
        deadline = time.monotonic() + wait
        while not ip and time.monotonic() < deadline:
            time.sleep(3)
            ip = tailscale_ip()
        if ip:
            hosts = [ip]
        else:
            out("! Tailscale non trovato o non connesso: ascolto solo su questo PC (127.0.0.1).")
            out("  Installa e accedi a Tailscale, poi riavvia Lumen.")
            hosts = ["127.0.0.1"]
    else:
        hosts = [cfg.bind]
        if cfg.bind in ("0.0.0.0", "::"):
            out("! Attenzione: ascolto su tutte le interfacce, anche la rete locale. Preferisci l'IP Tailscale.")
    if tailscale_https and "127.0.0.1" not in hosts:
        hosts.append("127.0.0.1")
    return hosts


def print_banner(cfg: Config, hosts: list[str], https_url: str | None) -> None:
    from .netutil import print_qr

    out("")
    out(f"  Lumen Remote {__version__}")
    primary = https_url or f"http://{hosts[0]}:{cfg.port}"
    out(f"  Apri dal telefono: {primary}")
    if https_url:
        out(f"  (alternativa senza HTTPS: http://{hosts[0]}:{cfg.port})")
    out("")
    if sys.stdout is not None and sys.stdout.isatty():
        print_qr(primary)
    out("  Premi Ctrl+C per fermare.\n")


def cmd_run(args, cfg: Config) -> int:
    from .memory import keep_in_ram
    from .netutil import enable_tailscale_https, tailscale_dns_name
    from .server import serve

    apply_overrides(cfg, args)
    if not ensure_password(cfg):
        return 2

    want_https = args.tailscale_https or cfg.tailscale_https
    https_url = None
    hosts = resolve_hosts(cfg, want_https, wait=180 if args.quiet else 0)
    if want_https:
        ok, msg = enable_tailscale_https(cfg.port)
        name = tailscale_dns_name() if ok else None
        if ok and name:
            https_url = f"https://{name}/"
        else:
            out(f"! HTTPS Tailscale non attivato: {msg}")
            out("  Abilita HTTPS nel pannello Tailscale (DNS > HTTPS Certificates) e riprova.")

    if not args.quiet:
        print_banner(cfg, hosts, https_url)
    log.info("Lumen Remote %s in ascolto su %s:%d", __version__, ",".join(hosts), cfg.port)

    keep_in_ram()

    # All'avvio del PC la rete Tailscale puo' non essere ancora pronta: qualche tentativo.
    attempts = 12 if args.quiet else 1
    for attempt in range(attempts):
        try:
            asyncio.run(serve(cfg, hosts, cfg.port))
            return 0
        except KeyboardInterrupt:
            out("\nArresto.")
            return 0
        except OSError as exc:
            log.warning("avvio fallito (%s), tentativo %d/%d", exc, attempt + 1, attempts)
            if attempt + 1 >= attempts:
                out(f"Impossibile ascoltare su {','.join(hosts)}:{cfg.port}: {exc}")
                return 1
            time.sleep(5)
            hosts = resolve_hosts(cfg, want_https, wait=60)
    return 1


# ------------------------------------------------------------------- setup e servizio


def cmd_setup(args, cfg: Config) -> int:
    from .setup import auto_setup, wizard
    if args.auto or args.dry_run:
        return auto_setup(assume_yes=args.yes, dry_run=args.dry_run)
    return wizard()


def cmd_panel(args, cfg: Config) -> int:
    from .panel import run
    return run()


def cmd_tray(args, cfg: Config) -> int:
    from .tray import run
    return run()


def cmd_doctor(args, cfg: Config) -> int:
    from .setup import doctor
    return doctor()


def cmd_service(args, cfg: Config) -> int:
    from . import setup as st

    action = args.action
    if action == "status":
        state = st.service_state()
        out({"running": "Servizio: attivo", "stopped": "Servizio: fermo",
             "missing": "Servizio: non installato (esegui `lumen setup`)"}.get(state, f"Servizio: {state}"))
        return 0
    if action == "sync":
        return st.elevated_or_direct(["service", "sync"], st.do_sync)
    if action == "install":
        fw = not getattr(args, "no_firewall", False)
        return st.elevated_or_direct(["service", "install", "--firewall" if fw else "--no-firewall"],
                                     lambda: st.do_install(cfg.port, fw))
    if action == "uninstall":
        return st.elevated_or_direct(["service", "uninstall"], st.do_uninstall)
    return st.elevated_or_direct(["service", action], lambda: st.do_control(action))


# ------------------------------------------------------------------------------ main


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="lumen", description="Lumen Remote: controlla il PC dal telefono via Tailscale.")
    p.add_argument("--version", action="version", version=f"lumen {__version__}")
    sub = p.add_subparsers(dest="command")

    def common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--port", type=int, help=f"porta (default {DEFAULT_PORT})")
        sp.add_argument("--bind", help="IP su cui ascoltare (default: IP Tailscale)")
        sp.add_argument("--files-root", help="cartella radice del file manager, oppure 'any' per tutto il disco")
        sp.add_argument("--no-power", action="store_true", help="disattiva spegnimento, riavvio e blocco da remoto")
        sp.add_argument("--max-clients", type=int, help="sessioni contemporanee (default 2)")

    run = sub.add_parser("run", help="avvia il server (default)")
    common(run)
    run.add_argument("--tailscale-https", action="store_true",
                     help="pubblica anche in HTTPS con `tailscale serve` (serve per appunti e installazione come app)")
    run.add_argument("--quiet", action="store_true", help="nessun output a terminale, solo file di log")
    run.add_argument("-v", "--verbose", action="store_true")

    cfg = sub.add_parser("config", help="salva le impostazioni")
    common(cfg)

    pw = sub.add_parser("password", help="imposta o cambia la password")
    pwg = pw.add_mutually_exclusive_group()
    pwg.add_argument("--generate", action="store_true", help="genera una password casuale")
    pwg.add_argument("--show", action="store_true", help="mostra la password attuale (solo su questo PC, dal tuo account)")
    pwg.add_argument("--remember", action="store_true",
                     help="salva la password attuale per poterla rivedere con --show")

    setup = sub.add_parser("setup", help="procedura guidata passo passo (consigliata alla prima installazione)")
    setup.add_argument("--auto", action="store_true",
                       help="installazione automatica: mostra il piano, chiede conferma e fa tutto da sola")
    setup.add_argument("--yes", action="store_true", help="con --auto: non chiedere conferma")
    setup.add_argument("--dry-run", action="store_true", help="mostra solo il piano, senza modificare nulla")
    sub.add_parser("panel", help="finestra grande: chi e' collegato, indirizzo, password, diagnosi")
    sub.add_parser("tray", help="icona nella barra di Windows: verde collegato, giallo pronto, rossa non collegabile")
    sub.add_parser("doctor", help="controlla che tutto funzioni e suggerisce le correzioni")

    svc = sub.add_parser("service", help="servizio di sistema (login, UAC e Ctrl+Alt+Canc)")
    svc.add_argument("action", choices=["install", "uninstall", "start", "stop", "restart", "status", "sync"])
    fwg = svc.add_mutually_exclusive_group()
    fwg.add_argument("--firewall", action="store_true", help="apre la porta solo alla rete Tailscale (default)")
    fwg.add_argument("--no-firewall", action="store_true")

    auto = sub.add_parser("autostart", help="avvio automatico all'accesso a Windows")
    auto.add_argument("action", choices=["enable", "disable", "status"])
    return p


def main(argv: list[str] | None = None) -> int:
    if sys.platform == "win32":
        for stream in (sys.stdout, sys.stderr):
            if stream is not None and hasattr(stream, "reconfigure"):
                try:
                    stream.reconfigure(encoding="utf-8", errors="replace")
                except (OSError, ValueError):
                    pass

    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        args = parser.parse_args(["run", *(argv or [])])
    setup_logging(quiet=getattr(args, "quiet", False), verbose=getattr(args, "verbose", False))
    cfg = Config.load()

    handlers = {"run": cmd_run, "config": cmd_config, "password": cmd_password, "autostart": cmd_autostart,
                "setup": cmd_setup, "doctor": cmd_doctor, "tray": cmd_tray, "panel": cmd_panel, "service": cmd_service}
    return handlers[args.command](args, cfg)
