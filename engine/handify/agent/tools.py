"""Outils de l'agent (format « tools » OpenAI/Groq) et risque calculé par le moteur."""
from __future__ import annotations

import re

from handify.agent.planner import MESSAGING, NAMED_KEYS

RISKY_CLICK = re.compile(r"\b(envoyer|envoi|send|supprimer|delete|effacer|payer|pay|acheter|buy|commander|order|"
                         r"publier|publish|post|poster|transf[eé]rer|virement|confirmer l'achat|d[eé]sinstaller|uninstall)\b", re.I)

SEARCH_FIELD = re.compile(r"recherch|search|find|chercher|filtr|nouvelle discussion|new chat", re.I)


def _fn(name: str, desc: str, props: dict | None = None, required: list[str] | None = None) -> dict:
    return {"type": "function", "function": {"name": name, "description": desc, "parameters": {
        "type": "object", "properties": props or {}, "required": required or []}}}


TOOLS = [
    _fn("open_app", "Ouvre une application par la recherche du menu Démarrer.", {"name": {"type": "string"}}, ["name"]),
    _fn("press_keys", "Appuie sur un raccourci clavier. Touches : ctrl shift alt win tab enter esc left up right down "
        "space pageup pagedown home end delete backspace f4 f5, ou une lettre/un chiffre.",
        {"keys": {"type": "array", "items": {"type": "string"}}}, ["keys"]),
    _fn("type_text", "Tape du texte là où se trouve le curseur de saisie. submit=true appuie ensuite sur Entrée "
        "(adresse web, recherche, envoi).", {"text": {"type": "string"}, "submit": {"type": "boolean"}}, ["text"]),
    _fn("click", "Clique au centre d'un élément de l'écran, désigné par son numéro [n] dans la dernière observation.",
        {"element": {"type": "integer"}, "button": {"type": "string", "enum": ["left", "right"]},
         "double": {"type": "boolean"}}, ["element"]),
    _fn("scroll", "Fait défiler la fenêtre active.", {"direction": {"type": "string", "enum": ["up", "down", "left", "right"]},
                                                     "amount": {"type": "integer", "description": "crans, 1 à 10"}}, ["direction"]),
    _fn("wait", "Attend que l'écran se mette à jour (max 5 s).", {"seconds": {"type": "number"}}, ["seconds"]),
    _fn("read_screen", "Relit la fenêtre active (liste des éléments numérotés)."),
    _fn("remember", "Mémorise durablement un fait utile sur l'utilisateur (contact, préférence, habitude).",
        {"fact": {"type": "string"}}, ["fact"]),
    _fn("forget", "Efface un fait de la mémoire par son numéro #id.", {"id": {"type": "integer"}}, ["id"]),
    _fn("ask_user", "Pose une question à l'utilisateur quand une information indispensable manque. La tâche reprend "
        "avec sa réponse.", {"question": {"type": "string"}}, ["question"]),
    _fn("finish", "Termine la tâche et résume ce qui a été fait (ou pourquoi c'est impossible).",
        {"summary": {"type": "string"}}, ["summary"]),
]


def valid_keys(keys) -> list[str] | None:
    ks = [str(k).lower().strip() for k in (keys or [])][:4]
    ok = ks and all(k in NAMED_KEYS or re.fullmatch(r"[a-z0-9]", k) for k in ks)
    return ks if ok else None


def risk_of(name: str, args: dict, ctx: dict) -> str | None:
    """ctx : {"app", "window", "typed_since_focus", "element_name"}. Retourne la raison si l'action attend « confirme »."""
    where = f"{ctx.get('app', '')} {ctx.get('window', '')}"
    if name == "press_keys":
        ks = args.get("keys") or []
        if ks in (["alt", "f4"], ["ctrl", "w"]) or "delete" in ks:
            return "fermeture ou suppression"
        target = ctx.get("focus") or ctx.get("last_target") or ""
        # Entrée dans un champ de recherche = ouvrir une discussion, pas envoyer
        if "enter" in ks and ctx.get("typed_since_focus") and MESSAGING.search(where) and not SEARCH_FIELD.search(target):
            return "envoi d'un message"
    if name == "type_text" and args.get("submit"):
        target = ctx.get("focus") or ctx.get("last_target") or ""
        if MESSAGING.search(where) and not SEARCH_FIELD.search(target):
            return "envoi d'un message"
    if name == "click":
        if RISKY_CLICK.search(ctx.get("element_name", "")):
            return f"clic sur « {ctx.get('element_name')} »"
    return None
