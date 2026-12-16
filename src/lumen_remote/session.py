"""Una sessione di controllo remoto: un WebSocket, un flusso video, gli input del client."""

from __future__ import annotations

import asyncio
import json
import logging
import math
import struct
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

from aiohttp import WSMsgType, web

from . import clipboard
from .audio import AudioCapture
from .capture import Capturer
from .config import in_service
from .inputs import InputInjector, cursor_pos
from .textfocus import TextFocusProbe

if TYPE_CHECKING:
    from .server import LumenServer

log = logging.getLogger("lumen.session")

VIDEO = 1
AUDIO = 2
MAX_INFLIGHT = 2

DEFAULT_CFG = {"monitor": 1, "fps": 15, "quality": 60, "maxWidth": 1600, "audio": False}


def _num(value, default: float = 0.0) -> float:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return default
    return f if math.isfinite(f) else default


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


class Session:
    def __init__(self, ws: web.WebSocketResponse, server: LumenServer, peer: str):
        self.ws = ws
        self.server = server
        self.peer = peer
        self.since = time.time()
        self.cfg = dict(DEFAULT_CFG)
        self.inj = InputInjector(follow_desktop=in_service())
        self.monitors: list[dict] = []
        self._desktop = "Default"
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lumen-capture")
        # un thread dedicato: UI Automation (COM) e il desktop di input sono legati al thread
        self._focus_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lumen-focus")
        self._probe = TextFocusProbe(follow_desktop=in_service())
        self._focus_recheck = False
        self._capturer: Capturer | None = None
        self._tasks: list[asyncio.Task] = []
        self._audio_task: asyncio.Task | None = None
        self._audio: AudioCapture | None = None
        self._audio_q: asyncio.Queue[bytes] = asyncio.Queue(maxsize=8)
        self._inflight = 0
        self._seq = 0
        self._ack = asyncio.Event()
        self._force = True
        self._capture_error_sent = False
        self._clip_seen = 0
        self._clip_own = -1
        self._loop = asyncio.get_running_loop()

    # ----------------------------------------------------------- capture thread

    def _init_capture(self) -> list[dict]:
        self._capturer = Capturer(follow_desktop=in_service())
        return self._capturer.monitors()

    def _grab(self, force: bool):
        assert self._capturer is not None
        try:
            return self._capturer.grab(self.cfg["monitor"], self.cfg["maxWidth"], self.cfg["quality"], force)
        finally:
            self._desktop = self._capturer.desktop

    def _close_capture(self) -> None:
        if self._capturer is not None:
            self._capturer.close()
            self._capturer = None

    # ----------------------------------------------------------------- helpers

    def active_monitor(self) -> dict:
        for m in self.monitors:
            if m["id"] == self.cfg["monitor"]:
                return m
        return self.monitors[0]

    def bounds(self) -> tuple[int, int, int, int]:
        m = self.active_monitor()
        return m["left"], m["top"], m["left"] + m["width"], m["top"] + m["height"]

    async def send_json(self, obj: dict) -> None:
        if not self.ws.closed:
            await self.ws.send_str(json.dumps(obj, separators=(",", ":")))

    # --------------------------------------------------------------------- run

    async def run(self) -> None:
        self.monitors = await self._loop.run_in_executor(self._executor, self._init_capture)
        if not self.monitors:
            await self.send_json({"t": "error", "code": "no_monitor", "message": "Nessun monitor trovato"})
            return
        primary = next((m for m in self.monitors if m["primary"]), self.monitors[0])
        self.cfg["monitor"] = primary["id"]
        self._clip_seen = clipboard.sequence()

        await self.send_json({
            "t": "hello", "version": self.server.version, "hostname": self.server.hostname,
            "monitors": self.monitors, "active": self.cfg["monitor"],
            "features": self.server.features, "cfg": self.cfg,
        })

        self._tasks = [
            asyncio.create_task(self._video_loop()),
            asyncio.create_task(self._cursor_loop()),
            asyncio.create_task(self._clipboard_loop()),
            asyncio.create_task(self._focus_loop()),
        ]
        try:
            async for msg in self.ws:
                if msg.type == WSMsgType.TEXT:
                    try:
                        data = json.loads(msg.data)
                    except ValueError:
                        continue
                    if isinstance(data, dict):
                        await self._handle(data)
                elif msg.type in (WSMsgType.ERROR, WSMsgType.CLOSE):
                    break
        finally:
            await self.close()

    async def close(self) -> None:
        for t in self._tasks:
            t.cancel()
        self._stop_audio()
        self.inj.release_all()
        self.inj.close()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()
        await self._loop.run_in_executor(self._executor, self._close_capture)
        self._executor.shutdown(wait=False)
        self._focus_executor.submit(self._probe.close)
        self._focus_executor.shutdown(wait=False)

    # --------------------------------------------------------------- loops

    async def _video_loop(self) -> None:
        sent_bytes = 0
        sent_frames = 0
        last_desktop = "Default"
        window_start = time.monotonic()
        while not self.ws.closed:
            if self._inflight >= MAX_INFLIGHT:
                self._ack.clear()
                try:
                    await asyncio.wait_for(self._ack.wait(), 1.0)
                except asyncio.TimeoutError:
                    self._inflight = 0  # client che non manda ack: non restare bloccati
                continue
            t0 = time.monotonic()
            force, self._force = self._force, False
            try:
                frame = await self._loop.run_in_executor(self._executor, self._grab, force)
            except Exception as exc:  # schermata protetta (UAC, blocco), monitor scollegato...
                if not self._capture_error_sent:
                    self._capture_error_sent = True
                    log.warning("cattura fallita: %s", exc)
                    await self.send_json({"t": "error", "code": "capture_failed", "message": str(exc)})
                await asyncio.sleep(0.5)
                continue
            self._capture_error_sent = False
            if self._desktop != last_desktop:
                last_desktop = self._desktop
                await self.send_json({"t": "desktop", "name": last_desktop,
                                      "secure": last_desktop.lower() != "default"})
            if frame is not None:
                self._seq = (self._seq + 1) & 0xFFFFFFFF
                header = struct.pack(">BBHHI", VIDEO, self.cfg["monitor"] & 0xFF,
                                     frame.width, frame.height, self._seq)
                await self.ws.send_bytes(header + frame.jpeg)
                self._inflight += 1
                sent_bytes += len(frame.jpeg)
                sent_frames += 1
            now = time.monotonic()
            if now - window_start >= 2.0:
                kbps = int(sent_bytes * 8 / 1000 / (now - window_start))
                fps = sent_frames / (now - window_start)
                log.debug("%s: %.1f fps, %d kbit/s", self.peer, fps, kbps)
                sent_bytes = sent_frames = 0
                window_start = now
            interval = 1.0 / self.cfg["fps"]
            await asyncio.sleep(max(0.004, interval - (time.monotonic() - t0)))

    async def _cursor_loop(self) -> None:
        last = None
        while not self.ws.closed:
            self.inj.sync_desktop()
            x, y = cursor_pos()
            m = self.active_monitor()
            key = (x, y, m["id"])
            if key != last:
                last = key
                nx = (x - m["left"]) / max(m["width"], 1)
                ny = (y - m["top"]) / max(m["height"], 1)
                vis = 0.0 <= nx <= 1.0 and 0.0 <= ny <= 1.0
                await self.send_json({"t": "cur", "x": round(_clamp(nx, 0, 1), 5),
                                      "y": round(_clamp(ny, 0, 1), 5), "vis": vis})
            await asyncio.sleep(1 / 30)

    async def _focus_loop(self) -> None:
        """Avvisa il telefono quando sul PC il focus entra o esce da un campo di testo."""
        last: bool | None = None
        while not self.ws.closed:
            try:
                state = await self._loop.run_in_executor(self._focus_executor, self._probe.check)
            except Exception:
                state = None
            if self._focus_recheck:  # il telefono ha toccato lo schermo: rimanda lo stato anche se invariato
                self._focus_recheck = False
                last = None
            if state is not None and state != last:
                last = state
                await self.send_json({"t": "textfocus", "on": state})
            await asyncio.sleep(0.2)

    async def _clipboard_loop(self) -> None:
        while not self.ws.closed:
            await asyncio.sleep(0.5)
            seq = clipboard.sequence()
            if seq == self._clip_seen:
                continue
            self._clip_seen = seq
            if seq == self._clip_own:
                continue
            text = clipboard.get_text()
            if text:
                await self.send_json({"t": "clip", "text": text})

    async def _audio_loop(self) -> None:
        while not self.ws.closed:
            chunk = await self._audio_q.get()
            await self.ws.send_bytes(chunk)

    # ---------------------------------------------------------------- audio

    def _on_audio(self, channels: int, rate: int, pcm: bytes) -> None:
        packet = struct.pack(">BBI", AUDIO, channels, rate) + pcm
        self._loop.call_soon_threadsafe(self._push_audio, packet)

    def _push_audio(self, packet: bytes) -> None:
        if self._audio_q.full():
            try:
                self._audio_q.get_nowait()  # meglio perdere un blocco che accumulare ritardo
            except asyncio.QueueEmpty:
                pass
        self._audio_q.put_nowait(packet)

    def _start_audio(self) -> bool:
        if self._audio is not None:
            return True
        cap = AudioCapture(self._on_audio)
        if not cap.start():
            return False
        self._audio = cap
        self._audio_task = asyncio.create_task(self._audio_loop())
        return True

    def _stop_audio(self) -> None:
        if self._audio is not None:
            threading.Thread(target=self._audio.stop, daemon=True).start()
            self._audio = None
        if self._audio_task is not None:
            self._audio_task.cancel()
            self._audio_task = None

    # ---------------------------------------------------------------- messages

    async def _handle(self, m: dict) -> None:
        t = m.get("t")
        try:
            if t == "move":
                left, top, right, bottom = self.bounds()
                x = left + _clamp(_num(m.get("x")), 0, 1) * (right - left - 1)
                y = top + _clamp(_num(m.get("y")), 0, 1) * (bottom - top - 1)
                self.inj.move_abs(int(x), int(y))
            elif t == "rel":
                self.inj.move_rel(_clamp(_num(m.get("dx")), -3000, 3000),
                                  _clamp(_num(m.get("dy")), -3000, 3000), self.bounds())
            elif t == "btn":
                self.inj.button(str(m.get("b")), bool(m.get("d")))
            elif t == "wheel":
                self.inj.wheel(_clamp(_num(m.get("dx")), -50, 50), _clamp(_num(m.get("dy")), -50, 50))
            elif t == "key":
                self.inj.key(str(m.get("code", "")), bool(m.get("d")))
            elif t == "text":
                self.inj.text(str(m.get("s", "")))
            elif t == "combo":
                codes = m.get("codes")
                if isinstance(codes, list):
                    self.inj.combo([str(c) for c in codes[:8]])
            elif t == "sas":
                if not InputInjector.send_sas():
                    await self.send_json({"t": "error", "code": "sas_unsupported",
                                          "message": "Ctrl+Alt+Canc richiede Lumen Remote come servizio di sistema "
                                                     "(esegui `lumen setup` sul PC)"})
            elif t == "focuscheck":
                self._focus_recheck = True
            elif t == "releaseall":
                self.inj.release_all()
            elif t == "clip":
                text = str(m.get("text", ""))
                if clipboard.set_text(text):
                    self._clip_own = clipboard.sequence()
            elif t == "clipget":
                text = clipboard.get_text()
                await self.send_json({"t": "clip", "text": text or ""})
            elif t == "chat":
                text = str(m.get("text", ""))[:2000]
                if text:
                    self.server.on_chat(self, text)
            elif t == "ping":
                await self.send_json({"t": "pong", "ts": m.get("ts")})
            elif t == "ack":
                self._inflight = max(0, self._inflight - 1)
                self._ack.set()
            elif t == "cfg":
                await self._apply_cfg(m)
        except Exception:
            log.exception("errore nella gestione del messaggio %r", t)

    async def _apply_cfg(self, m: dict) -> None:
        cfg = self.cfg
        if "fps" in m:
            cfg["fps"] = int(_clamp(_num(m["fps"], cfg["fps"]), 1, 30))
        if "quality" in m:
            cfg["quality"] = int(_clamp(_num(m["quality"], cfg["quality"]), 10, 95))
        if "maxWidth" in m:
            cfg["maxWidth"] = int(_clamp(_num(m["maxWidth"], cfg["maxWidth"]), 480, 3840))
        monitor_changed = False
        if "monitor" in m:
            mid = int(_num(m["monitor"], cfg["monitor"]))
            if any(mon["id"] == mid for mon in self.monitors) and mid != cfg["monitor"]:
                cfg["monitor"] = mid
                monitor_changed = True
        if "audio" in m:
            want = bool(m["audio"])
            if want and self.server.features.get("audio"):
                cfg["audio"] = self._start_audio()
            else:
                cfg["audio"] = False
                self._stop_audio()
        self._force = True
        await self.send_json({"t": "cfg", "cfg": cfg})
        if monitor_changed:
            await self.send_json({"t": "monitors", "list": self.monitors, "active": cfg["monitor"]})

    # -------------------------------------------------------------- from server

    async def push_chat(self, text: str, sender: str) -> None:
        await self.send_json({"t": "chat", "text": text, "from": sender})

    async def kick(self, reason: str) -> None:
        await self.send_json({"t": "bye", "reason": reason})
        await self.ws.close()
