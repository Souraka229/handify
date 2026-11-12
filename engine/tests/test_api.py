import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["HANDIFY_TOKEN"] = "jeton-test"

from fastapi.testclient import TestClient  # noqa: E402

from handify.api.server import build_app  # noqa: E402
from handify.engine import Engine  # noqa: E402
from handify.storage.config import Config  # noqa: E402
from test_hand_control import FakeIO  # noqa: E402

H = {"x-handify-token": "jeton-test"}


def client(tmp_path):
    eng = Engine(io=FakeIO(), config=Config(tmp_path / "config.json"))
    return eng, TestClient(build_app(eng))


def test_token_required_everywhere(tmp_path):
    _, c = client(tmp_path)
    assert c.get("/health").status_code == 200
    for method, path in [("get", "/status"), ("post", "/control/enable"), ("post", "/config"), ("get", "/cameras")]:
        assert getattr(c, method)(path).status_code == 401, path
    assert c.get("/status", headers={"x-handify-token": "faux"}).status_code == 401


def test_control_disabled_by_default_and_stop(tmp_path):
    eng, c = client(tmp_path)
    assert c.get("/status", headers=H).json()["control"]["enabled"] is False
    c.post("/control/enable", headers=H)
    assert eng.gate.enabled
    eng.gate.press("left")
    c.post("/control/stop", headers=H)
    assert not eng.gate.enabled and ("up", "left") in eng.gate.io.log


def test_config_persisted_validated_and_applied(tmp_path):
    eng, c = client(tmp_path)
    r = c.post("/config", headers=H, json={"calibration": {"sensitivity": 2.2, "inconnu": 1}, "pirate": True})
    assert r.status_code == 200
    saved = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
    assert saved["calibration"]["sensitivity"] == 2.2
    assert "inconnu" not in saved["calibration"] and "pirate" not in saved
    assert eng.control.cal.sensitivity == 2.2
    assert Config(tmp_path / "config.json").calibration().sensitivity == 2.2  # rechargé au redémarrage


def test_corrupted_config_falls_back_to_defaults(tmp_path):
    (tmp_path / "config.json").write_text("{ pas du json", encoding="utf-8")
    assert Config(tmp_path / "config.json").calibration().sensitivity == 1.0


def test_websocket_requires_token(tmp_path):
    _, c = client(tmp_path)
    with c.websocket_connect("/ws?token=jeton-test") as ws:
        assert "control" in json.loads(ws.receive_text())
    try:
        with c.websocket_connect("/ws?token=faux") as ws:
            ws.receive_text()
        raise AssertionError("connexion acceptée sans jeton valide")
    except AssertionError:
        raise
    except Exception:
        pass
