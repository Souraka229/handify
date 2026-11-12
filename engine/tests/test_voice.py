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
    return io, VoiceService(g, HandControl(g))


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
