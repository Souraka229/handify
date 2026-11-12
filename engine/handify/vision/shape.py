"""Forme de la main : doigts tendus ou pliés, écart de pincement.

Calculé sur les points 3D « monde » de MediaPipe (en mètres) quand ils sont disponibles :
contrairement aux points de l'image, ils ne changent pas quand la main tourne, s'incline
ou s'éloigne de la caméra. Chaque doigt a une hystérésis (seuil d'ouverture différent du
seuil de fermeture) pour qu'un doigt à mi-course ne clignote pas d'une image à l'autre.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

FINGERS = [(5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16), (17, 18, 19, 20)]  # MCP, PIP, DIP, bout
CURL_UP, CURL_DOWN = 85.0, 125.0  # degrés cumulés : sous 85 = tendu, au-dessus de 125 = plié
THUMB_OUT, THUMB_IN = 0.55, 0.42  # bout du pouce / base de l'index, en tailles de paume


@dataclass
class Shape:
    up: list[bool]        # [index, majeur, annulaire, auriculaire]
    thumb: bool           # pouce écarté
    pinch: float          # écart pouce-index en tailles de paume
    index_reach: float    # distance bout de l'index / centre de la paume, en tailles de paume
    curls: list[float]    # angle de flexion cumulé par doigt (diagnostic)


def _angle(u: np.ndarray, v: np.ndarray) -> float:
    nu, nv = np.linalg.norm(u), np.linalg.norm(v)
    if nu < 1e-9 or nv < 1e-9:
        return 0.0
    return float(np.degrees(np.arccos(np.clip(np.dot(u, v) / (nu * nv), -1.0, 1.0))))


def _seg_dist(p: np.ndarray, a: np.ndarray, b: np.ndarray) -> float:
    ab = b - a
    t = float(np.clip(np.dot(p - a, ab) / max(float(np.dot(ab, ab)), 1e-12), 0.0, 1.0))
    return float(np.linalg.norm(p - (a + t * ab)))


def curl(P: np.ndarray, f: tuple[int, int, int, int]) -> float:
    m, p, d, t = (P[i] for i in f)
    return _angle(m - P[0], p - m) + _angle(p - m, d - p) + _angle(d - p, t - d)


class ShapeTracker:
    def __init__(self) -> None:
        self.up: list[bool] | None = None
        self.thumb: bool | None = None

    def reset(self) -> None:
        self.up = self.thumb = None

    def update(self, lm: np.ndarray, world: np.ndarray | None = None, aspect: float = 1.0) -> Shape:
        if world is not None:
            P = world.astype(float)
        else:  # repli : points image, corrigés du rapport largeur/hauteur pour que les distances soient justes
            P = lm.astype(float).copy()
            P[:, 0] *= aspect
            P[:, 2] *= aspect
        size = max(float(np.linalg.norm(P[9] - P[0])), 1e-6)
        curls = [curl(P, f) for f in FINGERS]
        if self.up is None:
            self.up = [c < (CURL_UP + CURL_DOWN) / 2 for c in curls]
        else:
            self.up = [True if c < CURL_UP else False if c > CURL_DOWN else prev for c, prev in zip(curls, self.up)]
        spread = float(np.linalg.norm(P[4] - P[5])) / size
        if self.thumb is None:
            self.thumb = spread > (THUMB_OUT + THUMB_IN) / 2
        else:
            self.thumb = True if spread > THUMB_OUT else False if spread < THUMB_IN else self.thumb
        pinch = min(float(np.linalg.norm(P[4] - P[8])), _seg_dist(P[4], P[7], P[8])) / size
        palm = P[[0, 5, 9, 13, 17]].mean(axis=0)
        reach = float(np.linalg.norm(P[8] - palm)) / size
        return Shape(list(self.up), bool(self.thumb), pinch, reach, [round(c) for c in curls])
