"""Mémoire durable de l'agent : %APPDATA%\\Handify\\memory.json (sur ce PC uniquement).

- faits : ce que l'utilisateur a appris à HANDIFY (« Paul = Paul Agossou sur WhatsApp »).
- tâches : les dernières demandes et leur issue, pour reprendre le fil.
L'utilisateur voit, ajoute et efface tout depuis l'application.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from handify.storage.config import APP_DIR

MAX_FACTS, MAX_TASKS = 200, 30


class Memory:
    def __init__(self, path: Path | None = None):
        self.path = path or APP_DIR / "memory.json"
        self._lock = threading.Lock()
        self.facts: list[dict] = []
        self.tasks: list[dict] = []
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            self.facts, self.tasks = d.get("facts", []), d.get("tasks", [])
        except (OSError, json.JSONDecodeError):
            pass

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"facts": self.facts, "tasks": self.tasks}, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.path)

    def remember(self, text: str) -> dict:
        text = " ".join(str(text).split())[:300]
        with self._lock:
            for f in self.facts:  # pas de doublon
                if f["text"].lower() == text.lower():
                    return f
            fid = max((f["id"] for f in self.facts), default=0) + 1
            fact = {"id": fid, "text": text, "t": time.time()}
            self.facts = (self.facts + [fact])[-MAX_FACTS:]
            self._save()
            return fact

    def forget(self, fid: int) -> bool:
        with self._lock:
            n = len(self.facts)
            self.facts = [f for f in self.facts if f["id"] != int(fid)]
            self._save()
            return len(self.facts) < n

    def log_task(self, request: str, outcome: str) -> None:
        with self._lock:
            self.tasks = (self.tasks + [{"t": time.time(), "request": request[:300], "outcome": outcome[:300]}])[-MAX_TASKS:]
            self._save()

    def clear(self) -> None:
        with self._lock:
            self.facts, self.tasks = [], []
            self._save()

    def as_prompt(self) -> str:
        parts = []
        if self.facts:
            parts.append("Ce que tu sais sur l'utilisateur (mémoire) :\n" + "\n".join(f"- #{f['id']} {f['text']}" for f in self.facts[-60:]))
        if self.tasks:
            recent = self.tasks[-6:]
            parts.append("Dernières tâches :\n" + "\n".join(
                f"- {time.strftime('%d/%m %H:%M', time.localtime(t['t']))} « {t['request']} » -> {t['outcome']}" for t in recent))
        return "\n\n".join(parts) or "Mémoire vide pour l'instant."
