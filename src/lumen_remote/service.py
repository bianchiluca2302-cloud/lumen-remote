"""Servizio Windows di Lumen Remote.

Il servizio gira come SYSTEM in sessione 0 e fa due cose:
1. tiene acceso un processo "helper" (`lumen run`) come SYSTEM ma dentro la sessione dell'utente
   che sta davanti al PC (o la schermata di accesso). Cosi' l'helper puo' vedere e controllare anche
   login, blocco e UAC. Se l'utente cambia o si disconnette, l'helper viene riavviato nella nuova sessione.
2. ascolta l'evento `Global\\LumenSAS`: quando l'helper lo segnala invia Ctrl+Alt+Canc con SendSAS,
   che Windows permette solo ai servizi.
"""

from __future__ import annotations

import ctypes
import logging
import os
import subprocess
import sys
import time

from .config import SERVICE_ENV, log_dir

SERVICE_NAME = "LumenRemote"
SERVICE_DISPLAY = "Lumen Remote"
SERVICE_DESCRIPTION = "Controllo remoto del PC dal telefono via Tailscale (login, UAC e Ctrl+Alt+Canc inclusi)."
SAS_EVENT = "Global\\LumenSAS"
NO_SESSION = 0xFFFFFFFF
log = logging.getLogger("lumen.service")

try:
    import servicemanager
    import win32con
    import win32event
    import win32process
    import win32security
    import win32service
    import win32serviceutil
    HAVE_PYWIN32 = True
except ImportError:  # pywin32 non installato: il servizio non e' disponibile
    HAVE_PYWIN32 = False


def helper_command() -> list[str]:
    """Comando dell'helper. Dentro il servizio sys.executable e' pythonservice.exe: serve il vero python."""
    if getattr(sys, "frozen", False):
        return [sys.executable, "run", "--quiet"]
    py = os.path.join(sys.exec_prefix, "python.exe")
    if not os.path.exists(py):
        py = os.path.join(os.path.dirname(sys.executable), "python.exe")
    return [py, "-m", "lumen_remote", "run", "--quiet"]


def start_helper(session_id: int):
    """Avvia l'helper come SYSTEM nella sessione indicata. Ritorna l'handle del processo."""
    proc_token = win32security.OpenProcessToken(
        win32process.GetCurrentProcess(),
        win32con.TOKEN_DUPLICATE | win32con.TOKEN_QUERY | win32con.TOKEN_ADJUST_SESSIONID
        | win32con.TOKEN_ASSIGN_PRIMARY)
    token = win32security.DuplicateTokenEx(
        proc_token, win32security.SecurityImpersonation, win32con.MAXIMUM_ALLOWED,
        win32security.TokenPrimary, None)
    win32security.SetTokenInformation(token, win32security.TokenSessionId, session_id)

    env = dict(os.environ)
    env[SERVICE_ENV] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    startup = win32process.STARTUPINFO()
    startup.lpDesktop = "winsta0\\default"
    cmd = subprocess.list2cmdline(helper_command())
    flags = win32con.CREATE_NO_WINDOW | win32con.CREATE_UNICODE_ENVIRONMENT
    hproc, hthread, pid, _ = win32process.CreateProcessAsUser(
        token, None, cmd, None, None, False, flags, env, None, startup)
    hthread.Close()
    log.info("helper avviato (pid %s) nella sessione %s", pid, session_id)
    return hproc


def console_session() -> int:
    return ctypes.WinDLL("kernel32").WTSGetActiveConsoleSessionId()


def make_sas_event():
    """Evento nominato a cui solo SYSTEM e il servizio possono accedere in scrittura."""
    sd = win32security.ConvertStringSecurityDescriptorToSecurityDescriptor(
        "D:(A;;GA;;;SY)", win32security.SDDL_REVISION_1)
    attrs = win32security.SECURITY_ATTRIBUTES()
    attrs.SECURITY_DESCRIPTOR = sd
    return win32event.CreateEvent(attrs, False, False, SAS_EVENT)


def send_sas() -> bool:
    try:
        ctypes.WinDLL("sas").SendSAS(False)
        return True
    except (OSError, AttributeError):
        return False


if HAVE_PYWIN32:
    class LumenService(win32serviceutil.ServiceFramework):
        _svc_name_ = SERVICE_NAME
        _svc_display_name_ = SERVICE_DISPLAY
        _svc_description_ = SERVICE_DESCRIPTION

        def __init__(self, args):
            super().__init__(args)
            self.stop_event = win32event.CreateEvent(None, 0, 0, None)

        def SvcStop(self):
            self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
            win32event.SetEvent(self.stop_event)

        def SvcDoRun(self):
            logging.basicConfig(filename=str(log_dir() / "service.log"), level=logging.INFO,
                                format="%(asctime)s %(levelname)s %(name)s: %(message)s", force=True)
            servicemanager.LogMsg(servicemanager.EVENTLOG_INFORMATION_TYPE,
                                  servicemanager.PYS_SERVICE_STARTED, (self._svc_name_, ""))
            try:
                self.supervise()
            except Exception:
                log.exception("il servizio si e' fermato per un errore")
                raise
            finally:
                servicemanager.LogMsg(servicemanager.EVENTLOG_INFORMATION_TYPE,
                                      servicemanager.PYS_SERVICE_STOPPED, (self._svc_name_, ""))

        def supervise(self):
            sas_event = make_sas_event()
            helper = None
            helper_session = None
            last_start = 0.0
            while True:
                rc = win32event.WaitForMultipleObjects([self.stop_event, sas_event], False, 1000)
                if rc == win32event.WAIT_OBJECT_0:  # stop
                    break
                if rc == win32event.WAIT_OBJECT_0 + 1:  # richiesta Ctrl+Alt+Canc
                    log.info("Ctrl+Alt+Canc richiesto dal client")
                    send_sas()

                session = console_session()
                alive = helper is not None and \
                    win32event.WaitForSingleObject(helper, 0) == win32event.WAIT_TIMEOUT
                if alive and session == helper_session:
                    continue
                if alive:  # cambio utente o disconnessione: riavvia nella nuova sessione
                    win32process.TerminateProcess(helper, 0)
                if helper is not None:
                    helper.Close()
                    helper = None
                if session == NO_SESSION:
                    helper_session = None
                    continue
                if time.monotonic() - last_start < 5:  # evita cicli veloci se l'helper muore subito
                    continue
                last_start = time.monotonic()
                try:
                    helper = start_helper(session)
                    helper_session = session
                except Exception:
                    log.exception("impossibile avviare l'helper nella sessione %s", session)
            if helper is not None:
                win32process.TerminateProcess(helper, 0)


def run_dispatcher() -> None:
    """Punto di ingresso quando Windows avvia il servizio."""
    servicemanager.Initialize()
    servicemanager.PrepareToHostSingle(LumenService)
    servicemanager.StartServiceCtrlDispatcher()


if __name__ == "__main__" and HAVE_PYWIN32:
    if len(sys.argv) == 1:
        run_dispatcher()
    else:
        win32serviceutil.HandleCommandLine(LumenService)
