"""Voix : prise au micro -> transcription -> commandes simples ou planificateur Groq -> porte de sécurité.

Les actions passent toutes par InputGate : si le contrôle est coupé, la voix ne fait rien
(sauf « stop », toujours accepté). Une action à risque attend « confirme ».
"""
from __future__ import annotations

import logging
import threading
import time
from collections import deque
from typing import Callable

import numpy as np

import re

from handify.agent.agent import Agent
from handify.agent.memory import Memory
from handify.agent.planner import Plan, Planner
from handify.voice.commands import FILLERS, Action, norm, parse_many
from handify.voice.recorder import ContinuousListener, Recorder
from handify.voice.stt import STT, groq_key

log = logging.getLogger("voice")
CONFIRM_WINDOW = 20.0
YES = {"confirme", "je confirme", "confirmer", "oui", "oui vas y", "vas y", "envoie", "confirm", "yes", "go"}
NO = {"non", "annule", "laisse tomber", "no", "cancel"}
# « Handify » tel que Whisper l'écrit souvent
WAKE = re.compile(r"\b(h?[ae]nd[iy] ?f[iy]e?|hand if i|handy ?fy|andy ?fi|hand[iy]fy?)\b", re.I)
WINDOW = 60.0  # s : après une phrase acceptée, plus besoin de dire « Handify »
# phrases que Whisper invente sur du bruit ou de la musique
HALLUCINATIONS = re.compile(r"sous-titr|amara\.org|merci d'avoir regard|abonnez-vous|thanks for watching|"
                            r"^\W*(merci|thank you)\W*$|^\W*$", re.I)


class VoiceService:
    def __init__(self, gate, control, language: str = "fr"):
        self.gate, self.control = gate, control
        self.stt = STT(language)
        self.planner = Planner()
        self.rec = Recorder(self._on_audio)
        self.live = ContinuousListener(lambda a: self._on_audio(a, live=True))
        self.memory = Memory()
        self.prefs: dict = {}
        self.agent: Agent | None = Agent(gate, self.memory, prefs_fn=lambda: self.prefs)
        self.wake_required = True
        self.window_until = 0.0
        self.busy = False
        self.history: deque = deque(maxlen=20)
        self.pending: tuple[str, Callable[[], None], float] | None = None
        self.question: str | None = None
        self.running_plan = False

    def toggle(self) -> bool:
        self.window_until = time.time() + WINDOW  # appui volontaire : pas besoin du nom
        return self.rec.toggle()

    def set_hands_free(self, on: bool, wake_required: bool | None = None) -> bool:
        if wake_required is not None:
            self.wake_required = bool(wake_required)
        if on:
            self.live.start()
        else:
            self.live.stop()
        return on

    def status(self) -> dict:
        p = self.pending if self.pending and time.time() - self.pending[2] < CONFIRM_WINDOW else None
        return {"listening": self.rec.listening, "busy": self.busy or self.running_plan, "level": round(self.rec.level, 2),
                "error": self.rec.error, "groq": bool(groq_key()), "groq_error": self.stt.groq_error,
                "language": self.stt.language, "pending": p[0] if p else None, "question": self.question,
                "history": list(self.history)[-8:],
                "hands_free": self.live.active, "speaking": self.live.speaking, "wake_required": self.wake_required,
                "window": max(0, round(self.window_until - time.time())),
                "agent": self.agent.status() if self.agent else None,
                "memory": {"facts": self.memory.facts[-50:], "tasks": self.memory.tasks[-10:]}}

    # --- micro -------------------------------------------------------
    def _on_audio(self, audio: np.ndarray, live: bool = False) -> None:
        self.busy = True
        try:
            tr = self.stt.transcribe(audio)
            if HALLUCINATIONS.search(tr.text.strip()):
                return
            entry = {"t": time.time(), "text": tr.text, "src": tr.source, "stt_s": round(tr.seconds, 2)}
            if tr.doubtful:
                if not live or WAKE.search(tr.text) or time.time() < self.window_until:
                    self.history.append({**entry, "result": "inaudible"})
                return
            if live and not self._addressed(tr.text):
                return  # conversation autour de l'ordinateur : ignorée, rien n'est gardé
            entry.update(self.handle_text(WAKE.sub(" ", tr.text).strip(" ,.")))
            self.history.append(entry)
            log.info("voix via %s en %.2f s -> %s", tr.source, tr.seconds, entry.get("result"))
        except Exception as e:  # noqa: BLE001
            log.exception("voix")
            self.history.append({"t": time.time(), "text": "", "result": "error", "detail": str(e)[:160]})
        finally:
            self.busy = False

    def _addressed(self, text: str) -> bool:
        """Mains libres : la phrase m'est-elle adressée ?"""
        ag = self.agent
        talking = ag is not None and ag.state in ("asking", "confirm")
        if not self.wake_required or talking or self.pending or time.time() < self.window_until or WAKE.search(text):
            self.window_until = time.time() + WINDOW
            return True
        return False

    # --- compréhension -----------------------------------------------
    def handle_text(self, text: str) -> dict:
        t = norm(text)
        if not t:
            return {"result": "empty"}
        ag = self.agent
        if ag is not None and ag.state == "asking":
            ag.answer(text)
            return {"result": "answered"}
        if ag is not None and ag.state == "confirm":
            if t in YES:
                ag.confirm(True)
                return {"result": "done", "action": "confirmé"}
            if t in NO:
                ag.confirm(False)
                return {"result": "cancelled"}
        if self.pending:
            label, run, t0 = self.pending
            if t in YES:
                self.pending = None
                if time.time() - t0 > CONFIRM_WINDOW:
                    return {"result": "expired", "action": label}
                if not self.gate.enabled:
                    return {"result": "disabled", "action": label}
                run()
                return {"result": "done", "action": label}
            if t in NO:
                self.pending = None
                return {"result": "cancelled", "action": label}
        actions, understood = parse_many(text)
        if any(a.kind == "stop" for a in actions):
            if ag is not None:
                ag.cancel()
            return self.execute(Action("stop", label="STOP"))
        if understood:
            return self.run_actions(actions)
        if ag is not None and groq_key():
            if not self.gate.enabled:
                return {"result": "disabled"}
            meaningful = [w for w in t.split() if w not in FILLERS and len(w) > 1]
            if len(meaningful) < 3:  # « Non, oui », « Allez, ça » : pas une tâche
                return {"result": "too_short"}
            ag.start(text)
            return {"result": "agent", "action": "Tâche lancée"}
        if self.planner and groq_key() and self.stt.groq_error is None:
            return self.ask_planner(text)
        if actions:  # pas de planificateur : on fait au moins ce qui a été compris
            return self.run_actions(actions)
        return {"result": "unknown"}

    def run_actions(self, actions: list[Action]) -> dict:
        res: dict = {"result": "done"}
        for a in actions:
            res = self.execute(a)
            if res["result"] != "done":
                break
        res["action"] = " + ".join(a.label for a in actions)
        return res

    def ask_planner(self, text: str) -> dict:
        try:
            plan = self.planner.plan(text)
        except Exception as e:  # noqa: BLE001
            log.warning("planificateur : %s", e)
            return {"result": "error", "detail": "Planificateur Groq injoignable"}
        self.question = plan.question
        out = {"reply": plan.question or plan.reply, "plan_s": round(plan.seconds, 2),
               "steps": [_step_label(s) for s in plan.steps]}
        if plan.question:
            return {**out, "result": "question"}
        if not plan.steps:
            return {**out, "result": "reply"}
        if not self.gate.enabled:
            return {**out, "result": "disabled"}
        head = plan.steps if plan.hold_from is None else plan.steps[:plan.hold_from]
        tail = [] if plan.hold_from is None else plan.steps[plan.hold_from:]
        self._run_steps(head, then=(lambda: self._ask_confirm(plan, tail)) if tail else None)
        return {**out, "result": "confirm" if tail else "running"}

    def _ask_confirm(self, plan: Plan, tail: list[dict]) -> None:
        label = f"{plan.risk} : {' puis '.join(_step_label(s) for s in tail)}"
        self.pending = (label, lambda: self._run_steps(tail), time.time())

    # --- exécution ---------------------------------------------------
    def _run_steps(self, steps: list[dict], then: Callable[[], None] | None = None) -> None:
        def run():
            self.running_plan = True
            try:
                for s in steps:
                    if not self.gate.enabled:  # STOP pendant le plan : on s'arrête net
                        return
                    _do_step(self, s)
                    time.sleep(0.15)
                if then:
                    then()
            except Exception:  # noqa: BLE001
                log.exception("étape")
            finally:
                self.running_plan = False
        threading.Thread(target=run, name="plan", daemon=True).start()

    def execute(self, a: Action, confirmed: bool = False) -> dict:
        if a.kind == "stop":
            self.gate.stop("voice")
            self.control.lost()
            self.pending = None
            return {"result": "done", "action": a.label}
        if not self.gate.enabled:
            return {"result": "disabled", "action": a.label}
        if a.meta.get("confirm") and not confirmed:
            self.pending = (a.label, lambda: self.execute(a, confirmed=True), time.time())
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
            if self.agent is not None:  # ouverture « humaine » vérifiée
                threading.Thread(target=self.agent._open_app, args=(a.args[0],), daemon=True).start()
            else:
                self._run_steps([{"do": "open", "app": a.args[0]}])
        return {"result": "done", "action": a.label}


def _do_step(svc: VoiceService, s: dict) -> None:
    g = svc.gate
    if s["do"] == "open":
        g.hotkey("win")
        time.sleep(0.7)
        g.type_text(s["app"])
        time.sleep(1.0)
        g.hotkey("enter")
        time.sleep(1.2)
    elif s["do"] == "wait":
        time.sleep(s["s"])
    elif s["do"] == "hotkey":
        g.hotkey(*s["keys"])
    elif s["do"] == "type":
        g.type_text(s["text"])
    elif s["do"] == "scroll":
        g.scroll(s["dy"], 0)
    elif s["do"] == "click":
        g.click("left", 1)


def _step_label(s: dict) -> str:
    return {"open": lambda: f"ouvrir {s['app']}", "wait": lambda: f"attendre {s['s']:g} s",
            "hotkey": lambda: "+".join(s["keys"]), "type": lambda: f"écrire « {s['text'][:40]} »",
            "scroll": lambda: "défiler", "click": lambda: "clic"}[s["do"]]()
