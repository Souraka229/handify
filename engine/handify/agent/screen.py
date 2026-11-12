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
    url: str = ""     # navigateur : adresse de la page
    elements: list[dict] = field(default_factory=list)   # envoyé au LLM
    rects: dict[int, tuple[int, int, int, int]] = field(default_factory=dict)  # gardé par le moteur
    seconds: float = 0.0

    def as_text(self) -> str:
        lines = [f"Fenêtre active : « {self.window} » ({self.app})" + (f", focus clavier : « {self.focus} »" if self.focus else "")]
        if self.url:
            lines.append(f"Adresse de la page : {self.url}")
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


WINDOW_BUTTONS = {"Réduire", "Agrandir", "Restaurer", "Fermer", "Minimize", "Maximize", "Restore", "Close"}
BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe"}


def _collect(auto, root, snap: Snapshot, seen: set, limit: int, t0: float, budget_s: float, max_depth: int,
             skip_types: set | None = None) -> None:
    n0 = len(snap.elements)
    for ctrl, _depth in auto.WalkControl(root, includeTop=False, maxDepth=max_depth):
        if time.time() - t0 > budget_s or len(snap.elements) - n0 >= limit:
            return
        try:
            ct = ctrl.ControlTypeName
            if ct not in USEFUL or (skip_types and ct in skip_types) or ctrl.IsOffscreen:
                continue
            name = (ctrl.Name or "").strip().replace("\n", " ")[:80]
            value = ""
            if ct in ("EditControl", "ComboBoxControl"):
                try:
                    value = (ctrl.GetValuePattern().Value or "")[:80]
                except Exception:  # noqa: BLE001
                    pass
            if not name and not value and ct not in ("EditControl",):
                continue
            if name in WINDOW_BUTTONS:
                continue
            # texte déjà lu dans sa ligne (« Admis au BDSD » dans « Admis au BDSD 14:57 … ») ou ponctuation seule
            if ct == "TextControl" and (len(name) <= 2 or any(name in e["name"] for e in snap.elements[-8:])):
                continue
            r = ctrl.BoundingRectangle
            if r.width() <= 2 or r.height() <= 2:
                continue
            key = (ct, name, r.left // 8, r.top // 8)
            if key in seen:
                continue
            seen.add(key)
            i = len(snap.elements) + 1
            snap.elements.append({"id": i, "type": TYPE_FR.get(ct, ct), "name": name, "value": value})
            snap.rects[i] = (r.left, r.top, r.right, r.bottom)
        except Exception:  # noqa: BLE001 - un élément qui disparaît pendant la lecture
            continue


def _browser(auto, win, snap: Snapshot, max_elems: int, t0: float, budget_s: float, max_depth: int) -> None:
    """Navigateur : adresse, puis le CONTENU de la page en priorité (pas les favoris ni les boutons de Chrome)."""
    seen: set = set()
    doc = None
    try:
        addr = win.EditControl(searchDepth=12, Compare=lambda c, d: "adresse" in (c.Name or "").lower() or "address" in (c.Name or "").lower())
        if addr.Exists(0.2, 0):
            snap.url = (addr.GetValuePattern().Value or "")[:200]
    except Exception:  # noqa: BLE001
        pass
    # Chrome imbrique des documents vides : on prend celui qui porte le titre de la page, le plus grand
    best, best_key = None, (False, 0)
    try:
        for ctrl, _d in auto.WalkControl(win, includeTop=False, maxDepth=14):
            if ctrl.ControlTypeName != "DocumentControl" or ctrl.IsOffscreen:
                continue
            r = ctrl.BoundingRectangle
            key = (bool((ctrl.Name or "").strip()), r.width() * r.height())
            if key > best_key:
                best, best_key = ctrl, key
            if time.time() - t0 > 0.6:
                break
    except Exception:  # noqa: BLE001
        best = None
    doc = best if best_key[1] > 0 else None
    if doc is not None:
        _collect(auto, doc, snap, seen, max_elems - 6, t0, budget_s, max_depth, skip_types={"DocumentControl"})
    # quelques éléments de Chrome utiles (onglets) à la fin
    _collect(auto, win, snap, seen, 6 if doc is not None else max_elems, t0, budget_s + 0.4, 8,
             skip_types={"DocumentControl", "TextControl", "MenuItemControl"})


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
        if snap.app.lower() in BROWSERS:
            _browser(auto, win, snap, max_elems, t0, budget_s, max_depth)
            snap.seconds = time.time() - t0
            return snap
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
