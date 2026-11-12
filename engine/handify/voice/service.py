"""Voix : prise au micro -> transcription -> commande -> porte de sécurité.

Les actions passent toutes par InputGate : si le contrôle est coupé, la voix ne fait rien
(sauf « stop », toujours accepté). Une action à risque attend « confirme » dans les 6 s.
"""
from __future__ import annotations

import logging
import threading
import time
from collections import deque

import numpy as np

from handify.voice.commands import Action, norm, parse
from handify.voice.recorder import Recorder
from handify.voice.stt import STT, groq_key

log = logging.getLogger("voice")
CONFIRM_WINDOW = 6.0


class VoiceService:
    def __init__(self, gate, control, language: str = "fr"):
        self.gate, self.control = gate, control
        self.stt = STT(language)
        self.rec = Recorder(self._on_audio)
        self.busy = False
        self.history: deque = deque(maxlen=20)
        self.pending: tuple[Action, float] | None = None

    # --- commandes ---------------------------------------------------
    def toggle(self) -> bool:
        return self.rec.toggle()

    def status(self) -> dict:
        return {"listening": self.rec.listening, "busy": self.busy, "level": round(self.rec.level, 2),
                "error": self.rec.error, "groq": bool(groq_key()), "groq_error": self.stt.groq_error, "language": self.stt.language,
                "pending": self.pending[0].label if self.pending and time.time() - self.pending[1] < CONFIRM_WINDOW else None,
                "history": list(self.history)[-8:]}

    # --- traitement --------------------------------------------------
    def _on_audio(self, audio: np.ndarray) -> None:
        self.busy = True
        try:
            tr = self.stt.transcribe(audio)
            entry = {"t": time.time(), "text": tr.text, "src": tr.source, "stt_s": round(tr.seconds, 2),
                     "audio_s": round(len(audio) / 16000, 1)}
            entry.update(self.handle_text(tr.text))
            self.history.append(entry)
            log.info("voix : %s via %s en %.2f s -> %s", "<texte>", tr.source, tr.seconds, entry.get("result"))
        except Exception as e:  # noqa: BLE001
            log.exception("voix")
            self.history.append({"t": time.time(), "text": "", "result": "error", "detail": str(e)})
        finally:
            self.busy = False

    def handle_text(self, text: str) -> dict:
        if not text.strip():
            return {"result": "empty"}
        if self.pending and norm(text) in ("confirme", "je confirme", "oui", "confirm", "yes"):
            a, t = self.pending
            self.pending = None
            if time.time() - t < CONFIRM_WINDOW:
                return self.execute(a, confirmed=True)
            return {"result": "expired"}
        a = parse(text)
        if a is None:
            return {"result": "unknown"}  # milestone 3 : planificateur Groq
        return self.execute(a)

    def execute(self, a: Action, confirmed: bool = False) -> dict:
        if a.kind == "stop":
            self.gate.stop("voice")
            self.control.lost()
            return {"result": "done", "action": a.label}
        if not self.gate.enabled:
            return {"result": "disabled", "action": a.label}
        if a.meta.get("confirm") and not confirmed:
            self.pending = (a, time.time())
            return {"result": "confirm", "action": a.label}
        if a.kind == "click":
            self.gate.click(*a.args)
        elif a.kind == "hotkey":
            self.gate.hotkey(*a.args)
        elif a.kind == "scroll":
            self.gate.scroll(*a.args)
        elif a.kind == "type":
            self.gate.type_text(a.args[0])
        elif a.kind == "sleep":
            self.control.lost()
            self.control.state = "ASLEEP"
        elif a.kind == "wake":
            self.control.state = "TRACK"
        elif a.kind == "open":
            threading.Thread(target=self._open_app, args=(a.args[0],), daemon=True).start()
        return {"result": "done", "action": a.label}

    def _open_app(self, name: str) -> None:
        """Ouvre une application par la recherche du menu Démarrer (comme à la main)."""
        self.gate.hotkey("win")
        time.sleep(0.6)
        self.gate.type_text(name)
        time.sleep(0.9)
        self.gate.hotkey("enter")
