import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from handify.agent.agent import Agent  # noqa: E402
from handify.agent.memory import Memory  # noqa: E402
from handify.agent.screen import Snapshot  # noqa: E402
from handify.security.gate import InputGate  # noqa: E402
from test_hand_control import FakeIO  # noqa: E402


def snap_whatsapp():
    s = Snapshot(window="WhatsApp", app="WhatsApp.exe")
    s.elements = [{"id": 1, "type": "champ", "name": "Rechercher", "value": ""},
                  {"id": 2, "type": "bouton", "name": "Envoyer", "value": ""}]
    s.rects = {1: (100, 100, 300, 130), 2: (900, 700, 940, 740)}
    return s


def scripted(calls):
    """Faux LLM : rejoue une liste d'appels d'outils, un par tour."""
    it = iter(calls)

    def chat(msgs):
        try:
            name, args = next(it)
        except StopIteration:
            return {"role": "assistant", "content": "fini"}
        return {"role": "assistant", "content": "", "tool_calls": [
            {"id": f"c{len(msgs)}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}
    return chat


def make(calls, tmp_path):
    io = FakeIO()
    g = InputGate(io)
    g.enable()
    ag = Agent(g, Memory(tmp_path / "m.json"), snapshot_fn=snap_whatsapp, chat_fn=scripted(calls))
    return io, ag


def typed(io):
    return "".join(e[1] for e in io.log if e[0] == "type")


def wait_for(cond, t=8.0):
    end = time.time() + t
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_autonomous_task_with_send_confirmation_and_memory(tmp_path):
    io, ag = make([("remember", {"fact": "Paul = Paul Agossou sur WhatsApp"}),
                   ("click", {"element": 1}), ("type_text", {"text": "Paul Agossou"}),
                   ("press_keys", {"keys": ["enter"]}), ("type_text", {"text": "J'arrive"}),
                   ("press_keys", {"keys": ["enter"]}), ("finish", {"summary": "Message envoyé à Paul."})], tmp_path)
    ag.start("dis à Paul que j'arrive")
    assert wait_for(lambda: ag.state == "confirm")
    assert typed(io) == "Paul AgossouJ'arrive"
    assert io.log.count(("hotkey", "enter")) == 1  # la sélection de la discussion, pas l'envoi
    ag.confirm(True)
    assert wait_for(lambda: ag.state == "done")
    assert io.log.count(("hotkey", "enter")) == 2 and ag.message == "Message envoyé à Paul."
    m = Memory(tmp_path / "m.json")  # relue depuis le disque
    assert m.facts[0]["text"].startswith("Paul =") and m.tasks[-1]["outcome"] == "Message envoyé à Paul."
    assert "Paul Agossou" in m.as_prompt()


def test_refused_send_is_not_done(tmp_path):
    io, ag = make([("click", {"element": 2}), ("finish", {"summary": "Annulé."})], tmp_path)
    ag.start("envoie")
    assert wait_for(lambda: ag.state == "confirm")
    ag.confirm(False)
    assert wait_for(lambda: ag.state == "done")
    assert not [e for e in io.log if e[0] == "click"]


def test_ask_user_then_continue(tmp_path):
    io, ag = make([("ask_user", {"question": "Quel message ?"}), ("type_text", {"text": "Salut"}),
                   ("finish", {"summary": "ok"})], tmp_path)
    ag.start("écris un message")
    assert wait_for(lambda: ag.state == "asking") and ag.message == "Quel message ?"
    ag.answer("Salut")
    assert wait_for(lambda: ag.state == "done")
    assert typed(io) == "Salut"


def test_stop_halts_the_agent(tmp_path):
    io, ag = make([("ask_user", {"question": "?"})] + [("scroll", {"direction": "down"})] * 20, tmp_path)
    ag.start("tâche longue")
    assert wait_for(lambda: ag.state == "asking")
    ag.gate.stop("test")
    ag.answer("vas-y")
    time.sleep(0.5)
    assert not [e for e in io.log if e[0] == "scroll"]


def test_unknown_element_and_bad_keys_are_refused(tmp_path):
    io, ag = make([("click", {"element": 99}), ("press_keys", {"keys": ["ctrl", "rm -rf"]}),
                   ("finish", {"summary": "x"})], tmp_path)
    ag.start("x")
    assert wait_for(lambda: ag.state == "done")
    assert not [e for e in io.log if e[0] in ("click", "hotkey")]


def test_type_with_submit_is_one_step_and_send_is_still_held(tmp_path):
    io, ag = make([("click", {"element": 1}), ("type_text", {"text": "Paul", "submit": True}),
                   ("type_text", {"text": "Salut", "submit": True}), ("finish", {"summary": "ok"})], tmp_path)
    ag.start("x")
    assert wait_for(lambda: ag.state == "confirm")      # 2e saisie validée = envoi : bloquée
    assert typed(io) == "Paul" and io.log.count(("hotkey", "enter")) == 1
    ag.confirm(True)
    assert wait_for(lambda: ag.state == "done")
    assert typed(io) == "PaulSalut" and io.log.count(("hotkey", "enter")) == 2
