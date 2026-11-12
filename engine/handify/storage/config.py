"""Configuration persistante dans %APPDATA%\\Handify\\config.json (jamais dans le dossier du code)."""
from __future__ import annotations

import json
import os
import threading
from dataclasses import asdict, fields
from pathlib import Path

from handify.control.hand_control import Calibration

APP_DIR = Path(os.environ.get("HANDIFY_HOME") or Path(os.environ.get("APPDATA", Path.home())) / "Handify")

DEFAULTS = {
    "camera_index": 0,
    "width": 640,
    "height": 480,
    "max_hands": 1,
    "min_hand_score": 0.6,     # conservé pour compatibilité, plus utilisé (voir Engine._pick_hand)
    "min_detection": 0.6,      # MediaPipe : trouver une nouvelle main
    "min_presence": 0.5,       # MediaPipe : la main suivie est-elle toujours là ?
    "min_tracking": 0.5,       # MediaPipe : suivi d'une image à l'autre
    "low_light_boost": True,
    "voice_language": "fr",
    "browser": "Google Chrome",  # navigateur imposé à l'agent
    "whatsapp": "web",         # "web" = WhatsApp Web dans le navigateur, "app" = application WhatsApp
    "control_on": False,       # dernier état voulu du contrôle (restauré au redémarrage du moteur, pas après STOP)
    "hands_free": False,       # micro ouvert en continu
    "wake_required": True,     # en mains libres : dire « Handify » pour ouvrir une fenêtre de 60 s    # "fr", "en" ou "auto"   # éclaircit l'image dans une pièce sombre
    "preview": True,
    "calibration": asdict(Calibration()),
}


class Config:
    def __init__(self, path: Path | None = None):
        self.path = path or APP_DIR / "config.json"
        self._lock = threading.Lock()
        self.data = json.loads(json.dumps(DEFAULTS))
        if self.path.exists():
            try:
                saved = json.loads(self.path.read_text(encoding="utf-8"))
                self._merge(saved)
            except (json.JSONDecodeError, OSError):
                pass  # fichier corrompu : on repart des valeurs par défaut

    def _merge(self, patch: dict) -> None:
        cal_keys = {f.name for f in fields(Calibration)}
        for k, v in patch.items():
            if k == "calibration" and isinstance(v, dict):
                self.data["calibration"].update({ck: cv for ck, cv in v.items() if ck in cal_keys})
            elif k in DEFAULTS and k != "calibration":
                self.data[k] = v

    def update(self, patch: dict) -> dict:
        with self._lock:
            self._merge(patch)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)  # écriture atomique : pas de config à moitié écrite en cas de coupure
            return self.data

    def calibration(self) -> Calibration:
        return Calibration(**self.data["calibration"])
