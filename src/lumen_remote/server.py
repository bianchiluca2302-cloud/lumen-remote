"""Server HTTP e WebSocket: serve l'interfaccia web e le API."""

from __future__ import annotations

import asyncio
import ctypes
import ipaddress
import logging
import mimetypes
import os
import platform
import socket
import sys
import threading
from importlib import resources
from pathlib import Path
from urllib.parse import quote, urlparse

from aiohttp import web

from . import __version__, audio, power, status
from .auth import RateLimiter, SessionStore, verify_password
from .capture import list_monitors
from .config import Config, in_service
from .files import FileAccess, OutsideRoot
from .identity import NoConsoleUser, as_console_user
from .inputs import InputInjector
from .session import Session
from .update import DEFAULT_REPO, Updater

log = logging.getLogger("lumen.server")

# Su Windows il registro di sistema puo' mappare .js a text/plain: i moduli ES lo rifiutano.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("application/manifest+json", ".webmanifest")

STATUS_TASK = web.AppKey("status_task", asyncio.Task)
COOKIE = "lumen_session"
PUBLIC_API = {"/api/login", "/api/session", "/api/logout"}

CSP = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
       "script-src 'self'; connect-src 'self' ws: wss:; media-src 'self' blob:; "
       "worker-src 'self'; manifest-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


def web_root() -> Path:
    return Path(str(resources.files("lumen_remote") / "web"))


def client_ip(request: web.Request) -> str:
    peer = request.remote or "?"
    if peer in ("127.0.0.1", "::1"):  # dietro `tailscale serve` l'IP vero e' nell'intestazione
        fwd = request.headers.get("X-Forwarded-For", "")
        if fwd:
            return fwd.split(",")[0].strip()
    return peer


def _host_allowed(host: str, extra: list[str]) -> bool:
    name = host.rsplit(":", 1)[0] if not host.startswith("[") else host.split("]")[0].lstrip("[")
    if not name or name in ("localhost",) or name in extra:
        return True
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        pass
    return "." not in name or name.endswith(".ts.net")


def _json(data: dict, status: int = 200, **kw) -> web.Response:
    return web.json_response(data, status=status, **kw)


class LumenServer:
    def __init__(self, config: Config):
        self.config = config
        self.version = __version__
        self.hostname = socket.gethostname()
        self.sessions = SessionStore()
        self.limiter = RateLimiter()
        self.verify_slots = asyncio.Semaphore(2)  # scrypt costa memoria: massimo 2 verifiche insieme
        self.active: set[Session] = set()
        self.updater = Updater(repo=str(config.extra.get("update_repo") or DEFAULT_REPO))
        self.features = {
            "audio": audio.available(), "clipboard": sys.platform == "win32",
            "files": True, "power": config.allow_power, "sas": InputInjector.sas_available(),
            "service": in_service(),
        }

    def access(self, home: str | None) -> FileAccess:
        """FileAccess per la cartella radice: quella configurata, altrimenti il profilo dell'utente."""
        root = self.config.files_root
        if root is None:
            root = home or str(Path.home())
        return FileAccess(root)

    # Le funzioni *_blocking girano in thread: dentro il servizio le operazioni sui file vengono
    # eseguite con i diritti dell'utente collegato alla console (vedi identity.py), non di SYSTEM.

    def _root_blocking(self) -> str:
        with as_console_user() as home:
            return str(self.access(home).root or "")

    def _list_blocking(self, path: str) -> dict:
        with as_console_user() as home:
            return self.access(home).listing(path)

    def _open_download_blocking(self, path: str):
        with as_console_user() as home:
            p = self.access(home).resolve(path)
            if not p.is_file():
                raise FileNotFoundError(str(p))
            f = open(p, "rb")
            return p, f, os.fstat(f.fileno()).st_size

    def _open_upload_blocking(self, directory: str, name: str, overwrite: bool):
        with as_console_user() as home:
            target = self.access(home).upload_target(directory, name)
            if target.exists() and not overwrite:
                raise FileExistsError(str(target))
            tmp = target.with_name(target.name + ".lumen-part")
            return target, tmp, open(tmp, "wb")

    @staticmethod
    def _finish_upload_blocking(tmp: Path, target: Path) -> None:
        with as_console_user():
            os.replace(tmp, target)

    @staticmethod
    def _abort_upload_blocking(f, tmp: Path) -> None:
        try:
            f.close()
        finally:
            try:
                with as_console_user():
                    tmp.unlink(missing_ok=True)
            except (NoConsoleUser, OSError):
                pass

    # ------------------------------------------------------------ middleware

    @web.middleware
    async def security_headers(self, request: web.Request, handler):
        try:
            resp = await handler(request)
        except web.HTTPException as exc:
            resp = exc
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Content-Security-Policy"] = CSP
        if request.path.startswith("/api/"):
            resp.headers.setdefault("Cache-Control", "no-store")
        else:
            resp.headers.setdefault("Cache-Control", "no-cache")
        if isinstance(resp, web.HTTPException):
            raise resp
        return resp

    @web.middleware
    async def guard_origin(self, request: web.Request, handler):
        """Anti DNS-rebinding e anti CSRF: Host ammesso solo se IP, localhost, nome senza punti o *.ts.net;
        le richieste che modificano qualcosa devono venire dalla nostra stessa origine."""
        host = (request.headers.get("X-Forwarded-Host") or request.host or "").lower()
        if not _host_allowed(host, self.config.extra.get("allowed_hosts", [])):
            return _json({"ok": False, "error": "bad_host"}, 403)
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("Origin")
            if origin and urlparse(origin).netloc.lower() != host:
                return _json({"ok": False, "error": "bad_origin"}, 403)
        return await handler(request)

    @web.middleware
    async def require_login(self, request: web.Request, handler):
        path = request.path
        protected = path.startswith("/api/") and path not in PUBLIC_API or path == "/ws"
        if protected and not self.sessions.valid(request.cookies.get(COOKIE)):
            return _json({"ok": False, "error": "unauthorized"}, 401)
        return await handler(request)

    # ------------------------------------------------------------------ auth

    async def login(self, request: web.Request) -> web.Response:
        ip = client_ip(request)
        wait = self.limiter.retry_after(ip)
        if wait:
            return _json({"ok": False, "error": "rate_limited", "retry_after": wait}, 429,
                         headers={"Retry-After": str(wait)})
        try:
            body = await request.json()
            password = body.get("password") if isinstance(body, dict) else None
        except ValueError:
            password = None
        if not isinstance(password, str) or not 0 < len(password) <= 256:
            return _json({"ok": False, "error": "bad_request"}, 400)

        # Controllo e conteggio senza await in mezzo: una raffica di richieste parallele non aggira il limite.
        wait = self.limiter.retry_after(ip)
        if wait:
            return _json({"ok": False, "error": "rate_limited", "retry_after": wait}, 429,
                         headers={"Retry-After": str(wait)})
        lock = self.limiter.fail(ip)
        async with self.verify_slots:
            ok = await asyncio.to_thread(verify_password, password, self.config.password)
        if not ok:
            await asyncio.sleep(0.5)
            log.warning("password errata da %s", ip)
            if lock:
                return _json({"ok": False, "error": "rate_limited", "retry_after": lock}, 429,
                             headers={"Retry-After": str(lock)})
            return _json({"ok": False, "error": "bad_password"}, 401)

        self.limiter.success(ip)
        token = self.sessions.create()
        log.info("accesso riuscito da %s", ip)
        resp = _json({"ok": True})
        secure = request.secure or request.headers.get("X-Forwarded-Proto") == "https"
        resp.set_cookie(COOKIE, token, httponly=True, samesite="Strict", secure=secure,
                        max_age=7 * 24 * 3600, path="/")
        return resp

    async def session_state(self, request: web.Request) -> web.Response:
        if self.sessions.valid(request.cookies.get(COOKIE)):
            return _json({"ok": True})
        return _json({"ok": False}, 401)

    async def logout(self, request: web.Request) -> web.Response:
        self.sessions.revoke(request.cookies.get(COOKIE))
        resp = _json({"ok": True})
        resp.del_cookie(COOKIE, path="/")
        return resp

    # ------------------------------------------------------------------- api

    async def info(self, request: web.Request) -> web.Response:
        monitors = await asyncio.to_thread(list_monitors)
        try:
            root = await asyncio.to_thread(self._root_blocking)
        except NoConsoleUser:
            root = ""
        return _json({
            "version": self.version, "hostname": self.hostname,
            "os": _os_name(),
            "monitors": monitors, "features": self.features,
            "filesRoot": root,
        })

    async def list_files(self, request: web.Request) -> web.Response:
        try:
            data = await asyncio.to_thread(self._list_blocking, request.query.get("path", ""))
        except NoConsoleUser:
            return _json({"error": "no_user"}, 403)
        except OutsideRoot:
            return _json({"error": "outside_root"}, 403)
        except (FileNotFoundError, NotADirectoryError):
            return _json({"error": "not_found"}, 404)
        except PermissionError:
            return _json({"error": "forbidden"}, 403)
        return _json(data)

    async def download(self, request: web.Request) -> web.StreamResponse:
        try:
            p, f, size = await asyncio.to_thread(self._open_download_blocking, request.query.get("path", ""))
        except NoConsoleUser:
            return _json({"error": "no_user"}, 403)
        except OutsideRoot:
            return _json({"error": "outside_root"}, 403)
        except PermissionError:
            return _json({"error": "forbidden"}, 403)
        except (FileNotFoundError, OSError):
            return _json({"error": "not_found"}, 404)
        resp = web.StreamResponse(headers={
            "Content-Type": "application/octet-stream", "Content-Length": str(size),
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(p.name)}"})
        loop = asyncio.get_running_loop()
        try:
            await resp.prepare(request)
            while chunk := await loop.run_in_executor(None, f.read, 1 << 20):
                await resp.write(chunk)
            await resp.write_eof()
        finally:
            f.close()
        return resp

    async def upload(self, request: web.Request) -> web.Response:
        q = request.query
        limit = self.config.max_upload_mb * 1024 * 1024
        if request.content_length and request.content_length > limit:
            return _json({"error": "too_large"}, 413)
        try:
            target, tmp, f = await asyncio.to_thread(
                self._open_upload_blocking, q.get("dir", ""), q.get("name", ""), q.get("overwrite") == "1")
        except NoConsoleUser:
            return _json({"error": "no_user"}, 403)
        except OutsideRoot:
            return _json({"error": "outside_root"}, 403)
        except FileExistsError:
            return _json({"error": "exists"}, 409)
        except FileNotFoundError:
            return _json({"error": "not_found"}, 404)
        except PermissionError:
            return _json({"error": "forbidden"}, 403)
        except ValueError as exc:
            return _json({"error": "bad_name", "message": str(exc)}, 400)

        loop = asyncio.get_running_loop()
        written = 0
        try:
            async for chunk in request.content.iter_chunked(1 << 20):
                written += len(chunk)
                if written > limit:
                    raise OverflowError
                await loop.run_in_executor(None, f.write, chunk)
            await loop.run_in_executor(None, f.close)
            await asyncio.to_thread(self._finish_upload_blocking, tmp, target)
        except OverflowError:
            await asyncio.to_thread(self._abort_upload_blocking, f, tmp)
            return _json({"error": "too_large"}, 413)
        except OSError as exc:
            await asyncio.to_thread(self._abort_upload_blocking, f, tmp)
            return _json({"error": "write_failed", "message": str(exc)}, 500)
        except BaseException:
            await asyncio.to_thread(self._abort_upload_blocking, f, tmp)
            raise
        log.info("upload: %s (%d byte)", target, written)
        return _json({"ok": True, "path": str(target)})

    async def power_action(self, request: web.Request) -> web.Response:
        if not self.config.allow_power:
            return _json({"error": "disabled"}, 403)
        try:
            action = (await request.json()).get("action")
        except (ValueError, AttributeError):
            action = None
        if action not in power.ACTIONS:
            return _json({"error": "bad_action"}, 400)
        log.warning("azione di alimentazione richiesta: %s", action)
        asyncio.get_running_loop().call_later(0.5, power.perform, action)
        return _json({"ok": True})

    async def update_status(self, request: web.Request) -> web.Response:
        force = request.query.get("force") == "1"
        return _json(await asyncio.to_thread(self.updater.status, force))

    async def update_install(self, request: web.Request) -> web.Response:
        try:
            await asyncio.to_thread(self.updater.install)
        except RuntimeError as exc:
            return _json({"ok": False, "error": str(exc)}, 409)
        except Exception as exc:
            log.exception("aggiornamento non riuscito")
            return _json({"ok": False, "error": "download_failed", "message": str(exc)}, 502)
        # L'helper si chiude: il servizio lo riavvia (entro pochi secondi) con la nuova versione
        # e il telefono si riconnette da solo.
        asyncio.get_running_loop().call_later(1.5, os._exit, 0)
        return _json({"ok": True, "restarting": True})

    # --------------------------------------------- controllo locale (pannello sul PC)

    @staticmethod
    def _is_local(request: web.Request) -> bool:
        """Vero solo se la richiesta parte dal PC stesso (indirizzo di chi chiama = indirizzo locale),
        e non e' inoltrata da `tailscale serve` (che aggiunge X-Forwarded-For)."""
        if request.headers.get("X-Forwarded-For") or request.headers.get("X-Forwarded-Host"):
            return False
        tr = request.transport
        if tr is None:
            return False
        peer, sock = tr.get_extra_info("peername"), tr.get_extra_info("sockname")
        return bool(peer and sock and peer[0] == sock[0])

    async def control_get(self, request: web.Request) -> web.Response:
        if not self._is_local(request):
            return _json({"error": "local_only"}, 403)
        c = self.config
        return _json({"maxClients": c.max_clients, "allowPower": c.allow_power, "filesRoot": c.files_root,
                      "port": getattr(self, "port", c.port), "configPort": c.port, "service": in_service(),
                      "update": await asyncio.to_thread(self.updater.status, False)})

    async def control_post(self, request: web.Request) -> web.Response:
        if not self._is_local(request):
            return _json({"error": "local_only"}, 403)
        try:
            body = await request.json()
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return _json({"error": "bad_request"}, 400)
        action = body.get("action")
        if action == "kick":
            ip = body.get("ip")
            hit = [x for x in list(self.active) if ip in (None, "*", x.peer)]
            # chi viene cacciato deve rifare il login: si annullano tutti gli accessi gia' aperti
            self.sessions.revoke_all()
            for x in hit:
                try:
                    await x.kick("kicked")
                except Exception:
                    pass
            log.warning("scollegati %d client (%s)", len(hit), ip or "tutti")
            return _json({"ok": True, "kicked": len(hit)})
        if action == "settings":
            c = self.config
            try:
                if "maxClients" in body:
                    c.max_clients = max(1, min(10, int(body["maxClients"])))
                if "allowPower" in body:
                    c.allow_power = bool(body["allowPower"])
                    self.features["power"] = c.allow_power
                if "filesRoot" in body:
                    v = body["filesRoot"]
                    c.files_root = None if v is None else str(v)
                if "port" in body:
                    port = int(body["port"])
                    if not 1024 <= port <= 65535:
                        return _json({"error": "bad_port"}, 400)
                    c.port = port
                c.save()
            except (TypeError, ValueError, OSError) as exc:
                return _json({"ok": False, "error": "save_failed", "message": str(exc)}, 400)
            return _json({"ok": True, "restartNeeded": c.port != getattr(self, "port", c.port)})
        if action == "update_check":
            return _json({"ok": True, "update": await asyncio.to_thread(self.updater.status, True)})
        if action == "update_install":
            try:
                await asyncio.to_thread(self.updater.install)
            except RuntimeError as exc:
                return _json({"ok": False, "error": str(exc)}, 409)
            except Exception as exc:
                log.exception("aggiornamento non riuscito")
                return _json({"ok": False, "error": "download_failed", "message": str(exc)}, 502)
            asyncio.get_running_loop().call_later(1.5, os._exit, 0)
            return _json({"ok": True, "restarting": True})
        if action == "restart":
            if not in_service():
                return _json({"ok": False, "error": "not_service"}, 409)
            asyncio.get_running_loop().call_later(1.0, os._exit, 0)
            return _json({"ok": True, "restarting": True})
        return _json({"error": "bad_action"}, 400)

    # ------------------------------------------------------------- websocket

    async def websocket(self, request: web.Request) -> web.StreamResponse:
        origin = request.headers.get("Origin")
        if origin:
            host = request.headers.get("X-Forwarded-Host") or request.headers.get("Host", "")
            if urlparse(origin).netloc.lower() != host.lower():
                return _json({"error": "bad_origin"}, 403)
        if len(self.active) >= self.config.max_clients:
            return _json({"error": "busy"}, 503)

        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=4 * 1024 * 1024)
        await ws.prepare(request)
        ip = client_ip(request)
        session = Session(ws, self, ip)
        self.active.add(session)
        log.info("sessione aperta da %s (%d attive)", ip, len(self.active))
        try:
            await session.run()
        finally:
            self.active.discard(session)
            log.info("sessione chiusa da %s", ip)
        return ws

    def on_chat(self, sender: Session, text: str) -> None:
        log.info("chat da %s: %s", sender.peer, text)
        for other in list(self.active):
            if other is not sender:
                asyncio.get_running_loop().create_task(other.push_chat(text, "remote"))
        if sys.platform == "win32":
            threading.Thread(target=_message_box, args=(text,), daemon=True).start()

    async def publish_status(self, app: web.Application) -> None:
        """Ogni 2 secondi scrive quante sessioni sono collegate (letto dall'icona nella barra di Windows)."""
        async def loop() -> None:
            while True:
                status.write(len(self.active), self.version, getattr(self, "hosts", []), getattr(self, "port", 0),
                             [{"ip": x.peer, "since": x.since} for x in self.active])
                await asyncio.sleep(2)
        app[STATUS_TASK] = asyncio.create_task(loop())

    async def shutdown(self, app: web.Application) -> None:
        task = app.get(STATUS_TASK)
        if task:
            task.cancel()
        status.clear()
        for s in list(self.active):
            try:
                await s.kick("server_stop")
            except Exception:
                pass


def _os_name() -> str:
    """platform.release() dice '10' anche su Windows 11: si distingue dal numero di build."""
    if sys.platform != "win32":
        return f"{platform.system()} {platform.release()}"
    try:
        build = int(platform.version().split(".")[2])
    except (IndexError, ValueError):
        build = 0
    return "Windows 11" if build >= 22000 else f"Windows {platform.release()}"


def _message_box(text: str) -> None:
    flags = 0x40 | 0x10000 | 0x40000  # info, in primo piano, sempre sopra
    ctypes.windll.user32.MessageBoxW(None, text, "Lumen Remote", flags)


def create_app(config: Config) -> tuple[web.Application, LumenServer]:
    srv = LumenServer(config)
    app = web.Application(middlewares=[srv.security_headers, srv.guard_origin, srv.require_login])
    root = web_root()

    app.router.add_post("/api/login", srv.login)
    app.router.add_get("/api/session", srv.session_state)
    app.router.add_post("/api/logout", srv.logout)
    app.router.add_get("/api/info", srv.info)
    app.router.add_get("/api/files", srv.list_files)
    app.router.add_get("/api/download", srv.download)
    app.router.add_post("/api/upload", srv.upload)
    app.router.add_post("/api/power", srv.power_action)
    app.router.add_get("/api/update", srv.update_status)
    app.router.add_post("/api/update", srv.update_install)
    app.router.add_get("/api/control", srv.control_get)
    app.router.add_post("/api/control", srv.control_post)
    app.router.add_get("/ws", srv.websocket)

    async def index(request: web.Request) -> web.StreamResponse:
        return web.FileResponse(root / "index.html")

    app.router.add_get("/", index)
    app.router.add_static("/", root, show_index=False)
    app.on_startup.append(srv.publish_status)
    app.on_shutdown.append(srv.shutdown)
    return app, srv


async def serve(config: Config, hosts: list[str], port: int) -> None:
    app, srv = create_app(config)
    srv.hosts, srv.port = hosts, port
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    for h in hosts:
        await web.TCPSite(runner, h, port).start()
    try:
        await asyncio.Event().wait()
    finally:
        await runner.cleanup()
