"""Porte de sécurité : toute action sur Windows passe par ici.

- fermée par défaut ;
- STOP immédiat : ferme la porte et relâche tout bouton enfoncé ;
- chaque action est comptée pour le journal (pas de capture d'écran, pas de frappe enregistrée).
"""
from __future__ import annotations

import logging
import threading
import time
from collections import deque

log = logging.getLogger("security.gate")


class InputGate:
    def __init__(self, backend):
        self.io = backend            # Win32Input (ou faux backend dans les tests)
        self.enabled = False
        self.down: set[str] = set()  # boutons actuellement enfoncés
        self._frac = (0.0, 0.0)
        self._lock = threading.Lock()
        self.journal: deque = deque(maxlen=200)
        self.stops = 0
        self.on_change = None        # appelé avec True/False quand le contrôle s'ouvre ou se ferme

    # --- état -------------------------------------------------------
    def enable(self) -> None:
        with self._lock:
            self.enabled = True
        self._log("enable")
        if self.on_change:
            self.on_change(True)

    def stop(self, reason: str = "manual") -> None:
        """Arrêt d'urgence : idempotent, sûr depuis n'importe quel thread."""
        with self._lock:
            self.enabled = False
            for b in list(self.down):
                try:
                    self.io.button(b, False)
                except Exception:  # noqa: BLE001 - un STOP ne doit jamais échouer
                    log.exception("relâchement %s", b)
            self.down.clear()
            self.stops += 1
        self._log("stop", reason)
        log.warning("STOP (%s) : contrôle désactivé", reason)
        if self.on_change and reason not in ("camera_stop", "parent_gone"):
            try:
                self.on_change(False)
            except Exception:  # noqa: BLE001 - un STOP ne doit jamais échouer
                log.exception("on_change")

    def _log(self, kind: str, detail: str = "") -> None:
        self.journal.append((time.time(), kind, detail))

    # --- actions (sans effet si la porte est fermée) ----------------
    def move_relative(self, dx: float, dy: float) -> None:
        if not self.enabled:
            return
        x0, y0 = self.io.position()
        vx, vy, vw, vh = self.io.virtual_screen()
        fx, fy = self._frac
        tx = min(max(x0 + dx + fx, vx), vx + vw - 1)
        ty = min(max(y0 + dy + fy, vy), vy + vh - 1)
        ix, iy = int(round(tx)), int(round(ty))
        self._frac = (tx - ix, ty - iy)
        if (ix, iy) != (x0, y0):
            self.io.move_to(ix, iy)

    def move_absolute(self, nx: float, ny: float) -> None:
        """nx, ny dans [0, 1] sur le bureau virtuel."""
        if not self.enabled:
            return
        vx, vy, vw, vh = self.io.virtual_screen()
        self.io.move_to(vx + min(max(nx, 0), 1) * (vw - 1), vy + min(max(ny, 0), 1) * (vh - 1))

    def click(self, button: str = "left", count: int = 1) -> None:
        if self.enabled and button in ("left", "right") and count in (1, 2):
            self.io.click(button, count)
            self._log("click", f"{button}x{count}")

    def press(self, button: str = "left") -> None:
        if self.enabled and button not in self.down:
            self.io.button(button, True)
            self.down.add(button)
            self._log("press", button)

    def release(self, button: str = "left") -> None:
        if button in self.down:  # toujours autorisé, même porte fermée
            self.io.button(button, False)
            self.down.discard(button)
            self._log("release", button)

    def scroll(self, vertical: int = 0, horizontal: int = 0) -> None:
        if self.enabled:
            self.io.scroll(max(-1200, min(1200, int(vertical))), max(-1200, min(1200, int(horizontal))))

    def hotkey(self, *keys: str) -> None:
        if self.enabled:
            self.io.hotkey(*keys)
            self._log("hotkey", "+".join(keys))

    def type_text(self, text: str) -> None:
        """Dictée : jamais d'appui « Entrée » ajouté ici, l'envoi reste une décision explicite."""
        if self.enabled and text:
            self.io.type_text(text.replace("\n", " "))
            self._log("type", f"{len(text)} car.")  # longueur seulement : le texte n'est pas journalisé

    def move_to_pixel(self, x: int, y: int) -> None:
        """Agent : place le curseur au centre d'un élément lu par UI Automation (pixels physiques)."""
        if self.enabled:
            self.io.move_to(int(x), int(y))
            self._log("move_to", "")

    # --- gestes « humains » (agent) : visibles, interrompus net par STOP ---
    def glide_to(self, x: int, y: int, duration: float | None = None) -> bool:
        """Fait glisser le curseur jusqu'à (x, y) en ~0,2-0,6 s, trajectoire légèrement courbe."""
        import math
        import random
        if not self.enabled:
            return False
        x0, y0 = self.io.position()
        dist = math.hypot(x - x0, y - y0)
        if dist < 3:
            return True
        duration = duration if duration is not None else min(0.18 + dist / 2500, 0.6)
        steps = max(int(duration / 0.012), 6)
        bend = random.uniform(-0.12, 0.12) * dist  # petite courbe, comme une main
        nx, ny = -(y - y0) / dist, (x - x0) / dist
        for i in range(1, steps + 1):
            if not self.enabled:
                return False
            t = i / steps
            e = t * t * (3 - 2 * t)  # accélère puis freine
            arc = math.sin(math.pi * t) * bend
            self.io.move_to(x0 + (x - x0) * e + nx * arc, y0 + (y - y0) * e + ny * arc)
            time.sleep(duration / steps)
        self.io.move_to(int(x), int(y))
        return True

    def type_human(self, text: str) -> bool:
        """Frappe lettre par lettre (~15 car./s) ; les textes longs vont plus vite."""
        import random
        if not self.enabled or not text:
            return False
        if len(text) > 160:
            self.type_text(text)
            return True
        for ch in text:
            if not self.enabled:
                return False
            self.io.type_text(ch)
            time.sleep(random.uniform(0.035, 0.085))
        self._log("type", f"{len(text)} car.")
        return True
