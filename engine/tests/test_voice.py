import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from handify.control.hand_control import HandControl  # noqa: E402
from handify.security.gate import InputGate  # noqa: E402
from handify.voice.commands import parse  # noqa: E402
from handify.voice.service import VoiceService  # noqa: E402
from test_hand_control import FakeIO  # noqa: E402


def svc(enabled=True):
    io = FakeIO()
    g = InputGate(io)
    if enabled:
        g.enable()
    v = VoiceService(g, HandControl(g))
    v.planner = None  # aucun appel réseau dans les tests
    v.agent = None
    return io, v


def test_grammar_fr_en_with_whisper_punctuation():
    assert parse("Clic.").args == ("left", 1)
    assert parse("Double-clic !").args == ("left", 2)
    assert parse("clic droit").args == ("right", 1)
    assert parse("Copie.").args == ("ctrl", "c")
    assert parse("Nouvel onglet").args == ("ctrl", "t")
    assert parse("Descends.").kind == "scroll"
    assert parse("Handify, monte le son s'il te plaît").args == ("volume_up",)
    assert parse("right click").args == ("right", 1)
    assert parse("quel temps fait-il demain") is None


def test_dictation_keeps_accents_and_never_adds_enter():
    io, v = svc()
    v.handle_text("Écris : Bonjour, ça va très bien.")
    assert ("type", "Bonjour, ça va très bien.") in io.log
    assert not [e for e in io.log if e[0] == "hotkey"]


def test_open_app():
    a = parse("Ouvre le bloc-notes")
    assert a.kind == "open" and a.args == ("bloc-notes",)
    assert parse("Lance Chrome.").args == ("Chrome",)


def test_voice_does_nothing_when_control_is_off_but_stop_always_works():
    io, v = svc(enabled=False)
    assert v.handle_text("clic")["result"] == "disabled"
    assert io.log == []
    io2, v2 = svc()
    v2.gate.press("left")
    v2.handle_text("Stop !")
    assert not v2.gate.enabled and ("up", "left") in io2.log


def test_closing_a_window_needs_confirmation():
    io, v = svc()
    assert v.handle_text("Ferme la fenêtre")["result"] == "confirm"
    assert not [e for e in io.log if e[0] == "hotkey"]
    assert v.handle_text("Confirme")["result"] == "done"
    assert ("hotkey", "alt", "f4") in io.log


def test_unknown_goes_to_planner_later():
    _, v = svc()
    assert v.handle_text("range mes fenêtres côte à côte")["result"] == "unknown"


def test_sentence_with_greetings_and_repeats():
    io, v = svc()
    assert v.handle_text("Ho, ho, ho. Clic, clic, clic, clic.")["result"] == "done"
    assert [e for e in io.log if e[0] == "click"] == [("click", "left", 1)]
    io2, v2 = svc()
    v2.handle_text("Ah bonjour, nouvel onglet puis descends")
    assert ("hotkey", "ctrl", "t") in io2.log and any(e[0] == "scroll" for e in io2.log)


def test_engine_holds_the_send_step_whatever_the_llm_says():
    from handify.agent.planner import sanitize
    p = sanitize({"reply": "ok", "steps": [
        {"do": "open", "app": "WhatsApp"}, {"do": "wait", "s": 99}, {"do": "hotkey", "keys": ["ctrl", "f"]},
        {"do": "type", "text": "Paul"}, {"do": "hotkey", "keys": ["enter"]},
        {"do": "type", "text": "Salut"}, {"do": "hotkey", "keys": ["enter"]},
        {"do": "run", "cmd": "format c:"}, {"do": "hotkey", "keys": ["ctrl", "rm -rf"]}]})
    assert p.hold_from == 6 and p.risk == "envoi"          # le 2e Entrée (envoi) attend « confirme »
    assert p.steps[1]["s"] == 5                             # attente plafonnée
    assert len(p.rejected) == 2 and len(p.steps) == 7       # étapes inconnues refusées


def test_planner_flow_with_confirmation(monkeypatch):
    import time as _t

    import handify.voice.service as S
    from handify.agent.planner import sanitize
    io, v = svc()

    class FakePlanner:
        def plan(self, text):
            return sanitize({"reply": "J'envoie.", "steps": [{"do": "open", "app": "WhatsApp"}, {"do": "type", "text": "Salut"},
                                                            {"do": "hotkey", "keys": ["enter"]}]})
    v.planner = FakePlanner()
    monkeypatch.setattr(S, "groq_key", lambda: "x")
    v.stt.groq_error = None
    assert v.handle_text("envoie salut à tout le monde")["result"] == "confirm"
    for _ in range(300):
        if v.pending:
            break
        _t.sleep(0.02)
    assert ("type", "Salut") in io.log and io.log[-1] == ("type", "Salut")  # l'envoi attend
    assert v.handle_text("Confirme.")["result"] == "done"
    n = len(io.log)
    for _ in range(100):
        if len(io.log) > n:
            break
        _t.sleep(0.02)
    assert io.log[-1] == ("hotkey", "enter")


def test_web_search_enter_is_not_held():
    from handify.agent.planner import sanitize
    p = sanitize({"steps": [{"do": "open", "app": "Chrome"}, {"do": "hotkey", "keys": ["ctrl", "l"]},
                            {"do": "type", "text": "youtube.com/results?search_query=musique"}, {"do": "hotkey", "keys": ["enter"]}]})
    assert p.hold_from is None


def test_hands_free_ignores_room_conversation_until_named():
    import time as _t

    from handify.voice.service import HALLUCINATIONS, WAKE
    _, v = svc()
    v.window_until = 0
    assert not v._addressed("tu as vu le match hier ?")
    assert v._addressed("Handify, nouvel onglet")
    assert v._addressed("descends")              # fenêtre de 60 s ouverte
    v.window_until = _t.time() - 1
    assert not v._addressed("copie ça")
    v.wake_required = False
    assert v._addressed("copie ça")
    for heard in ("Hendify, clic", "Andy fi ouvre Chrome", "handy fy stop"):
        assert WAKE.search(heard), heard
    assert HALLUCINATIONS.search("Sous-titres réalisés par la communauté d'Amara.org")
    assert not HALLUCINATIONS.search("clic")


def test_compound_request_is_not_an_app_name():
    from handify.voice.commands import parse_many
    acts, ok = parse_many("Ouvre le Bloc-notes et écris : Bonjour, je suis HANDIFY.")
    assert not ok  # va à l'agent
    assert parse("Ouvre Google Chrome").args == ("Google Chrome",)


def test_open_names_with_et_inside_words():
    assert parse("Ouvre Internet Explorer").kind == "open"
    assert parse("Ouvre Photos").args == ("Photos",)


def test_doubtful_or_tiny_utterances_never_start_a_task(monkeypatch):
    from handify.voice.stt import Transcript
    assert Transcript("Et seskelgues, Jésus-Krúm.", "fr", "groq", 1.0, logprob=-1.2).doubtful
    assert Transcript("Merci.", "fr", "groq", 1.0, no_speech=0.7).doubtful
    assert not Transcript("Nouvel onglet.", "fr", "groq", 1.0, logprob=-0.16).doubtful
    io, v = svc()

    class Boom:
        state = "idle"
        def start(self, text): raise AssertionError("ne doit pas démarrer")
    v.agent = Boom()
    import handify.voice.service as S
    monkeypatch.setattr(S, "groq_key", lambda: "x")
    assert v.handle_text("Non, oui.")["result"] == "too_short"
    assert v.handle_text("Allez, ça.")["result"] == "too_short"


def test_confirm_and_cancel_reach_the_agent():
    _, v = svc()

    class Ag:
        state = "confirm"
        got = None
        def confirm(self, ok): self.got = ok
        def answer(self, t): self.got = ("answer", t)
    v.agent = a = Ag()
    assert v.handle_text("Annule.")["result"] == "cancelled" and a.got is False
    a.state = "confirm"
    assert v.handle_text("Confirme !")["result"] == "done" and a.got is True
    a.state = "asking"
    assert v.handle_text("Paul Agossou")["result"] == "answered" and a.got == ("answer", "Paul Agossou")
