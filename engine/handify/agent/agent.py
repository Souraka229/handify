"""Agent autonome : observe l'écran, choisit une action, l'exécute, recommence jusqu'au bout.

Le LLM (Groq) choisit les outils ; le moteur exécute, lit l'écran après chaque action
et bloque lui-même les actions à risque jusqu'à « confirme ». Un STOP coupe tout.
"""
from __future__ import annotations

import json
import logging
import threading
import time

from handify.agent.memory import Memory
from handify.agent.tools import TOOLS, risk_of, valid_keys
from handify.voice.stt import groq_key

log = logging.getLogger("agent")
URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "openai/gpt-oss-120b"
MAX_STEPS = 25
FALLBACKS = ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"]
TPM = 8000  # jetons/minute par modèle (offre Groq actuelle, lu dans les en-têtes)
_QUOTA: dict[str, tuple[float, float]] = {}  # modèle -> (jetons restants, heure de remise à zéro)


def _parse_reset(v: str | None) -> float:
    """« 7.66s », « 1m2.5s », « 120ms » -> secondes."""
    import re as _re
    if not v:
        return 60.0
    v = v.strip()
    try:
        if v.endswith("ms"):
            return float(v[:-2]) / 1000
        m = _re.fullmatch(r"(?:([0-9]+)m)?(?:([0-9.]+)s)?", v)
        if m and (m.group(1) or m.group(2)):
            return int(m.group(1) or 0) * 60 + float(m.group(2) or 0)
    except ValueError:
        pass
    return 60.0


def _model_order(preferred: str) -> list[str]:
    """Le modèle préféré s'il a de la marge, sinon celui qui a le plus de jetons restants."""
    now = time.time()
    def left(m):
        rem, reset = _QUOTA.get(m, (TPM, 0))
        return TPM if now >= reset else rem
    models = [preferred] + [m for m in FALLBACKS if m != preferred]
    if left(preferred) >= 4500:
        return models
    return sorted(models, key=left, reverse=True)


def _foreground_title() -> str:
    import ctypes
    u32 = ctypes.windll.user32
    buf = ctypes.create_unicode_buffer(300)
    u32.GetWindowTextW(u32.GetForegroundWindow(), buf, 300)
    return buf.value

SYSTEM = """Tu es HANDIFY, un agent qui accomplit des tâches sur le PC Windows 11 de l'utilisateur, en autonomie,
comme le ferait une personne au clavier et à la souris. L'utilisateur te parle à voix haute.
Méthode : observe l'écran (liste d'éléments numérotés), fais UNE action à la fois avec un outil, regarde le
résultat, continue jusqu'à ce que la tâche soit finie, puis appelle finish avec un résumé court.
- Windows est en français : noms d'applications français (Bloc-notes, Paramètres, Explorateur de fichiers,
  Calculatrice). Ouvre les applications avec open_app. Navigateur : press_keys ctrl+l puis type_text de l'adresse puis enter.
- Pour cliquer, utilise le numéro [n] de l'élément vu dans la DERNIÈRE observation.
- Taper puis valider : type_text avec submit=true (une seule étape). N'oublie jamais de valider une adresse.
- Chercher sur le web : ctrl+t (nouvel onglet), type_text de la recherche avec submit=true : Chrome cherche sur Google.
  Ne tape pas d'URL de recherche à la main, n'enchaîne pas ctrl+l/esc inutilement.
- Chercher une personne ou une entreprise sur LinkedIn : ctrl+t, puis type_text
  « linkedin.com/search/results/all/?keywords=Prénom%20Nom » avec submit=true.
- Vérifie chaque étape avec « Adresse de la page » et le titre de la fenêtre : si l'adresse a changé comme prévu,
  l'étape a réussi, passe à la suite. Ne refais pas une étape réussie.
- Ne clique JAMAIS sur les boutons du navigateur lui-même (profil, extensions, favoris, menu de Chrome).
- Si une info indispensable manque (destinataire, texte exact...), utilise ask_user. Ne devine jamais un destinataire.
- Quand l'utilisateur t'apprend quelque chose de durable (un contact, une préférence), utilise remember.
- Utilise ta mémoire (ci-dessous) pour résoudre « Paul », « mon groupe », etc.
- Les envois, suppressions et fermetures sont confirmés par l'utilisateur via le moteur : fais l'action normalement.
- Si une action refusée ou un écran inattendu bloque, essaie une autre voie ; après 3 échecs, finish en expliquant.
- Réponds dans la langue de l'utilisateur, phrases courtes, sans jargon."""


class Agent:
    def __init__(self, gate, memory: Memory | None = None, model: str = MODEL, snapshot_fn=None, chat_fn=None,
                 prefs_fn=None):
        from handify.agent.screen import snapshot
        self.gate, self.memory, self.model = gate, memory or Memory(), model
        self.snapshot_fn = snapshot_fn or snapshot
        self._real_screen = snapshot_fn is None  # attente de chargement seulement sur le vrai écran
        self.chat_fn = chat_fn or self._chat
        self.prefs_fn = prefs_fn or (lambda: {})
        self.state = "idle"          # idle, running, asking, confirm, done, error
        self.task = ""
        self.steps: list[dict] = []  # journal visible dans l'interface
        self.message = ""            # question, confirmation attendue ou résumé final
        self._msgs: list[dict] = []
        self._rects: dict[int, tuple] = {}
        self._names: dict[int, str] = {}
        self._ctx = {"app": "", "window": "", "typed_since_focus": False}
        self._wake = threading.Event()
        self._reply: str | None = None
        self._confirm: bool | None = None
        self._thread: threading.Thread | None = None
        self.on_done = None

    # --- interface ---------------------------------------------------
    @property
    def busy(self) -> bool:
        return self.state in ("running", "asking", "confirm")

    def status(self) -> dict:
        return {"state": self.state, "task": self.task, "message": self.message, "steps": self.steps[-12:]}

    def start(self, request: str) -> None:
        if self.busy:
            self.cancel()
            time.sleep(0.2)
        self.task, self.steps, self.message, self.state = request, [], "", "running"
        snap = self._observe()
        self._msgs = [{"role": "system", "content": SYSTEM + "\n\n" + prefs_prompt(self.prefs_fn()) + "\n\n" + self.memory.as_prompt()},
                      {"role": "user", "content": f"{request}\n\nÉcran actuel :\n{snap}"}]
        self._thread = threading.Thread(target=self._loop, name="agent", daemon=True)
        self._thread.start()

    def answer(self, text: str) -> None:
        """Réponse de l'utilisateur à ask_user."""
        self._reply = text
        self._wake.set()

    def confirm(self, ok: bool) -> None:
        self._confirm = ok
        self._wake.set()

    def cancel(self) -> None:
        if self.busy:
            self.state, self.message = "idle", "Tâche arrêtée."
            self._wake.set()

    # --- boucle ------------------------------------------------------
    def _loop(self) -> None:
        try:
            for _ in range(MAX_STEPS):
                if self.state not in ("running",) or not self.gate.enabled:
                    if self.state == "running":
                        self.state, self.message = "idle", "Arrêté : le contrôle est désactivé."
                    return
                msg = self.chat_fn(self._msgs)
                self._msgs.append(msg)
                calls = msg.get("tool_calls") or []
                if not calls:  # le modèle parle sans outil : on le prend comme fin
                    self._finish(_plain(msg.get("content") or "Terminé."))
                    return
                for c in calls:
                    name = c["function"]["name"]
                    try:
                        args = json.loads(c["function"].get("arguments") or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    out = self._run_tool(name, args)
                    if self.state not in ("running",) and name != "finish":
                        return
                    self._msgs.append({"role": "tool", "tool_call_id": c["id"], "content": out})
                    if name == "finish":
                        return
            self._finish("J'ai atteint la limite d'étapes sans finir. Dites-moi comment continuer.")
        except Exception as e:  # noqa: BLE001
            log.exception("agent")
            self.state, self.message = "error", f"Erreur : {str(e)[:150]}"
            self.memory.log_task(self.task, "erreur")

    def _finish(self, summary: str) -> None:
        self.memory.log_task(self.task, summary)  # écrit avant d'annoncer « terminé »
        self.state, self.message = "done", summary
        if self.on_done:
            self.on_done(summary)

    def _wait_user(self, timeout: float = 120.0) -> bool:
        self._wake.clear()
        return self._wake.wait(timeout)

    def _step(self, label: str, status: str = "ok") -> None:
        self.steps.append({"t": time.time(), "label": label, "status": status})

    def _observe(self) -> str:
        try:
            snap = self.snapshot_fn()
        except Exception as e:  # noqa: BLE001
            return f"(lecture de l'écran impossible : {e})"
        if (snap.app, snap.window) != (self._ctx["app"], self._ctx["window"]):
            self._ctx["typed_since_focus"] = False
        self._ctx.update(app=snap.app, window=snap.window, focus=getattr(snap, "focus", ""))
        self._rects = snap.rects
        self._names = {e["id"]: e["name"] for e in snap.elements}
        return snap.as_text()[:3200]

    # --- outils ------------------------------------------------------
    def _run_tool(self, name: str, a: dict) -> str:
        g = self.gate
        if name == "finish":
            self._step("Terminé")
            self._finish(str(a.get("summary", "Terminé."))[:400])
            return "ok"
        if name == "ask_user":
            q = str(a.get("question", ""))[:300]
            self.state, self.message, self._reply = "asking", q, None
            self._step(f"Question : {q}", "ask")
            if not self._wait_user() or self.state != "asking":
                if self.state == "asking":
                    self.state, self.message = "idle", "Pas de réponse : tâche mise en pause."
                return "pas de réponse"
            self.state, self.message = "running", ""
            return f"Réponse de l'utilisateur : {self._reply}\n\nÉcran :\n{self._observe()}"
        if name == "remember":
            f = self.memory.remember(a.get("fact", ""))
            self._step(f"Mémorisé : {f['text']}")
            return f"mémorisé (#{f['id']})"
        if name == "forget":
            ok = self.memory.forget(int(a.get("id", 0) or 0))
            self._step("Oublié" if ok else "Rien à oublier")
            return "effacé" if ok else "introuvable"
        if name == "read_screen":
            return self._observe()
        if name == "wait":
            time.sleep(min(max(float(a.get("seconds", 1) or 1), 0.2), 5))
            return self._observe()

        # actions sur le PC : risque calculé ici
        if name == "press_keys":
            ks = valid_keys(a.get("keys"))
            if ks is None:
                return f"touches refusées : {a.get('keys')}"
            a = {"keys": ks}
        ctx = dict(self._ctx)
        if name == "click":
            el = int(a.get("element", 0) or 0)
            if el not in self._rects:
                return f"élément [{el}] inconnu : relis l'écran"
            ctx["element_name"] = self._names.get(el, "")
        risk = risk_of(name, a, ctx)
        label = _label(name, a, ctx)
        if risk:
            self.state, self.message, self._confirm = "confirm", f"{risk} : {label}. Dites « confirme » ou « annule ».", None
            self._step(f"En attente : {label}", "confirm")
            if not self._wait_user() or self.state != "confirm" or not self._confirm:
                if self.state == "confirm":
                    self.state, self.message = "running", ""
                    return "L'utilisateur a refusé cette action. Ne la refais pas ; termine ou propose autre chose."
                return "annulé"
            self.state, self.message = "running", ""
        if not g.enabled:
            return "contrôle désactivé"
        if name == "open_app":
            ok = self._open_app(str(a.get("name", ""))[:60])
            if ok and getattr(self, "last_open", "") == "activated":
                label = f"Passer sur {a.get('name')} (déjà ouvert)"
            self._step(label, "ok" if ok else "fail")
            return (f"{a.get('name')} est ouvert (au premier plan). Écran :\n" if ok else
                    f"{a.get('name')} ne s'est pas ouvert (nom introuvable dans la recherche ?). Essaie un autre nom "
                    "ou le site web. Écran :\n") + self._observe()
        elif name == "press_keys":
            g.hotkey(*a["keys"])
            if "enter" in a["keys"]:
                self._ctx["typed_since_focus"] = False
                self._ctx["last_target"] = ""  # après Entrée, le focus a bougé (ex. vers la zone de message)
        elif name == "type_text":
            g.type_human(str(a.get("text", ""))[:2000])
            self._ctx["typed_since_focus"] = True
            if a.get("submit"):
                time.sleep(0.15)
                g.hotkey("enter")
                self._ctx["typed_since_focus"] = False
                self._ctx["last_target"] = ""
        elif name == "click":
            l, t, r, b = self._rects[int(a["element"])]
            g.glide_to((l + r) // 2, (t + b) // 2)
            time.sleep(0.12)  # petit temps d'arrêt avant de cliquer, comme une main
            self._ctx["last_target"] = ctx.get("element_name", "")
            time.sleep(0.05)
            g.click(a.get("button", "left") if a.get("button") in ("left", "right") else "left", 2 if a.get("double") else 1)
        elif name == "scroll":
            n = int(min(max(int(a.get("amount", 3) or 3), 1), 10)) * 120
            d = a.get("direction", "down")
            g.scroll({"up": n, "down": -n}.get(d, 0), {"right": n, "left": -n}.get(d, 0))
        else:
            return f"outil inconnu : {name}"
        self._step(label)
        ks = a.get("keys", []) if name == "press_keys" else []
        if self._real_screen and (name == "click" or "enter" in ks or (name == "type_text" and a.get("submit"))):
            self._settle()
        elif self._real_screen and ks and ("tab" in ks or ks[-1] in ("t", "w", "n", "l") and ks[0] in ("ctrl", "alt")):
            self._settle(1.5)  # nouvel onglet, changement d'onglet ou de fenêtre : on laisse l'écran se redessiner
        else:
            time.sleep(0.4)
        return f"fait. Écran :\n{self._observe()}"

    def _settle(self, max_wait: float = 3.0) -> None:
        """Après Entrée ou un clic : attend que la page ou la fenêtre change (chargement), 3 s max."""
        try:
            before = _foreground_title()
        except Exception:  # noqa: BLE001
            time.sleep(1.0)
            return
        end = time.time() + max_wait
        time.sleep(0.35)
        while time.time() < end:
            if _foreground_title() != before:
                time.sleep(0.8)  # le contenu finit de s'afficher
                return
            time.sleep(0.25)

    def _open_app(self, name: str) -> bool:
        """Comme une personne : touche Windows, frappe le nom, attend les résultats, Entrée,
        puis vérifie qu'une nouvelle fenêtre est bien au premier plan (8 s max)."""
        g = self.gate
        if self._real_screen:  # déjà ouverte ? on passe dessus au lieu d'en relancer une (profil Chrome, doublons)
            from handify.agent.windows import activate, find_window
            h = find_window(name)
            if h and activate(h):
                self.last_open = "activated"
                return True
        self.last_open = "launched"
        before = (self._ctx.get("app"), self._ctx.get("window"))
        shell = {"SearchHost.exe", "StartMenuExperienceHost.exe", "SearchApp.exe", "ShellExperienceHost.exe"}
        g.hotkey("win")
        time.sleep(0.8)
        g.type_human(name)
        time.sleep(1.3)  # laisse la recherche Windows proposer le meilleur résultat
        if not g.enabled:
            return False
        g.hotkey("enter")
        end = time.time() + 8
        while time.time() < end and g.enabled:
            time.sleep(0.5)
            try:
                snap = self.snapshot_fn()
            except Exception:  # noqa: BLE001
                continue
            if snap.app in shell or not snap.window:
                continue
            if name.lower() in f"{snap.window} {snap.app}".lower() or (snap.app, snap.window) != before:
                time.sleep(0.6)  # la fenêtre finit de s'afficher
                return True
        g.hotkey("esc")  # referme le menu Démarrer resté ouvert
        return False

    def _chat(self, msgs: list[dict]) -> dict:
        """Appel Groq. Limite de débit (429) : on attend ce que Groq indique, puis on change de modèle."""
        import httpx
        key = groq_key()
        if not key:
            raise RuntimeError("Clé Groq absente")
        last = ""
        for model in _model_order(self.model):
            for attempt in range(2):
                if self.state not in ("running",):
                    raise RuntimeError("tâche arrêtée")
                r = httpx.post(URL, headers={"Authorization": f"Bearer {key}"}, timeout=40, json={
                    "model": model, "messages": _compact(msgs), "tools": TOOLS, "tool_choice": "auto",
                    "temperature": 0.2, "max_completion_tokens": 900,
                    **({"reasoning_effort": "low"} if model.startswith("openai/") else {})})
                try:
                    _QUOTA[model] = (float(r.headers.get("x-ratelimit-remaining-tokens", TPM)),
                                     time.time() + _parse_reset(r.headers.get("x-ratelimit-reset-tokens")))
                except (TypeError, ValueError):
                    pass
                if r.status_code == 429:
                    wait = _retry_after(r)
                    last = f"limite Groq sur {model}"
                    log.warning("%s : attente %.1f s", last, wait)
                    if attempt == 0 and wait <= 12:
                        self.message = f"Groq est saturé, je patiente {wait:.0f} s…"
                        time.sleep(wait)
                        self.message = ""
                        continue
                    break  # modèle suivant
                if r.status_code == 400 and ("validation failed" in r.text or "tool_use_failed" in r.text):
                    # gpt-oss invente parfois un outil (« commentary ») : on redemande, puis autre modèle
                    last = f"réponse invalide de {model}"
                    log.warning("%s : %s", last, r.text[:120])
                    continue
                if r.status_code >= 400:
                    raise RuntimeError(f"Groq {r.status_code} : {r.text[:150]}")
                m = r.json()["choices"][0]["message"]
                out = {"role": "assistant", "content": m.get("content") or ""}
                if m.get("tool_calls"):
                    out["tool_calls"] = [{"id": c["id"], "type": "function", "function": c["function"]} for c in m["tool_calls"]]
                else:
                    tc = _text_tool_call(out["content"])
                    if tc:
                        out["tool_calls"] = [tc]
                return out
        raise RuntimeError(f"Quota Groq atteint ({last}). Réessayez dans une minute.")


def _compact(msgs: list[dict]) -> list[dict]:
    """Seul le dernier écran est envoyé en entier : les anciens sont réduits à leur 1re ligne
    (divise par 3 à 5 les jetons envoyés, d'où moins de limites Groq)."""
    last_tool = max((i for i, m in enumerate(msgs) if m.get("role") == "tool"), default=-1)
    out = []
    for i, m in enumerate(msgs):
        if m.get("role") == "tool" and i != last_tool and len(m.get("content", "")) > 200:
            head = m["content"].split("Écran", 1)[0].strip() or m["content"][:120]
            m = {**m, "content": head[:200] + " (écran précédent omis)"}
        out.append(m)
    return out


def _retry_after(r) -> float:
    import re as _re
    try:
        h = r.headers.get("retry-after")
        if h:
            return float(h)
        m = _re.search(r"try again in ([0-9.]+)s", r.text)
        if m:
            return float(m.group(1)) + 0.5
    except (ValueError, TypeError):
        pass
    return 15.0


def _text_tool_call(content: str) -> dict | None:
    """Le modèle écrit parfois l'appel d'outil en texte ({"type":"finish","arguments":{...}}) : on l'exécute."""
    from handify.agent.tools import TOOLS as _T
    names = {t["function"]["name"] for t in _T}
    t = (content or "").strip()
    if not t.startswith("{"):
        return None
    try:
        d = json.loads(t)
    except json.JSONDecodeError:
        return None
    name = d.get("name") or d.get("type") or d.get("tool")
    args = d.get("arguments") or d.get("args") or d.get("parameters") or {}
    if name in names and isinstance(args, dict):
        return {"id": f"txt{int(time.time() * 1000)}", "type": "function",
                "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}}
    return None


def _plain(text: str) -> str:
    """Le modèle répond parfois {"summary": "..."} en texte : on garde la phrase."""
    t = text.strip()
    if t.startswith("{"):
        try:
            d = json.loads(t)
            for k in ("summary", "message", "reply", "content"):
                if isinstance(d.get(k), str):
                    return d[k]
        except (json.JSONDecodeError, AttributeError):
            pass
    return t[:400]


def prefs_prompt(p: dict) -> str:
    browser = p.get("browser") or "Google Chrome"
    lines = ["Préférences de l'utilisateur (à respecter) :",
             f"- Navigateur : {browser} UNIQUEMENT (open_app « {browser} »), jamais un autre navigateur. "
             "Si le navigateur est déjà ouvert, ouvre un nouvel onglet avec ctrl+t."]
    if p.get("whatsapp", "web") == "web":
        lines.append(f"- WhatsApp : passe par WhatsApp Web dans {browser} (ctrl+t, ctrl+l, web.whatsapp.com, enter, "
                     "attends 4 s), pas par l'application. Puis clique le champ « Rechercher », tape le nom, enter, "
                     "tape le message, enter.")
    else:
        lines.append("- WhatsApp : utilise l'application WhatsApp (open_app « WhatsApp »), puis ctrl+f, le nom, "
                     "enter, le message, enter.")
    return "\n".join(lines)


def _label(name: str, a: dict, ctx: dict) -> str:
    if name == "open_app":
        return f"Ouvrir {a.get('name')}"
    if name == "press_keys":
        return "Touches " + "+".join(a["keys"])
    if name == "type_text":
        return f"Écrire « {str(a.get('text', ''))[:50]} »"
    if name == "click":
        return f"Clic sur « {ctx.get('element_name') or a.get('element')} »"
    if name == "scroll":
        return f"Défiler ({a.get('direction', 'down')})"
    return name
