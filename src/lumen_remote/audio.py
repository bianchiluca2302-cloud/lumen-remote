"""Audio del PC (loopback WASAPI). Richiede il pacchetto opzionale PyAudioWPatch."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable

log = logging.getLogger("lumen.audio")

try:  # opzionale: pip install "lumen-remote[audio]"
    import pyaudiowpatch as pyaudio
except ImportError:  # pragma: no cover
    pyaudio = None


def available() -> bool:
    if pyaudio is None:
        return False
    try:
        with pyaudio.PyAudio() as p:
            p.get_default_wasapi_loopback()
        return True
    except Exception:
        return False


class AudioCapture:
    """Legge l'audio in uscita e chiama callback(channels, rate, pcm_int16_le) a blocchi da ~20 ms."""

    def __init__(self, callback: Callable[[int, int, bytes], None]):
        self._callback = callback
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> bool:
        if pyaudio is None:
            return False
        self._thread = threading.Thread(target=self._run, name="lumen-audio", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)

    def _run(self) -> None:
        try:
            with pyaudio.PyAudio() as p:
                dev = p.get_default_wasapi_loopback()
                channels = int(dev["maxInputChannels"])
                rate = int(dev["defaultSampleRate"])
                chunk = max(256, rate // 50)
                stream = p.open(format=pyaudio.paInt16, channels=channels, rate=rate, input=True,
                                input_device_index=dev["index"], frames_per_buffer=chunk)
                try:
                    while not self._stop.is_set():
                        data = stream.read(chunk, exception_on_overflow=False)
                        self._callback(channels, rate, data)
                finally:
                    stream.stop_stream()
                    stream.close()
        except Exception as exc:  # il flusso audio non deve mai far cadere la sessione
            log.warning("audio non disponibile: %s", exc)
