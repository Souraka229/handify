"""Ce que voit l'agent : la fenêtre active lue par UI Automation (texte, pas d'image).

Chaque élément utile reçoit un numéro ; l'agent clique « l'élément 12 », le moteur
retrouve son rectangle. Aucune capture d'écran n'est prise ni envoyée.
"""
from __future__ import annotations

import ctypes
import logging
import time
from dataclasses import dataclass, field

log = logging.getLogger("agent.screen")
USEFUL = {"ButtonControl", "EditControl", "HyperlinkControl", "ListItemControl", "MenuItemControl", "TabItemControl",
          "CheckBoxControl", "RadioButtonControl", "ComboBoxControl", "TreeItemControl", "DocumentControl",
          "TextControl", "DataItemControl", "SplitButtonControl"}
TYPE_FR = {"ButtonControl": "bouton", "EditControl": "champ", "HyperlinkControl": "lien", "ListItemControl": "élément",
           "MenuItemControl": "menu", "TabItemControl": "onglet", "CheckBoxControl": "case", "RadioButtonControl": "option",
           "ComboBoxControl": "liste", "TreeItemControl": "élément", "DocumentControl": "document", "TextControl": "texte",
           "DataItemControl": "ligne", "SplitButtonControl": "bouton"}


@dataclass
class Snapshot:
    window: str = ""
    app: str = ""
    focus: str = ""   # nom de l'élément qui a le focus clavier
    elements: list[dict] = field(default_factory=list)   # envoyé au LLM
    rects: dict[int, tuple[int, int, int, int]] = field(default_factory=dict)  # gardé par le moteur
    seconds: float = 0.0

    def as_text(self) -> str:
        lines = [f"Fenêtre active : « {self.window} » ({self.app})" + (f", focus clavier : « {self.focus} »" if self.focus else "")]
        for e in self.elements:
            v = f" = « {e['value']} »" if e.get("value") else ""
            lines.append(f"[{e['id']}] {e['type']} « {e['name']} »{v}")
        if not self.elements:
            lines.append("(aucun élément lisible)")
        return "\n".join(lines)


def _process_name(pid: int) -> str:
    try:
        import psutil
        return psutil.Process(pid).name()
    except Exception:  # noqa: BLE001
        return ""


def snapshot(max_elems: int = 45, budget_s: float = 1.5, max_depth: int = 25) -> Snapshot:
    import uiautomation as auto
    t0 = time.time()
    snap = Snapshot()
    with auto.UIAutomationInitializerInThread():
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        win = auto.ControlFromHandle(hwnd) if hwnd else None
        if win is None:
            return snap
        snap.window = (win.Name or "")[:120]
        snap.app = _process_name(win.ProcessId)
        try:
            f = auto.GetFocusedControl()
            snap.focus = (f.Name or f.ControlTypeName or "")[:80] if f else ""
        except Exception:  # noqa: BLE001
            pass
        n = 0
        seen: set[tuple] = set()
        for ctrl, depth in auto.WalkControl(win, includeTop=False, maxDepth=max_depth):
            if time.time() - t0 > budget_s or n >= max_elems:
                break
            try:
                ct = ctrl.ControlTypeName
                if ct not in USEFUL or ctrl.IsOffscreen:
                    continue
                name = (ctrl.Name or "").strip().replace("\n", " ")[:80]
                value = ""
                if ct in ("EditControl", "ComboBoxControl"):
                    try:
                        value = (ctrl.GetValuePattern().Value or "")[:80]
                    except Exception:  # noqa: BLE001
                        pass
                if not name and not value and ct not in ("EditControl", "DocumentControl"):
                    continue
                r = ctrl.BoundingRectangle
                if r.width() <= 2 or r.height() <= 2:
                    continue
                key = (ct, name, r.left // 8, r.top // 8)
                if key in seen:
                    continue
                seen.add(key)
                n += 1
                snap.elements.append({"id": n, "type": TYPE_FR.get(ct, ct), "name": name, "value": value})
                snap.rects[n] = (r.left, r.top, r.right, r.bottom)
            except Exception:  # noqa: BLE001 - un élément qui disparaît pendant la lecture
                continue
    snap.seconds = time.time() - t0
    return snap
