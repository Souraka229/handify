"""Filtre One Euro : stable à l'arrêt, réactif en mouvement (Casiez et al., 2012)."""
from __future__ import annotations

import math

import numpy as np


class OneEuro:
    def __init__(self, min_cutoff: float = 2.0, beta: float = 0.08, d_cutoff: float = 1.0):
        self.min_cutoff, self.beta, self.d_cutoff = min_cutoff, beta, d_cutoff
        self.x: np.ndarray | None = None
        self.dx = np.zeros(2)
        self.t = 0.0

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        tau = 1.0 / (2 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / dt)

    def __call__(self, p: np.ndarray, t: float) -> np.ndarray:
        if self.x is None:
            self.x, self.t, self.dx = p.astype(float).copy(), t, np.zeros(2)
            return self.x.copy()
        dt = max(t - self.t, 1e-3)
        self.dx += self._alpha(self.d_cutoff, dt) * ((p - self.x) / dt - self.dx)
        cutoff = self.min_cutoff + self.beta * float(np.linalg.norm(self.dx))
        self.x = self.x + self._alpha(cutoff, dt) * (p - self.x)
        self.t = t
        return self.x.copy()

    def reset(self) -> None:
        self.x = None
