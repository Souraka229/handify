"""Entrées souris/clavier Windows via Win32 SendInput (ctypes, aucune dépendance).

Plus rapide que PyAutoGUI (pas de pause de 0,1 s), gère le défilement horizontal,
le multi-écran (bureau virtuel) et les écrans à mise à l'échelle (DPI).
"""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

IS_WINDOWS = sys.platform == "win32"

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
MOVE, LEFTDOWN, LEFTUP, RIGHTDOWN, RIGHTUP = 0x0001, 0x0002, 0x0004, 0x0008, 0x0010
WHEEL, HWHEEL, ABSOLUTE, VIRTUALDESK = 0x0800, 0x1000, 0x8000, 0x4000
KEYUP, EXTENDED, UNICODE = 0x0002, 0x0001, 0x0004
SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79

VK = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "tab": 0x09, "enter": 0x0D, "esc": 0x1B,
      "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "volume_up": 0xAF, "volume_down": 0xAE,
      "volume_mute": 0xAD, "play_pause": 0xB3, "next_track": 0xB0, "prev_track": 0xB1, "space": 0x20,
      "pageup": 0x21, "f4": 0x73, "f5": 0x75, "d": 0x44, "pagedown": 0x22, "home": 0x24, "end": 0x23, "delete": 0x2E, "backspace": 0x08}
_EXTENDED_KEYS = {0x25, 0x26, 0x27, 0x28, 0x21, 0x22, 0x24, 0x23, 0x2E, 0x5B, 0xAF, 0xAE, 0xAD, 0xB3, 0xB0, 0xB1}


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


class Win32Input:
    """Primitive d'entrée. Toute la logique de sécurité est au-dessus (InputGate)."""

    def __init__(self):
        if not IS_WINDOWS:
            raise RuntimeError("Win32Input nécessite Windows")
        self.u32 = ctypes.windll.user32
        try:  # coordonnées physiques même avec une mise à l'échelle 125 % / 150 %
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            self.u32.SetProcessDPIAware()
        self.u32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)

    def _send(self, *inputs: INPUT) -> int:
        arr = (INPUT * len(inputs))(*inputs)
        return self.u32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))

    def _mouse(self, flags: int, dx: int = 0, dy: int = 0, data: int = 0) -> INPUT:
        return INPUT(type=INPUT_MOUSE, u=_U(mi=MOUSEINPUT(dx, dy, ctypes.c_ulong(data & 0xFFFFFFFF).value, flags, 0, 0)))

    # --- écran et position -----------------------------------------
    def virtual_screen(self) -> tuple[int, int, int, int]:
        g = self.u32.GetSystemMetrics
        return g(SM_XVIRTUALSCREEN), g(SM_YVIRTUALSCREEN), g(SM_CXVIRTUALSCREEN), g(SM_CYVIRTUALSCREEN)

    def position(self) -> tuple[int, int]:
        p = wintypes.POINT()
        self.u32.GetCursorPos(ctypes.byref(p))
        return p.x, p.y

    def move_to(self, x: float, y: float) -> None:
        vx, vy, vw, vh = self.virtual_screen()
        nx = int(round((x - vx) * 65535 / max(vw - 1, 1)))
        ny = int(round((y - vy) * 65535 / max(vh - 1, 1)))
        self._send(self._mouse(MOVE | ABSOLUTE | VIRTUALDESK, nx, ny))

    # --- boutons et molette ----------------------------------------
    def button(self, button: str, down: bool) -> None:
        f = {("left", True): LEFTDOWN, ("left", False): LEFTUP,
             ("right", True): RIGHTDOWN, ("right", False): RIGHTUP}[(button, down)]
        self._send(self._mouse(f))

    def click(self, button: str = "left", count: int = 1) -> None:
        d, u = (LEFTDOWN, LEFTUP) if button == "left" else (RIGHTDOWN, RIGHTUP)
        self._send(*[self._mouse(f) for _ in range(count) for f in (d, u)])

    def scroll(self, vertical: int = 0, horizontal: int = 0) -> None:
        """Unités : 120 = un cran de molette. vertical > 0 = haut ; horizontal > 0 = droite."""
        ev = []
        if vertical:
            ev.append(self._mouse(WHEEL, data=int(vertical)))
        if horizontal:
            ev.append(self._mouse(HWHEEL, data=int(horizontal)))
        if ev:
            self._send(*ev)

    # --- clavier ----------------------------------------------------
    def _key(self, vk: int, up: bool) -> INPUT:
        flags = (KEYUP if up else 0) | (EXTENDED if vk in _EXTENDED_KEYS else 0)
        return INPUT(type=INPUT_KEYBOARD, u=_U(ki=KEYBDINPUT(vk, 0, flags, 0, 0)))

    def hotkey(self, *keys: str) -> None:
        vks = [VK[k] if k in VK else ord(k.upper()) for k in keys]
        self._send(*[self._key(v, False) for v in vks], *[self._key(v, True) for v in reversed(vks)])

    def type_text(self, text: str) -> None:
        """Tape du texte Unicode (accents, emoji) sans dépendre de la disposition du clavier."""
        ev = []
        for ch in text:
            if ch == "\n":
                ev += [self._key(VK["enter"], False), self._key(VK["enter"], True)]
                continue
            data = ch.encode("utf-16-le")
            for i in range(0, len(data), 2):  # caractères hors BMP : deux unités UTF-16
                code = int.from_bytes(data[i:i + 2], "little")
                for up in (False, True):
                    ev.append(INPUT(type=INPUT_KEYBOARD, u=_U(ki=KEYBDINPUT(0, code, UNICODE | (KEYUP if up else 0), 0, 0))))
        for i in range(0, len(ev), 64):
            self._send(*ev[i:i + 64])
