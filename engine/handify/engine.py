"""Moteur temps réel : caméra -> MediaPipe -> contrôle de la main -> Windows."""
from __future__ import annotations

import logging
import threading
import time

import cv2
import numpy as np

from handify.control.hand_control import HandControl
from handify.monitoring.perf import PerfManager
from handify.security.gate import InputGate
from handify.storage.config import Config
from handify.vision.camera import Camera
from handify.vision.hands import draw_hand

log = logging.getLogger("engine")
LOST_GRACE = 0.25  # s : une main perdue 1 à 7 images (flou de bougé) ne relâche pas le glisser


def _gamma_lut(g: float) -> np.ndarray:
    return np.clip(((np.arange(256) / 255.0) ** g) * 255.0, 0, 255).astype(np.uint8)


class Engine:
    def __init__(self, io=None, config: Config | None = None):
        if io is None:
            from handify.windows.input import Win32Input
            io = Win32Input()
        self.config = config or Config()
        self.gate = InputGate(io)
        self.control = HandControl(self.gate, self.config.calibration())
        self.perf = PerfManager()
        from handify.voice.service import VoiceService
        self.voice = VoiceService(self.gate, self.control, self.config.data.get("voice_language", "fr"))
        self.voice.prefs = self.config.data
        if self.config.data.get("control_on"):
            self.gate.enable()  # redémarrage du moteur : on reprend l'état voulu (un STOP l'a remis à False)
        self.gate.on_change = lambda on: self.config.update({"control_on": on})
        if self.config.data.get("hands_free"):
            self.voice.set_hands_free(True, self.config.data.get("wake_required", True))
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
        self._lost_t: float | None = None
        self._lut: np.ndarray | None = None
        self.brightness = 0.0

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
        for b in list(self.gate.down):  # caméra coupée : on relâche la souris, la voix reste active
            self.gate.release(b)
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
        self.voice.stt.language = self.config.data.get("voice_language", "fr")

    def _pick_hand(self, hands):
        """Main dominante. L'image n'est pas en miroir : MediaPipe inverse alors gauche/droite.

        Le score de MediaPipe porte sur « gauche ou droite », pas sur la présence de la main :
        il chute quand la main est de profil. Filtrer dessus faisait perdre la main en plein geste.
        La présence est déjà filtrée par MediaPipe (min_hand_presence_confidence)."""
        want = self.config.data["calibration"]["dominant"]
        ok = list(hands)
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
                    c = self.config.data
                    self.tracker = HandTracker(c["max_hands"], c["min_detection"], c["min_presence"], c["min_tracking"])
                if self.config.data.get("low_light_boost", True) and seq % 15 == 0:
                    self.brightness = float(np.mean(cv2.resize(frame, (64, 48))))
                    # pièce sombre : on éclaircit l'image (LUT, < 1 ms) pour que MediaPipe garde la main
                    self._lut = _gamma_lut(0.55 if self.brightness < 60 else 0.75) if self.brightness < 95 else None
                if self._lut is not None:
                    frame = cv2.LUT(frame, self._lut)
                t0 = time.perf_counter()
                hands = self.tracker.process(frame, int(now * 1000))
                h, side = self._pick_hand(hands)
                if h is not None:
                    self._lost_t = None
                    fh, fw = frame.shape[:2]
                    self.last_out = self.control.update(h.landmarks, now, h.world, fw / fh)
                    sh = self.control.last_shape
                    self.hand = {"side": side, "score": round(h.score, 2), "pose": self.last_out.get("pose"),
                                 "fingers": sh.up if sh else None, "thumb": sh.thumb if sh else None,
                                 "pinch": round(sh.pinch, 2) if sh else None, "curls": sh.curls if sh else None,
                                 "world": h.world is not None}
                elif self.hand is not None:
                    if self._lost_t is None:
                        self._lost_t = now
                        self.control.prev = None  # pas de saut du curseur au retour
                    elif now - self._lost_t > LOST_GRACE:
                        self.control.lost()
                        self.hand, self._lost_t = None, None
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
            "voice": self.voice.status(),
            "light": {"brightness": round(self.brightness), "boost": self._lut is not None},
        }
