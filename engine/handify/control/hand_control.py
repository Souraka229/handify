"""Contrôle de Windows par la main : machine à états explicite.

États : TRACK (curseur), PINCH (pincement en cours), DRAG, SCROLL_V, SCROLL_H, CLUTCH (poing), ASLEEP.
Les transitions exigent une pose stable sur plusieurs images (pas de décision sur une seule image).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np

from handify.control.filters import OneEuro
from handify.vision.shape import Shape, ShapeTracker


@dataclass
class Calibration:
    sensitivity: float = 1.0      # multiplicateur de vitesse du curseur
    smoothing: float = 0.3        # 0 = réactif, 1 = très lissé
    pinch_on: float = 0.30        # seuil de clic (écart pouce-index en 3D / taille de paume)
    pinch_off: float = 0.45       # hystérésis de relâchement
    hold_to_drag: float = 0.35    # s
    pose_frames: int = 3          # images consécutives pour valider une pose
    wake_hold: float = 2.0        # s de paume immobile, doigts et pouce écartés, pour veille / réveil
    scroll_speed: float = 1.0
    dominant: str = "right"       # main qui pilote quand deux mains sont visibles


def _d(a, b) -> float:
    return float(np.linalg.norm(a[:2] - b[:2]))


def pose_of(sh: Shape, cal: Calibration) -> str:
    ix, mi, ri, pi = sh.up
    # dans un poing le pouce touche souvent l'index replié : un pincement exige un autre doigt tendu
    # ou un index qui reste loin de la paume (pincement naturel, autres doigts repliés)
    if sh.pinch < cal.pinch_on and (mi or ri or pi or sh.index_reach > 0.85):
        return "pinch"
    if not (ix or mi or ri or pi):
        return "fist"
    if ix and mi and ri and not pi:
        return "three"
    if ix and mi and not ri and not pi:
        return "two"
    if ix and mi and ri and pi:
        return "palm"
    return "point"


@dataclass
class HandControl:
    gate: object
    cal: Calibration = field(default_factory=Calibration)
    state: str = "TRACK"

    BASE_GAIN = 2.8

    def __post_init__(self):
        self.f = OneEuro()
        self.shape = ShapeTracker()
        self.last_shape: Shape | None = None
        self.prev: np.ndarray | None = None
        self.prev_t = 0.0
        self.pose_hist: list[str] = []
        self.pinch_t = 0.0
        self.last_click_t = -9.0
        self.scroll_ref: np.ndarray | None = None
        self.scroll_acc = np.zeros(2)
        self.palm_t: float | None = None
        self.palm_pos: np.ndarray | None = None
        self.events: list[str] = []

    # ------------------------------------------------------------------
    def lost(self) -> None:
        """Main sortie du champ : relâche tout, pas de saut au retour."""
        if self.state == "DRAG":
            self.gate.release("left")
        if self.state != "ASLEEP":
            self.state = "TRACK"
        self.prev = self.scroll_ref = None
        self.pose_hist.clear()
        self.palm_t = None
        self.f.reset()
        self.shape.reset()

    def _stable_pose(self, pose: str) -> str | None:
        self.pose_hist = (self.pose_hist + [pose])[-self.cal.pose_frames:]
        return pose if len(self.pose_hist) == self.cal.pose_frames and len(set(self.pose_hist)) == 1 else None

    def update(self, lm: np.ndarray, now: float | None = None, world: np.ndarray | None = None,
               aspect: float = 1.0) -> dict:
        now = time.time() if now is None else now
        cal = self.cal
        self.f.min_cutoff = float(np.interp(cal.smoothing, [0, 1], [4.0, 0.8]))
        sh = self.shape.update(lm, world, aspect)
        self.last_shape = sh
        pinch = sh.pinch
        raw = (lm[5][:2] + lm[9][:2] + lm[13][:2]) / 3.0
        p = self.f(raw.astype(float), now)
        pose = pose_of(sh, cal)
        stable = self._stable_pose(pose)
        out: dict = {"pose": pose, "state": self.state}

        # --- veille / réveil : paume immobile ---------------------------
        if pose == "palm" and sh.thumb:
            if self.palm_t is None or self.palm_pos is None or _d(np.r_[p, 0], np.r_[self.palm_pos, 0]) > 0.03:
                self.palm_t, self.palm_pos = now, p.copy()
            elif now - self.palm_t >= cal.wake_hold:
                self.state = "TRACK" if self.state == "ASLEEP" else "ASLEEP"
                self.events.append("wake" if self.state == "TRACK" else "sleep")
                self.palm_t = None
                self.prev = None
                out["toggled"] = self.state
            out["palm_progress"] = 0.0 if self.palm_t is None else min((now - self.palm_t) / cal.wake_hold, 1.0)
        else:
            self.palm_t = None
        if self.state == "ASLEEP":
            out["state"] = self.state
            return out

        # --- pincement : clic / double-clic / glisser ---------------------
        if self.state in ("TRACK", "CLUTCH") and pinch < cal.pinch_on and stable == "pinch":
            self.state, self.pinch_t = "PINCH", now
        elif self.state in ("PINCH", "DRAG") and stable == "fist":  # le pincement se referme en poing : annulation
            if self.state == "DRAG":
                self.gate.release("left")
                out["drag"] = "cancel"
            self.state = "CLUTCH"
            self.prev = None
        elif self.state == "PINCH":
            if pinch > cal.pinch_off:
                self.gate.click("left")
                out["click"] = "double" if now - self.last_click_t < 0.45 else "single"
                self.last_click_t = now
                self.state = "TRACK"
                self.prev = None  # le curseur repart de là où on a cliqué
            elif now - self.pinch_t >= cal.hold_to_drag:
                self.gate.press("left")
                self.state = "DRAG"
                out["drag"] = "start"
        elif self.state == "DRAG" and pinch > cal.pinch_off:
            self.gate.release("left")
            self.state = "TRACK"
            out["drag"] = "end"

        # --- défilement et pause -----------------------------------------
        if self.state in ("TRACK", "SCROLL_V", "SCROLL_H", "CLUTCH") and stable:
            nxt = {"two": "SCROLL_V", "three": "SCROLL_H", "fist": "CLUTCH"}.get(stable, "TRACK")
            if nxt != self.state:
                self.state, self.scroll_ref, self.scroll_acc = nxt, p.copy(), np.zeros(2)
                self.prev = None
        if self.state in ("SCROLL_V", "SCROLL_H") and self.scroll_ref is not None:
            dv = (p - self.scroll_ref)
            self.scroll_ref = p.copy()
            k = 6000 * cal.scroll_speed
            if self.state == "SCROLL_V":
                self.scroll_acc[1] += -dv[1] * k
            else:
                self.scroll_acc[0] += -dv[0] * k  # main vers la droite de l'utilisateur = défile à droite
            v, h = int(self.scroll_acc[1] / 40) * 40, int(self.scroll_acc[0] / 40) * 40
            if v or h:
                self.gate.scroll(v, h)
                self.scroll_acc -= (h, v)
                out["scroll"] = (v, h)

        # --- curseur (mode trackpad) -------------------------------------
        if self.state == "TRACK" and pose in ("pinch", "fist"):
            self.prev = None  # gel immédiat dès la 1re image : le clic tombe là où on visait
        elif self.state in ("TRACK", "DRAG"):
            if self.prev is not None:
                dt = max(now - self.prev_t, 1e-3)
                delta = p - self.prev
                if dt < 0.3:
                    speed = float(np.linalg.norm(delta)) / dt
                    accel = 0.6 + 1.2 * min(speed / 0.6, 1.0)  # lent = précis, rapide = loin
                    _, _, vw, _ = self.gate.io.virtual_screen()
                    gain = self.BASE_GAIN * cal.sensitivity * accel * vw
                    self.gate.move_relative(-delta[0] * gain, delta[1] * gain)  # image non miroir
                    out["move"] = True
            self.prev, self.prev_t = p.copy(), now
        out["state"] = self.state
        return out
