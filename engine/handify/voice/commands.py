"""Commandes vocales simples, sans LLM (FR/EN) : rapides, prévisibles, hors-ligne.

parse() renvoie une Action ou None. Ce qui n'est pas reconnu ici ira au planificateur
Groq (milestone 3). Aucune commande ne valide ni n'envoie un message : « entrée » doit
être dit explicitement.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field


@dataclass
class Action:
    kind: str                 # click, hotkey, scroll, type, stop, sleep, wake, open
    args: tuple = ()
    label: str = ""
    meta: dict = field(default_factory=dict)


def norm(t: str) -> str:
    t = unicodedata.normalize("NFD", t.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = re.sub(r"[^\w\s']", " ", t)
    return re.sub(r"\s+", " ", t).strip()


# (motif sur le texte normalisé, action)
RULES: list[tuple[str, Action]] = [
    (r"^(stop|stoppe|arrete|arrete tout|halte|stop everything)$", Action("stop", label="STOP")),
    (r"^(double clic|double clique|double click)$", Action("click", ("left", 2), "Double-clic")),
    (r"^(clic droit|clique droit|click droit|right click)$", Action("click", ("right", 1), "Clic droit")),
    (r"^(clic|clique|click|clic gauche|left click)$", Action("click", ("left", 1), "Clic")),
    (r"^(copie|copier|copy)$", Action("hotkey", ("ctrl", "c"), "Copier")),
    (r"^(colle|coller|paste)$", Action("hotkey", ("ctrl", "v"), "Coller")),
    (r"^(coupe|couper|cut)$", Action("hotkey", ("ctrl", "x"), "Couper")),
    (r"^(annule|annuler|undo)$", Action("hotkey", ("ctrl", "z"), "Annuler")),
    (r"^(retablis|retablir|refais|redo)$", Action("hotkey", ("ctrl", "y"), "Rétablir")),
    (r"^(tout selectionner|selectionne tout|select all)$", Action("hotkey", ("ctrl", "a"), "Tout sélectionner")),
    (r"^(enregistre|enregistrer|sauvegarde|save)$", Action("hotkey", ("ctrl", "s"), "Enregistrer")),
    (r"^(entree|valide|valider|enter|press enter)$", Action("hotkey", ("enter",), "Entrée")),
    (r"^(echap|echappe|escape|annule ca)$", Action("hotkey", ("esc",), "Échap")),
    (r"^(efface|supprime|backspace)$", Action("hotkey", ("backspace",), "Effacer")),
    (r"^(espace|space)$", Action("hotkey", ("space",), "Espace")),
    (r"^(nouvel onglet|new tab)$", Action("hotkey", ("ctrl", "t"), "Nouvel onglet")),
    (r"^(ferme l'onglet|ferme l onglet|fermer l'onglet|close tab)$", Action("hotkey", ("ctrl", "w"), "Fermer l'onglet")),
    (r"^(onglet suivant|next tab)$", Action("hotkey", ("ctrl", "tab"), "Onglet suivant")),
    (r"^(onglet precedent|previous tab)$", Action("hotkey", ("ctrl", "shift", "tab"), "Onglet précédent")),
    (r"^(rouvre l'onglet|rouvre l onglet|reopen tab)$", Action("hotkey", ("ctrl", "shift", "t"), "Rouvrir l'onglet")),
    (r"^(actualise|rafraichis|recharge|refresh|reload)$", Action("hotkey", ("f5",), "Actualiser")),
    (r"^(retour|page precedente|go back)$", Action("hotkey", ("alt", "left"), "Page précédente")),
    (r"^(page suivante|go forward)$", Action("hotkey", ("alt", "right"), "Page suivante")),
    (r"^(ferme la fenetre|fermer la fenetre|ferme la fenetre active|close window)$", Action("hotkey", ("alt", "f4"), "Fermer la fenêtre", {"confirm": True})),
    (r"^(change de fenetre|fenetre suivante|switch window)$", Action("hotkey", ("alt", "tab"), "Fenêtre suivante")),
    (r"^(reduis|reduire|minimise|minimize)( la fenetre)?$", Action("hotkey", ("win", "down"), "Réduire")),
    (r"^(agrandis|agrandir|maximise|maximize)( la fenetre)?$", Action("hotkey", ("win", "up"), "Agrandir")),
    (r"^(fenetre a gauche|window left)$", Action("hotkey", ("win", "left"), "Fenêtre à gauche")),
    (r"^(fenetre a droite|window right)$", Action("hotkey", ("win", "right"), "Fenêtre à droite")),
    (r"^(montre le bureau|bureau|show desktop)$", Action("hotkey", ("win", "d"), "Bureau")),
    (r"^(menu demarrer|demarrer|start menu)$", Action("hotkey", ("win",), "Menu Démarrer")),
    (r"^(monte le son|plus fort|volume up)$", Action("hotkey", ("volume_up",), "Volume +")),
    (r"^(baisse le son|moins fort|volume down)$", Action("hotkey", ("volume_down",), "Volume -")),
    (r"^(coupe le son|muet|mute)$", Action("hotkey", ("volume_mute",), "Muet")),
    (r"^(pause|lecture|play|play pause)$", Action("hotkey", ("play_pause",), "Lecture/Pause")),
    (r"^(descends|defile vers le bas|descend|scroll down|plus bas)$", Action("scroll", (-480, 0), "Défiler vers le bas")),
    (r"^(monte|defile vers le haut|scroll up|plus haut)$", Action("scroll", (480, 0), "Défiler vers le haut")),
    (r"^(page bas|page down)$", Action("hotkey", ("pagedown",), "Page bas")),
    (r"^(page haut|page up)$", Action("hotkey", ("pageup",), "Page haut")),
    (r"^(tout en haut|debut de la page|top of page)$", Action("hotkey", ("ctrl", "home"), "Haut de page")),
    (r"^(tout en bas|fin de la page|bottom of page)$", Action("hotkey", ("ctrl", "end"), "Bas de page")),
    (r"^(veille|mets toi en veille|pause handify|go to sleep)$", Action("sleep", label="Veille")),
    (r"^(reveille toi|reveil|wake up)$", Action("wake", label="Réveil")),
]
_COMPILED = [(re.compile(p), a) for p, a in RULES]

_DICTATE = re.compile(r"^(ecris|ecrit|ecrie|ecrire|tape|saisis|dicte|write|type)\s+(.+)$")
_OPEN = re.compile(r"^(ouvre|ouvrir|lance|lancer|demarre|open|launch|start)\s+(.+)$")
_OPEN_RAW = re.compile(r"^\s*\w+\s+(l'|le |la |les |the )?", re.I)
_DICTATE_RAW = re.compile(r"^\s*(écris|ecris|écrit|ecrit|écrie|ecrie|écrire|ecrire|tape|saisis|dicte|write|type)\s*[:,]?\s+", re.I)


def parse(text: str) -> Action | None:
    t = norm(text)
    t = re.sub(r"^(handify|s'il te plait|stp|please)\s+|\s+(s'il te plait|stp|please)$", "", t).strip()
    if not t:
        return None
    for rx, a in _COMPILED:
        if rx.match(t):
            return Action(a.kind, a.args, a.label, dict(a.meta))
    if _DICTATE.match(t):
        raw = _DICTATE_RAW.sub("", text.strip(), count=1).strip()
        return Action("type", (raw,), f"Écrire « {raw} »")
    m = _OPEN.match(t)
    # « ouvre X » seulement pour un nom court ; « ouvre le bloc-notes et écris… » va à l'agent
    if m and len(m.group(2).split()) <= 4 and ":" not in text and not re.search(r"\b(et|puis|ensuite|and|then|pour|to)\b", m.group(2)):
        app = _OPEN_RAW.sub("", re.sub(r"^(handify)\W+", "", text.strip(), flags=re.I), count=1).strip(" .!?")
        return Action("open", (app,), f"Ouvrir {app}")
    return None


FILLERS = {"ah", "oh", "ho", "eh", "euh", "heu", "hum", "hmm", "bon", "alors", "ok", "okay", "bonjour", "salut",
           "hey", "merci", "voila", "oui", "non", "ca", "va", "donc", "hello", "hi", "so", "well", "handify",
           "allez", "bah", "ben", "quoi", "hein", "voila", "si", "yes", "no", "eh", "ouais"}
_SPLIT = re.compile(r"[.;!?,]+|\s+(?:et|puis|ensuite|apres|and|then)\s+", re.I)
MAX_ACTIONS = 5


def _strip_fillers(seg: str) -> str:
    words = seg.split()
    while words and norm(words[0]) in FILLERS:
        words.pop(0)
    # « clic clic clic » -> « clic » : mots répétés à la suite fusionnés
    out = [w for i, w in enumerate(words) if i == 0 or norm(w) != norm(words[i - 1])]
    return " ".join(out)


def parse_many(text: str) -> tuple[list[Action], bool]:
    """Découpe une phrase parlée en commandes. Retourne (actions, tout_compris).

    tout_compris = False : au moins un morceau n'est pas une commande simple, la phrase
    entière ira au planificateur."""
    whole = parse(_strip_fillers(text))
    if whole is not None:  # cas simple, et dictée (dont le texte peut contenir des virgules)
        return [whole], True
    acts: list[Action] = []
    understood = True
    for seg in _SPLIT.split(text):
        seg = _strip_fillers(seg.strip())
        if not seg or all(norm(w) in FILLERS for w in seg.split()):
            continue
        a = parse(seg)
        if a is None:
            understood = False
            continue
        if not (acts and acts[-1].kind == a.kind and acts[-1].args == a.args):
            acts.append(a)
    return acts[:MAX_ACTIONS], understood and bool(acts)
