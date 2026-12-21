"""Procedura guidata (`lumen setup`), gestione del servizio e diagnosi (`lumen doctor`)."""

from __future__ import annotations

import ctypes
import getpass
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from ctypes import wintypes as wt
from pathlib import Path

from . import __version__
from .auth import MIN_PASSWORD_LEN, generate_password, hash_password
from .config import Config, machine_dir, user_dir
from .netutil import enable_tailscale_https, tailscale_dns_name, tailscale_ip

NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
SERVICE = "LumenRemote"
FIREWALL_RULE = "Lumen Remote"


def say(*parts: str) -> None:
    print(*parts, flush=True)


# ---------------------------------------------------------------------------- utilita'


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def run_elevated(args: list[str]) -> int:
    """Rilancia `lumen <args>` con i diritti di amministratore (finestra UAC) e aspetta la fine."""
    if getattr(sys, "frozen", False):
        exe, params = sys.executable, args
    else:
        exe, params = sys.executable, ["-m", "lumen_remote", *args]

    class SEI(ctypes.Structure):
        _fields_ = [("cbSize", wt.DWORD), ("fMask", wt.ULONG), ("hwnd", wt.HWND), ("lpVerb", wt.LPCWSTR),
                    ("lpFile", wt.LPCWSTR), ("lpParameters", wt.LPCWSTR), ("lpDirectory", wt.LPCWSTR),
                    ("nShow", ctypes.c_int), ("hInstApp", wt.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                    ("lpClass", wt.LPCWSTR), ("hkeyClass", wt.HKEY), ("dwHotKey", wt.DWORD),
                    ("hIcon", wt.HANDLE), ("hProcess", wt.HANDLE)]

    sei = SEI()
    sei.cbSize = ctypes.sizeof(SEI)
    sei.fMask = 0x00000040  # SEE_MASK_NOCLOSEPROCESS
    sei.lpVerb = "runas"
    sei.lpFile = exe
    sei.lpParameters = subprocess.list2cmdline(params)
    sei.lpDirectory = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
    sei.nShow = 1
    if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(sei)):
        return 1223  # annullato dall'utente
    ctypes.windll.kernel32.WaitForSingleObject(sei.hProcess, 0xFFFFFFFF)
    code = wt.DWORD()
    ctypes.windll.kernel32.GetExitCodeProcess(sei.hProcess, ctypes.byref(code))
    ctypes.windll.kernel32.CloseHandle(sei.hProcess)
    return code.value


def ask_yes(question: str, default: bool = True) -> bool:
    hint = "S/n" if default else "s/N"
    while True:
        a = input(f"{question} [{hint}] ").strip().lower()
        if not a:
            return default
        if a in ("s", "si", "sì", "y", "yes"):
            return True
        if a in ("n", "no"):
            return False


def step(n: int, total: int, title: str) -> None:
    say(f"\n[{n}/{total}] {title}")
    say("-" * (len(title) + 8))


def sc(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["sc", *args], capture_output=True, text=True, creationflags=NO_WINDOW)


# ------------------------------------------------------------------------------ stato


def service_state() -> str:
    """'running', 'stopped', 'missing' o altro stato grezzo."""
    out = sc("query", SERVICE)
    if out.returncode != 0:
        return "missing"
    for line in out.stdout.splitlines():
        if "STATE" in line or "STATO" in line:
            low = line.lower()
            if "running" in low:
                return "running"
            if "stopped" in low:
                return "stopped"
            return line.split()[-1].lower()
    return "unknown"


def pywin32_ok() -> bool:
    try:
        import win32serviceutil  # noqa: F401
        return True
    except ImportError:
        return False


# ------------------------------------------------------------------ servizio (admin)


def _secure_machine_dir() -> None:
    d = machine_dir()
    d.mkdir(parents=True, exist_ok=True)
    subprocess.run(["icacls", str(d), "/inheritance:r", "/grant:r", "*S-1-5-18:(OI)(CI)F",
                    "*S-1-5-32-544:(OI)(CI)F"], capture_output=True, creationflags=NO_WINDOW)


RUN_KEY = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "LumenRemoteTray"


def _secure_status_dir() -> None:
    """Cartella dello stato per l'icona nella barra: scrive solo SYSTEM/admin, leggono tutti."""
    from .status import public_dir
    d = public_dir()
    d.mkdir(parents=True, exist_ok=True)
    subprocess.run(["icacls", str(d), "/inheritance:r", "/grant:r", "*S-1-5-18:(OI)(CI)F",
                    "*S-1-5-32-544:(OI)(CI)F", "*S-1-5-32-545:(OI)(CI)RX"],
                   capture_output=True, creationflags=NO_WINDOW)


def tray_command() -> str:
    exe = sys.executable
    w = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if os.path.exists(w):
        exe = w
    return f'"{exe}" -m lumen_remote tray'


def _register_tray() -> None:
    """Avvia l'icona nella barra a ogni accesso a Windows (per tutti gli utenti)."""
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, RUN_VALUE, 0, winreg.REG_SZ, tray_command())


def _unregister_tray() -> None:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, RUN_VALUE)
    except OSError:
        pass


def _open_firewall(port: int) -> None:
    subprocess.run(["netsh", "advfirewall", "firewall", "delete", "rule", f"name={FIREWALL_RULE}"],
                   capture_output=True, creationflags=NO_WINDOW)
    subprocess.run(["netsh", "advfirewall", "firewall", "add", "rule", f"name={FIREWALL_RULE}",
                    "dir=in", "action=allow", "protocol=TCP", f"localport={port}",
                    "remoteip=100.64.0.0/10"], capture_output=True, creationflags=NO_WINDOW)


def prepare_service_host() -> str | None:
    """In un venv prepara pythonservice.exe dentro Scripts e ritorna il suo percorso (None fuori dai venv,
    dove va bene quello scelto da pywin32).

    pywin32 lo mette nella radice del venv, ma site.py ricava sys.prefix dalla cartella SOPRA l'eseguibile:
    dalla radice non trova site-packages ("No module named 'servicemanager'", errore 1053). In Scripts il
    prefix torna il venv. Li' servono anche python3xx.dll, vcruntime e pywintypes (senza: C0000135)."""
    import glob

    if sys.prefix == sys.base_prefix:
        return None
    scripts = os.path.join(sys.prefix, "Scripts")
    target = os.path.join(scripts, "pythonservice.exe")
    candidates = [os.path.join(sys.prefix, "pythonservice.exe")]
    sources = []
    for base in {sys.base_exec_prefix, sys.base_prefix}:
        sources += glob.glob(os.path.join(base, "python3*.dll")) + glob.glob(os.path.join(base, "vcruntime140*.dll"))
    for sp in sys.path:
        sources += glob.glob(os.path.join(sp, "pywin32_system32", "*.dll"))
        candidates.append(os.path.join(sp, "win32", "pythonservice.exe"))
    exe = next((c for c in candidates if os.path.isfile(c)), None)
    if exe:
        shutil.copy2(exe, target)
    elif not os.path.isfile(target):
        raise FileNotFoundError("pythonservice.exe non trovato: reinstalla pywin32")
    for src in sources:
        dst = os.path.join(scripts, os.path.basename(src))
        if not os.path.exists(dst):
            shutil.copy2(src, dst)
    return target

def do_install(port: int, open_firewall: bool) -> int:
    """Eseguito da amministratore: copia la configurazione, installa e avvia il servizio."""
    if not is_admin():
        say("Servono i diritti di amministratore.")
        return 5
    if not pywin32_ok():
        say("Manca il componente 'pywin32'. Installalo con:  pip install pywin32")
        return 2
    import win32service
    import win32serviceutil

    from . import service as svc

    cfg = Config.load(user_dir() / "config.json") if (user_dir() / "config.json").exists() else Config.load()
    if not cfg.password:
        say("Nessuna password impostata: esegui prima `lumen setup`.")
        return 2
    cfg.port = port or cfg.port
    _secure_machine_dir()
    _secure_status_dir()
    cfg.save(machine_dir() / "config.json")
    say(f"Configurazione di sistema salvata in {machine_dir()}")

    if service_state() != "missing":
        try:
            win32serviceutil.StopService(SERVICE)
        except Exception:
            pass
        time.sleep(1)
        win32serviceutil.RemoveService(SERVICE)
        time.sleep(1)

    exe_name = None
    try:
        exe_name = prepare_service_host()
    except Exception as exc:
        say(f"Attenzione: preparazione del servizio non completa ({exc}).")
    win32serviceutil.InstallService(
        "lumen_remote.service.LumenService", svc.SERVICE_NAME, svc.SERVICE_DISPLAY,
        startType=win32service.SERVICE_AUTO_START, description=svc.SERVICE_DESCRIPTION, exeName=exe_name)
    # Se il servizio cade, Windows lo riavvia da solo dopo 5 secondi.
    sc("failure", SERVICE, "reset=", "86400", "actions=", "restart/5000/restart/5000/restart/5000")
    start_error = None
    try:
        win32serviceutil.StartService(SERVICE)
    except Exception as exc:  # firewall e icona vanno comunque configurati
        start_error = exc
    if open_firewall:
        _open_firewall(cfg.port)
        say(f"Porta {cfg.port} aperta solo agli indirizzi Tailscale.")
    try:
        _register_tray()
        say("Icona nella barra di Windows: parte da sola a ogni accesso (verde collegato, giallo pronto, rosso non collegabile).")
    except OSError as exc:
        say(f"Icona nella barra non registrata: {exc}")
    for _ in range(15):
        if service_state() == "running":
            say("Servizio avviato.")
            return 0
        time.sleep(1)
    if start_error is not None:
        say(f"Avvio del servizio non riuscito: {start_error}")
    say("Il servizio e' installato ma non risulta avviato: esegui `lumen doctor` e guarda service.log in "
        f"{machine_dir()}")
    if sys.stdin is not None and sys.stdin.isatty():  # la finestra di amministratore si chiuderebbe subito
        try:
            input("Premi Invio per chiudere...")
        except EOFError:
            pass
    return 1


def do_sync() -> int:
    """Copia la configurazione dell'utente nella cartella di sistema e riavvia il servizio."""
    if not is_admin():
        return 5
    src = user_dir() / "config.json"
    if not src.exists() or service_state() == "missing":
        say("Niente da sincronizzare.")
        return 0
    _secure_machine_dir()
    Config.load(src).save(machine_dir() / "config.json")
    if pywin32_ok():
        import win32serviceutil
        try:
            win32serviceutil.RestartService(SERVICE)
        except Exception as exc:
            say(f"Configurazione aggiornata ma il riavvio non e' riuscito: {exc}")
            return 1
    say("Configurazione aggiornata e servizio riavviato.")
    return 0


def sync_if_service(cfg_changed_msg: str = "") -> int:
    """Se il servizio e' installato, porta le modifiche alla configurazione anche a lui (finestra UAC)."""
    if service_state() == "missing":
        return 0
    if cfg_changed_msg:
        say(cfg_changed_msg)
    return elevated_or_direct(["service", "sync"], do_sync)


def do_uninstall() -> int:
    if not is_admin():
        return 5
    if pywin32_ok() and service_state() != "missing":
        import win32serviceutil
        try:
            win32serviceutil.StopService(SERVICE)
        except Exception:
            pass
        time.sleep(1)
        win32serviceutil.RemoveService(SERVICE)
    subprocess.run(["netsh", "advfirewall", "firewall", "delete", "rule", f"name={FIREWALL_RULE}"],
                   capture_output=True, creationflags=NO_WINDOW)
    _unregister_tray()
    cfg_file = machine_dir() / "config.json"
    if cfg_file.exists():  # senza questo file Lumen torna a usare la configurazione dell'utente
        cfg_file.rename(machine_dir() / "config.removed.json")
    say("Servizio rimosso.")
    return 0


def do_control(action: str) -> int:
    if not is_admin():
        return 5
    import win32serviceutil
    try:
        if action == "start":
            win32serviceutil.StartService(SERVICE)
        elif action == "stop":
            win32serviceutil.StopService(SERVICE)
        elif action == "restart":
            win32serviceutil.RestartService(SERVICE)
    except Exception as exc:
        say(f"Non riuscito: {exc}")
        return 1
    return 0


def elevated_or_direct(args: list[str], direct) -> int:
    """Esegue direttamente se sei gia' amministratore, altrimenti chiede l'elevazione (finestra UAC)."""
    if is_admin():
        return direct()
    say("Windows chiedera' il permesso di amministratore: conferma la finestra che compare.")
    code = run_elevated(args)
    if code == 1223:
        say("Permesso negato: non e' stato fatto nulla.")
    return code


# ----------------------------------------------------------------------------- doctor


def check_port(host: str, port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://{host}:{port}/", timeout=3) as r:
            return r.status == 200
    except (urllib.error.URLError, OSError):
        return False


def doctor(fix: bool = True) -> int:
    say(f"Lumen Remote {__version__} - diagnosi\n")
    problems = 0

    def result(ok: bool, label: str, hint: str = "") -> None:
        nonlocal problems
        say(("  OK     " if ok else "  PROBLEMA ") + label)
        if not ok:
            problems += 1
            if hint:
                say(f"         -> {hint}")

    cfg = Config.load()
    result(bool(cfg.password), "password impostata", "esegui `lumen setup` o `lumen password`")

    ts = shutil.which("tailscale") or os.path.exists(r"C:\Program Files\Tailscale\tailscale.exe")
    result(bool(ts), "Tailscale installato", "winget install Tailscale.Tailscale")
    ip = tailscale_ip() if ts else None
    result(bool(ip), f"Tailscale connesso{f' ({ip})' if ip else ''}",
           "apri Tailscale e accedi; poi esegui di nuovo la diagnosi")

    state = service_state()
    result(state == "running", f"servizio Lumen: {'attivo' if state == 'running' else state}",
           "esegui `lumen setup` (serve per login, UAC e Ctrl+Alt+Canc)" if state == "missing"
           else "esegui `lumen service start`")
    if state == "running":
        result(pywin32_ok(), "componente pywin32 presente")
    if ip and state == "running":
        result(check_port(ip, cfg.port), f"il server risponde su {ip}:{cfg.port}",
               "controlla il file service.log in " + str(machine_dir()))

    if state != "missing":
        py = " ".join(os.path.realpath(x).lower() for x in {sys.exec_prefix, sys.base_prefix})
        local = os.environ.get("LOCALAPPDATA", "NONE").lower()
        user = os.environ.get("USERPROFILE", "NONE").lower()
        risky = local in py or user in py
        result(not risky, "Python del servizio in una cartella non scrivibile dagli utenti normali",
               "Python e' installato nel tuo profilo: un programma non fidato avviato da te potrebbe "
               "modificarne i file e ottenere i permessi di SYSTEM. Reinstalla Python per tutti gli utenti "
               "(winget install Python.Python.3.12 --scope machine) e rilancia `lumen setup`.")

    if ip:
        fw = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={FIREWALL_RULE}"],
                            capture_output=True, text=True, creationflags=NO_WINDOW)
        result(fw.returncode == 0, "regola firewall per Tailscale",
               "esegui `lumen service install` e rispondi si' alla domanda sul firewall")

    say("")
    if problems:
        say(f"{problems} problemi trovati. Segui i suggerimenti sopra.")
        return 1
    say("Tutto a posto.")
    return 0


# ------------------------------------------------------------------------------ wizard


def _ask_password() -> str:
    while True:
        pw = getpass.getpass(f"Scegli una password (minimo {MIN_PASSWORD_LEN} caratteri) "
                             "oppure premi Invio per generarne una sicura: ")
        if not pw:
            pw = generate_password()
            say(f"\n  Password generata:  {pw}\n  Annotala (su questo PC la rivedi con `lumen password --show`).\n")
            input("  Premi Invio quando l'hai annotata... ")
            return pw
        if len(pw) < MIN_PASSWORD_LEN:
            say(f"  Troppo corta: servono almeno {MIN_PASSWORD_LEN} caratteri.")
            continue
        if getpass.getpass("Ripetila: ") != pw:
            say("  Le due password non coincidono.")
            continue
        return pw


def wizard() -> int:
    if sys.platform != "win32":
        say("La procedura guidata e' disponibile solo su Windows.")
        return 1
    total = 6
    say(f"\nBenvenuto in Lumen Remote {__version__}.")
    say("Ti guido in pochi passi: alla fine potrai controllare questo PC dal telefono.\n")

    cfg = Config.load(user_dir() / "config.json") if (user_dir() / "config.json").exists() else Config.load()

    # 1 - Tailscale
    step(1, total, "Tailscale")
    exe = shutil.which("tailscale") or (r"C:\Program Files\Tailscale\tailscale.exe"
                                         if os.path.exists(r"C:\Program Files\Tailscale\tailscale.exe") else None)
    if not exe:
        say("Tailscale non e' installato. Collega PC e telefono in una rete privata e cifrata.")
        if shutil.which("winget") and ask_yes("Lo installo ora con winget?"):
            subprocess.run(["winget", "install", "--id", "Tailscale.Tailscale", "-e",
                            "--accept-package-agreements", "--accept-source-agreements"])
            say("Installato. Apri Tailscale dalla barra di sistema e accedi, poi premi Invio.")
            input()
        else:
            say("Scaricalo da https://tailscale.com/download, installalo, accedi e rilancia `lumen setup`.")
            return 1
    ip = tailscale_ip()
    while not ip:
        say("Tailscale non e' connesso. Apri Tailscale, accedi al tuo account e attiva la connessione.")
        if not ask_yes("Riprovo?"):
            say("Puoi riprendere in qualsiasi momento con `lumen setup`.")
            return 1
        ip = tailscale_ip()
    say(f"Tailscale connesso: questo PC e' {ip}")
    say("Ricorda di installare Tailscale anche sul telefono, con lo stesso account.")

    # 2 - password
    step(2, total, "Password di accesso")
    if cfg.password and not ask_yes("Hai gia' una password. Vuoi cambiarla?", default=False):
        say("Password esistente mantenuta.")
    else:
        from . import vault
        new_pw = _ask_password()
        vault.remember(new_pw)
        cfg.password = hash_password(new_pw)

    # 3 - opzioni
    step(3, total, "Cosa puoi fare dal telefono")
    cfg.allow_power = ask_yes("Permetto blocco, sospensione, riavvio e spegnimento del PC?", cfg.allow_power)
    if ask_yes("Permetto al file manager di vedere tutto il disco? (altrimenti solo la tua cartella utente)",
               default=cfg.files_root == ""):
        cfg.files_root = ""
    else:
        cfg.files_root = None
    cfg.tailscale_https = ask_yes(
        "Attivo anche l'indirizzo HTTPS? (serve per copiare e incollare e per installare l'app sul telefono)",
        cfg.tailscale_https)
    cfg.save(user_dir() / "config.json")

    # 4 - servizio
    step(4, total, "Servizio di sistema")
    say("Con il servizio Lumen parte da solo all'accensione e puo' controllare anche la schermata di")
    say("accesso di Windows, le finestre UAC e inviare Ctrl+Alt+Canc.")
    if ask_yes("Installo il servizio? (Windows chiedera' il permesso di amministratore)"):
        if not pywin32_ok():
            say("Installo il componente mancante 'pywin32'...")
            subprocess.run([sys.executable, "-m", "pip", "install", "--user", "pywin32"], check=False)
        fw = ask_yes("Apro la porta nel firewall di Windows solo per la rete Tailscale?")
        args = ["service", "install", "--firewall" if fw else "--no-firewall"]
        code = elevated_or_direct(args, lambda: do_install(cfg.port, fw))
        if code != 0:
            say("L'installazione del servizio non e' riuscita: usa `lumen doctor` per capire perche'.")
            say("Puoi comunque usare Lumen senza servizio con `lumen`.")
    else:
        say("Va bene: potrai farlo piu' avanti con `lumen service install`.")

    # 5 - HTTPS
    step(5, total, "Indirizzo di accesso")
    url = f"http://{ip}:{cfg.port}/"
    if cfg.tailscale_https:
        ok, msg = enable_tailscale_https(cfg.port)
        name = tailscale_dns_name() if ok else None
        if ok and name:
            url = f"https://{name}/"
        else:
            say(f"HTTPS non attivato ({msg}).")
            say("Abilita i certificati HTTPS nel pannello Tailscale (DNS > HTTPS Certificates).")
    service_up = service_state() == "running"
    if not service_up:
        say("Il servizio non e' attivo: avvia Lumen con `lumen`.")

    # 6 - fatto
    step(6, total, "Pronto")
    say(f"Apri dal telefono (collegato a Tailscale):  {url}")
    try:
        from .netutil import print_qr
        print_qr(url)
    except Exception:
        pass
    say("Inserisci la password che hai scelto. Su iPhone o Android puoi aggiungere la pagina alla Home.")
    say("Per controllare che sia tutto a posto: `lumen doctor`.\n")
    return 0


# ------------------------------------------------------------------- setup automatico

TAILSCALE_MSI = "https://pkgs.tailscale.com/stable/tailscale-setup-latest-amd64.msi"


def tailscale_exe() -> str | None:
    found = shutil.which("tailscale")
    if found:
        return found
    p = r"C:\Program Files\Tailscale\tailscale.exe"
    return p if os.path.exists(p) else None


def plan_items(cfg: Config) -> list[tuple[bool, str, str]]:
    """(da_fare, titolo, dettaglio) per ogni cosa che il setup installa o modifica."""
    items = []
    items.append((tailscale_exe() is None, "Tailscale (rete privata cifrata tra PC e telefono)",
                  "installazione con winget oppure download ufficiale da tailscale.com; "
                  "poi accedi con il tuo account nel browser"))
    items.append((not pywin32_ok(), "Componente Python 'pywin32' (necessario al servizio Windows)",
                  "installato con pip nell'ambiente di Lumen"))
    items.append((not cfg.password, "Password di accesso",
                  "generata in modo casuale e mostrata una sola volta; salvata solo come hash"))
    state = service_state()
    items.append((state != "running", "Servizio Windows 'Lumen Remote' (avvio automatico, come SYSTEM)",
                  "permette di controllare schermata di accesso, UAC e Ctrl+Alt+Canc; "
                  "chiede una conferma di amministratore"))
    fw = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={FIREWALL_RULE}"],
                        capture_output=True, text=True, creationflags=NO_WINDOW)
    items.append((fw.returncode != 0, f"Regola firewall: porta {cfg.port} aperta solo alla rete Tailscale",
                  "indirizzi 100.64.0.0/10, nessun accesso da Internet o dalla rete locale"))
    items.append((True, "Configurazione in C:\\ProgramData\\LumenRemote",
                  "leggibile solo da SYSTEM e amministratori; file manager limitato alla tua cartella utente, "
                  "controllo di alimentazione abilitato (modificabili con `lumen config`)"))
    return items


def show_plan(items: list[tuple[bool, str, str]]) -> bool:
    say("\nEcco cosa fara' questa installazione:\n")
    for todo, title, detail in items:
        tag = "DA FARE" if todo else "gia' ok"
        say(f"  [{tag}]  {title}")
        say(f"             {detail}")
    say("\nNon verra' inviato nulla a Internet oltre ai download ufficiali di Tailscale e dei componenti Python.")
    say("Puoi annullare o rimuovere tutto in seguito con `lumen service uninstall`.\n")
    return any(todo for todo, _, _ in items)


def install_tailscale() -> bool:
    if shutil.which("winget"):
        say("Installo Tailscale con winget...")
        r = subprocess.run(["winget", "install", "--id", "Tailscale.Tailscale", "-e", "--silent",
                            "--accept-package-agreements", "--accept-source-agreements"])
        if r.returncode == 0 or tailscale_exe():
            return True
    say("Scarico Tailscale dal sito ufficiale...")
    target = Path(os.environ.get("TEMP", ".")) / "tailscale-setup.msi"
    try:
        urllib.request.urlretrieve(TAILSCALE_MSI, target)
    except OSError as exc:
        say(f"Download non riuscito: {exc}")
        return False
    subprocess.run(["msiexec", "/i", str(target), "/qn", "/norestart"])
    target.unlink(missing_ok=True)
    time.sleep(3)
    return tailscale_exe() is not None


def connect_tailscale(timeout: int = 300) -> str | None:
    ip = tailscale_ip()
    if ip:
        return ip
    exe = tailscale_exe()
    if not exe:
        return None
    say("\nOra devi accedere a Tailscale: si apre il browser, scegli il tuo account e conferma.")
    say("(se non si apre, cerca l'icona di Tailscale accanto all'orologio e clicca Log in)")
    subprocess.Popen([exe, "up"], creationflags=NO_WINDOW)
    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(3)
        ip = tailscale_ip()
        if ip:
            return ip
    return None


def auto_setup(assume_yes: bool = False, dry_run: bool = False) -> int:
    if sys.platform != "win32":
        say("Disponibile solo su Windows.")
        return 1
    cfg_path = user_dir() / "config.json"
    cfg = Config.load(cfg_path) if cfg_path.exists() else Config.load()
    say(f"\nLumen Remote {__version__} - installazione automatica")
    pending = show_plan(plan_items(cfg))
    if dry_run:
        say("(prova: non e' stato modificato nulla)")
        return 0
    if not pending:
        say("Tutto e' gia' installato e configurato.")
        return doctor()
    if not assume_yes and not ask_yes("Vuoi procedere con l'installazione?"):
        say("Annullato: non e' stato modificato nulla.")
        return 0

    if tailscale_exe() is None and not install_tailscale():
        say("Impossibile installare Tailscale. Installalo da https://tailscale.com/download e rilancia.")
        return 1
    ip = connect_tailscale()
    if not ip:
        say("Tailscale non e' connesso: accedi dall'icona vicino all'orologio e rilancia `lumen setup --auto`.")
        return 1
    say(f"Tailscale connesso: questo PC e' {ip}")
    subprocess.run([tailscale_exe(), "set", "--unattended"], capture_output=True, creationflags=NO_WINDOW)

    if not pywin32_ok():
        subprocess.run([sys.executable, "-m", "pip", "install", "--user", "pywin32"], check=False)

    if not cfg.password:
        from . import vault
        pw = generate_password()
        cfg.password = hash_password(pw)
        vault.remember(pw)
        say(f"\n  La tua password di accesso:  {pw}")
        say("  Su questo PC la rivedi con `lumen password --show` (la cambi con `lumen password`).\n")
    cfg.save(cfg_path)

    code = elevated_or_direct(["service", "install", "--firewall"], lambda: do_install(cfg.port, True))
    if code != 0:
        say("Il servizio non e' stato installato (conferma negata o errore).")
        say("Lumen funziona comunque senza servizio con `lumen`, ma senza login, UAC e Ctrl+Alt+Canc.")
        return code

    url = f"http://{ip}:{cfg.port}/"
    say("\nFatto! Apri dal telefono (con Tailscale acceso e lo stesso account):")
    say(f"  {url}\n")
    try:
        from .netutil import print_qr
        print_qr(url)
    except Exception:
        pass
    return doctor()
