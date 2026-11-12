"""Écoute à la demande (push-to-talk) : le micro n'est ouvert que pendant une prise.

Une prise s'arrête seule après un silence qui suit la parole, ou si rien n'est dit,
ou sur un second appui. Rien n'est enregistré sur le disque.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Callable

import numpy as np

from handify.voice.vad import CHUNK, SR, SileroVAD

log = logging.getLogger("voice.recorder")


class Recorder:
    def __init__(self, on_audio: Callable[[np.ndarray], None], silence_end: float = 0.8,
                 no_speech_timeout: float = 5.0, max_len: float = 20.0, threshold: float = 0.5):
        self.on_audio = on_audio
        self.silence_end, self.no_speech_timeout, self.max_len, self.threshold = silence_end, no_speech_timeout, max_len, threshold
        self.vad: SileroVAD | None = None
        self.listening = False
        self.level = 0.0
        self.error: str | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def toggle(self) -> bool:
        if self.listening:
            self.stop()
            return False
        return self.start()

    def start(self) -> bool:
        if self.listening:
            return True
        self.error = None
        self._stop.clear()
        self.listening = True
        self._thread = threading.Thread(target=self._run, name="voice-rec", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        import sounddevice as sd
        if self.vad is None:
            self.vad = SileroVAD()
        self.vad.reset()
        q: queue.Queue = queue.Queue()
        chunks: list[np.ndarray] = []
        spoke_at: float | None = None
        last_voice = 0.0
        t0 = time.time()
        try:
            with sd.InputStream(samplerate=SR, channels=1, dtype="float32", blocksize=CHUNK,
                                callback=lambda d, *_: q.put(d[:, 0].copy())):
                while not self._stop.is_set():
                    try:
                        c = q.get(timeout=0.5)
                    except queue.Empty:
                        continue
                    if len(c) != CHUNK:
                        continue
                    now = time.time()
                    self.level = float(min(np.sqrt(np.mean(c ** 2)) * 8, 1.0))
                    chunks.append(c)
                    if self.vad(c) >= self.threshold:
                        spoke_at = spoke_at or now
                        last_voice = now
                    if spoke_at is None and now - t0 > self.no_speech_timeout:
                        break
                    if spoke_at is not None and now - last_voice > self.silence_end:
                        break
                    if now - t0 > self.max_len:
                        break
        except Exception as e:  # noqa: BLE001
            log.exception("micro")
            self.error = f"Micro indisponible : {e}"
            spoke_at = None
        finally:
            self.listening = False
            self.level = 0.0
        if spoke_at is not None and chunks:
            # on garde 0,3 s avant la première parole (attaque des mots)
            start = max(0, int((spoke_at - t0 - 0.3) * SR / CHUNK))
            audio = np.concatenate(chunks[start:])
            try:
                self.on_audio(audio)
            except Exception:  # noqa: BLE001
                log.exception("traitement de la prise")
