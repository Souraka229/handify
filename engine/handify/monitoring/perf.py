"""Gestionnaire de performance adaptatif.

- pleine cadence quand une main est visible ;
- cadence réduite (veille légère) après quelques secondes sans main, plus basse sur batterie ;
- mesures réelles : FPS traités, latence par image, CPU et RAM du processus, batterie.
"""
from __future__ import annotations

import os
import time
from collections import deque

import psutil


class PerfManager:
    ACTIVE_FPS = 30
    IDLE_FPS = 10
    IDLE_FPS_BATTERY = 5
    IDLE_AFTER = 4.0  # s sans main

    def __init__(self):
        self.proc = psutil.Process(os.getpid())
        self.proc.cpu_percent()
        self.lat: deque = deque(maxlen=90)
        self.frames: deque = deque(maxlen=90)
        self.last_hand = 0.0
        self.metrics: dict = {}
        self._last_sample = 0.0

    def frame_done(self, latency_s: float, hand_seen: bool) -> None:
        now = time.time()
        self.lat.append(latency_s)
        self.frames.append(now)
        if hand_seen:
            self.last_hand = now

    @property
    def on_battery(self) -> bool:
        b = psutil.sensors_battery()
        return bool(b and not b.power_plugged)

    def target_fps(self) -> int:
        if time.time() - self.last_hand < self.IDLE_AFTER:
            return self.ACTIVE_FPS
        return self.IDLE_FPS_BATTERY if self.on_battery else self.IDLE_FPS

    def mode(self) -> str:
        return "actif" if self.target_fps() == self.ACTIVE_FPS else "veille légère"

    def sample(self) -> dict:
        """Échantillonne CPU/RAM au plus une fois par seconde."""
        now = time.time()
        if now - self._last_sample >= 1.0:
            self._last_sample = now
            fps = 0.0
            if len(self.frames) > 1:
                span = self.frames[-1] - self.frames[0]
                fps = (len(self.frames) - 1) / span if span > 0 else 0.0
            if self.frames and now - self.frames[-1] > 1.0:
                fps = 0.0
            b = psutil.sensors_battery()
            self.metrics = {
                "fps": round(fps, 1),
                "latency_ms": round(1000 * sum(self.lat) / len(self.lat), 1) if self.lat else 0.0,
                "cpu": round(self.proc.cpu_percent() / (os.cpu_count() or 1), 1),
                "ram_mb": round(self.proc.memory_info().rss / 2**20, 1),
                "mode": self.mode(),
                "battery": None if b is None else {"percent": round(b.percent), "plugged": b.power_plugged},
            }
        return self.metrics
