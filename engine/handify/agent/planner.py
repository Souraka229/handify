"""Planificateur Groq : transforme une demande libre en étapes simples.

Le LLM propose, le moteur dispose : chaque étape est vérifiée contre une liste blanche,
et le risque (envoi d'un message, fermeture) est calculé ici, jamais par le LLM.
"""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field

from handify.voice.stt import groq_key

log = logging.getLogger("agent.planner")
URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "openai/gpt-oss-20b"
MAX_STEPS = 14
NAMED_KEYS = {"ctrl", "shift", "alt", "win", "tab", "enter", "esc", "left", "up", "right", "down", "space",
              "pageup", "pagedown", "home", "end", "delete", "backspace", "f4", "f5",
              "volume_up", "volume_down", "volume_mute", "play_pause"}
MESSAGING = re.compile(r"whatsapp|telegram|messenger|signal|outlook|mail|thunderbird|teams|slack|discord|"
                       r"skype|sms|messages|linkedin|instagram|facebook|twitter|x\.com", re.I)
CONTEXT_TTL = 120.0  # s : une réponse à une question de l'agent complète la demande précédente

SYSTEM = """Tu es HANDIFY, un assistant qui pilote un PC Windows 11 au clavier pour une personne qui parle.
Réponds UNIQUEMENT en JSON : {"reply": str, "question": str|null, "steps": [...]}
- reply : une phrase courte, en français (ou en anglais si on te parle anglais), qui dit ce que tu fais.
- question : si une information indispensable manque (destinataire, texte du message, nom du fichier...),
  pose UNE question courte et laisse steps vide. Ne devine jamais un destinataire ni un message.
- steps, parmi :
  {"do":"open","app":"WhatsApp"}          ouvre une application par le menu Démarrer
  {"do":"wait","s":2}                     attend (max 5 s), utile après open
  {"do":"hotkey","keys":["ctrl","f"]}     raccourci clavier (touches : ctrl shift alt win tab enter esc
                                          left up right down space pageup pagedown home end delete
                                          backspace f4 f5, ou une lettre/un chiffre)
  {"do":"type","text":"..."}              tape du texte
  {"do":"scroll","dy":-480}               défile (négatif = vers le bas)
  {"do":"click"}                          clic à la position actuelle du curseur
Pas de souris à coordonnées : passe par les raccourcis et la recherche des applications.
Navigateur : Ctrl+L puis l'adresse ; pour chercher, tape directement l'URL de recherche
(ex. youtube.com/results?search_query=musique+beninoise) puis Entrée.
WhatsApp Desktop : Ctrl+F cherche une discussion, taper le nom, Entrée l'ouvre, taper le message, Entrée l'envoie.
Ajoute toujours l'appui Entrée final d'un envoi : le moteur demandera lui-même la confirmation à l'utilisateur.
Si la demande n'est pas une action sur le PC (bavardage), réponds dans reply avec steps vide."""


@dataclass
class Plan:
    reply: str = ""
    question: str | None = None
    steps: list[dict] = field(default_factory=list)
    hold_from: int | None = None   # index de la 1re étape qui attend « confirme »
    risk: str = ""
    seconds: float = 0.0
    rejected: list[str] = field(default_factory=list)


def _valid_key(k: str) -> bool:
    return k in NAMED_KEYS or bool(re.fullmatch(r"[a-z0-9]", k))


def sanitize(raw: dict) -> Plan:
    plan = Plan(reply=str(raw.get("reply") or "")[:300], question=(str(raw["question"])[:300] if raw.get("question") else None))
    for st in (raw.get("steps") or [])[:MAX_STEPS]:
        if not isinstance(st, dict):
            continue
        do = st.get("do")
        if do == "open" and str(st.get("app", "")).strip():
            plan.steps.append({"do": "open", "app": str(st["app"]).strip()[:60]})
        elif do == "wait":
            plan.steps.append({"do": "wait", "s": float(min(max(float(st.get("s", 1) or 1), 0.2), 5))})
        elif do == "hotkey":
            keys = [str(k).lower().strip() for k in (st.get("keys") or [])][:4]
            if keys and all(_valid_key(k) for k in keys):
                plan.steps.append({"do": "hotkey", "keys": keys})
            else:
                plan.rejected.append(f"touches refusées : {keys}")
        elif do == "type" and str(st.get("text", "")):
            plan.steps.append({"do": "type", "text": str(st["text"])[:1000]})
        elif do == "scroll":
            plan.steps.append({"do": "scroll", "dy": int(max(-1200, min(1200, int(st.get("dy", 0) or 0))))})
        elif do == "click":
            plan.steps.append({"do": "click"})
        else:
            plan.rejected.append(f"étape refusée : {str(st)[:80]}")
    assess_risk(plan)
    return plan


def assess_risk(plan: Plan) -> None:
    """Calculé par le moteur. Bloque avant : un Entrée qui suit la dernière saisie (envoi),
    Alt+F4, Ctrl+W, Suppr."""
    last_type = max((i for i, s in enumerate(plan.steps) if s["do"] == "type"), default=None)
    # un Entrée après une saisie n'est un « envoi » que dans une messagerie (pas une recherche web)
    messaging = any(MESSAGING.search(s.get("app", "") + " " + s.get("text", "")) for s in plan.steps)
    for i, s in enumerate(plan.steps):
        if s["do"] != "hotkey":
            continue
        k = s["keys"]
        if messaging and last_type is not None and i > last_type and "enter" in k:
            plan.hold_from, plan.risk = i, "envoi"
            return
        if k in (["alt", "f4"], ["ctrl", "w"]) or "delete" in k:
            plan.hold_from, plan.risk = i, "fermeture ou suppression"
            return


class Planner:
    def __init__(self, model: str = MODEL):
        self.model = model
        self.context: list[dict] = []
        self.context_t = 0.0

    def plan(self, text: str) -> Plan:
        import httpx
        key = groq_key()
        if not key:
            raise RuntimeError("Clé Groq absente du Gestionnaire d'identifiants")
        if time.time() - self.context_t > CONTEXT_TTL:
            self.context = []
        msgs = [{"role": "system", "content": SYSTEM}, *self.context[-6:], {"role": "user", "content": text}]
        t0 = time.time()
        r = httpx.post(URL, headers={"Authorization": f"Bearer {key}"}, timeout=20, json={
            "model": self.model, "messages": msgs, "temperature": 0.2,
            "response_format": {"type": "json_object"}, "max_completion_tokens": 900})
        r.raise_for_status()
        content = r.json()["choices"][0]["message"]["content"]
        try:
            plan = sanitize(json.loads(content))
        except (json.JSONDecodeError, TypeError, ValueError):
            plan = Plan(reply="Je n'ai pas réussi à préparer cette action.")
        plan.seconds = time.time() - t0
        # on garde l'échange tant que l'agent attend une réponse
        if plan.question:
            self.context += [{"role": "user", "content": text}, {"role": "assistant", "content": content}]
            self.context_t = time.time()
        else:
            self.context = []
        return plan
