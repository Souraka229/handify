"""Fenêtres déjà ouvertes : les retrouver et passer dessus, comme un clic dans la barre des tâches."""
from __future__ import annotations

import ctypes
import logging
import time
from ctypes import wintypes

log = logging.getLogger("agent.windows")

# nom dit par l'utilisateur -> exécutable
ALIASES = {
    "google chrome": "chrome.exe", "chrome": "chrome.exe", "navigateur": "chrome.exe",
    "microsoft edge": "msedge.exe", "edge": "msedge.exe", "firefox": "firefox.exe",
    "whatsapp": "whatsapp.exe", "bloc-notes": "notepad.exe", "bloc notes": "notepad.exe", "notepad": "notepad.exe",
    "explorateur de fichiers": "explorer.exe", "explorateur": "explorer.exe", "word": "winword.exe",
    "excel": "excel.exe", "powerpoint": "powerpnt.exe", "outlook": "outlook.exe", "teams": "ms-teams.exe",
    "visual studio code": "code.exe", "vs code": "code.exe", "vscode": "code.exe", "cursor": "cursor.exe",
    "calculatrice": "calculatorapp.exe", "spotify": "spotify.exe", "telegram": "telegram.exe",
}
# fenêtres qui ne sont pas « l'application » (sélecteur de profil, fenêtres sans titre)
SKIP_TITLES = {"", "Google Chrome", "Program Manager", "Paramètres", "Settings"}


def _exe(pid: int) -> str:
    try:
        import psutil
        return psutil.Process(pid).name().lower()
    except Exception:  # noqa: BLE001
        return ""


def list_windows() -> list[tuple[int, str, str]]:
    """Fenêtres visibles de premier niveau, de la plus récente à la plus ancienne : (hwnd, titre, exe)."""
    u32 = ctypes.windll.user32
    out: list[tuple[int, str, str]] = []
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(h, _l):
        if not u32.IsWindowVisible(h) or u32.GetWindow(h, 4):  # 4 = GW_OWNER : pas les fenêtres secondaires
            return True
        buf = ctypes.create_unicode_buffer(300)
        u32.GetWindowTextW(h, buf, 300)
        pid = wintypes.DWORD()
        u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        out.append((int(h), buf.value, _exe(pid.value)))
        return True
    u32.EnumWindows(proc(cb), 0)
    return out


def find_window(name: str) -> int | None:
    n = name.lower().strip()
    exe = ALIASES.get(n)
    for h, title, ex in list_windows():
        if title in SKIP_TITLES:
            continue
        if (exe and ex == exe) or n in title.lower() or (not exe and n.replace(" ", "") in ex):
            return h
    return None


def activate(hwnd: int) -> bool:
    """Passe la fenêtre au premier plan (la restaure si elle est réduite)."""
    u32 = ctypes.windll.user32
    try:
        if u32.IsIconic(hwnd):
            u32.ShowWindow(hwnd, 9)  # SW_RESTORE
        import uiautomation as auto
        with auto.UIAutomationInitializerInThread():
            auto.ControlFromHandle(hwnd).SetActive()
        time.sleep(0.3)
        return u32.GetForegroundWindow() == hwnd
    except Exception:  # noqa: BLE001
        log.exception("activation de la fenêtre")
        return False
