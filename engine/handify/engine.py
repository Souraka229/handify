"""Moteur temps réel : caméra -> MediaPipe -> contrôle de la main -> Windows."""
from __future__ import annotations

import logging
import threading
import time

import cv2

from handify.control.hand_control import HandControl
from handify.monitoring.perf import PerfManager
from handify.security.gate import InputGate
from handify.storage.config import Config
from handify.vision.camera import Camera
from handify.vision.hands import draw_hand

log = logging.getLogger("engine")


class Engine:
    def __init__(self, io=None, config: Config | None = None):
        if io is None:
            from handify.windows.input import Win32Input
            io = Win32Input()
        self.config = config or Config()
        self.gate = InputGate(io)
        self.control = HandControl(self.gate, self.config.calibration())
        self.perf = PerfManager()
        self.camera: Camera | None = None
        self.tracker = None
        self.preview_clients = 0
        self.error: str | None = None
        self.hand: dict | None = None
        self.last_out: dict = {}
        self._jpeg: bytes | None = None
        self._jpeg_t = 0.0
        self._lock = threading.Lock()
        self._run = False
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._run

    def start(self) -> bool:
        if self._run:
            return True
        c = self.config.data
        self.error = None
        self.camera = Camera(c["camera_index"], c["width"], c["height"])
        if not self.camera.start():
            self.error = self.camera.error
            self.camera = None
            return False
        self._run = True
        self._thread = threading.Thread(target=self._loop, name="vision", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._run = False
        self.gate.stop("camera_stop")
        if self._thread:
            self._thread.join(timeout=3)
        if self.camera:
            self.camera.stop()
            self.camera = None
        if self.tracker:
            self.tracker.close()
            self.tracker = None
        self.control.lost()
        self.hand = None
        with self._lock:
            self._jpeg = None

    def apply_config(self) -> None:
        self.control.cal = self.config.calibration()

    def _pick_hand(self, hands):
        """Main dominante. L'image n'est pas en miroir : MediaPipe inverse alors gauche/droite."""
        want = self.config.data["calibration"]["dominant"]
        ok = [h for h in hands if h.score >= self.config.data["min_hand_score"]]
        for h in ok:
            side = "right" if h.handedness == "Left" else "left"
            if side == want:
                return h, side
        return (ok[0], "right" if ok[0].handedness == "Left" else "left") if ok else (None, None)

    def _loop(self) -> None:
        from handify.vision.hands import HandTracker
        seq = -1
        next_t = 0.0
        try:
            while self._run:
                if self.camera.error and not self.camera.running:
                    self.error = self.camera.error
                    break
                now = time.time()
                if now < next_t:  # cadence adaptative : on saute des images au lieu de les empiler
                    time.sleep(min(next_t - now, 0.01))
                    continue
                seq, frame = self.camera.read(seq)
                if frame is None:
                    time.sleep(0.003)
                    continue
                if self.tracker is None:  # chargement du modèle hors mesure de latence
                    self.tracker = HandTracker(self.config.data["max_hands"])
                t0 = time.perf_counter()
                hands = self.tracker.process(frame, int(now * 1000))
                h, side = self._pick_hand(hands)
                if h is not None:
                    self.last_out = self.control.update(h.landmarks, now)
                    self.hand = {"side": side, "score": round(h.score, 2), "pose": self.last_out.get("pose")}
                else:
                    if self.hand is not None:
                        self.control.lost()
                    self.hand = None
                self.perf.frame_done(time.perf_counter() - t0, h is not None)
                next_t = now + 1.0 / self.perf.target_fps()
                if self.preview_clients > 0 and now - self._jpeg_t > 0.08:  # aperçu seulement si quelqu'un regarde
                    view = frame.copy()
                    for x in hands:
                        draw_hand(view, x, "")
                    ok, buf = cv2.imencode(".jpg", view, [cv2.IMWRITE_JPEG_QUALITY, 65])
                    if ok:
                        with self._lock:
                            self._jpeg, self._jpeg_t = buf.tobytes(), now
        except Exception as e:  # noqa: BLE001
            log.exception("boucle vision")
            self.error = f"Erreur moteur : {e}"
            self.gate.stop("engine_error")
        finally:
            self._run = False

    def jpeg(self) -> bytes | None:
        with self._lock:
            return self._jpeg

    def status(self) -> dict:
        return {
            "running": self.running, "error": self.error,
            "control": {"enabled": self.gate.enabled, "state": self.control.state, "stops": self.gate.stops},
            "hand": self.hand, "last": {k: v for k, v in self.last_out.items() if k != "pose"},
            "metrics": self.perf.sample(), "config": self.config.data,
        }
