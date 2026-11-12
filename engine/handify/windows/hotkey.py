"""Raccourci global d'arrêt d'urgence (RegisterHotKey), dans son propre thread Win32."""
from __future__ import annotations

import ctypes
import logging
import threading
from ctypes import wintypes

log = logging.getLogger("windows.hotkey")
MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x0001, 0x0002, 0x4000
VK_ESCAPE, WM_HOTKEY, WM_QUIT = 0x1B, 0x0312, 0x0012


class EmergencyHotkey:
    """Ctrl+Alt+Échap -> callback. Fonctionne même si l'interface est fermée ou bloquée."""

    def __init__(self, callback):
        self.callback = callback
        self.registered = False
        self._tid = None
        self._thread = threading.Thread(target=self._run, name="emergency-hotkey", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def _run(self) -> None:
        u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
        self._tid = k32.GetCurrentThreadId()
        if not u32.RegisterHotKey(None, 1, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, VK_ESCAPE):
            log.error("Ctrl+Alt+Échap déjà pris par une autre application : STOP clavier indisponible")
            return
        self.registered = True
        msg = wintypes.MSG()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                try:
                    self.callback()
                except Exception:  # noqa: BLE001
                    log.exception("callback STOP")
        u32.UnregisterHotKey(None, 1)

    def close(self) -> None:
        if self._tid:
            ctypes.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
