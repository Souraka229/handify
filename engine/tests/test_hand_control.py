import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from handify.control.hand_control import Calibration, HandControl, pose_of  # noqa: E402
from handify.vision.shape import ShapeTracker  # noqa: E402
from handify.security.gate import InputGate  # noqa: E402


class FakeIO:
    def __init__(self):
        self.pos = [960, 540]
        self.log = []

    def virtual_screen(self): return (0, 0, 1920, 1080)
    def position(self): return tuple(self.pos)
    def move_to(self, x, y): self.pos = [int(x), int(y)]; self.log.append(("move", int(x), int(y)))
    def button(self, b, down): self.log.append(("down" if down else "up", b))
    def click(self, b="left", n=1): self.log.append(("click", b, n))
    def scroll(self, v=0, h=0): self.log.append(("scroll", v, h))
    def hotkey(self, *k): self.log.append(("hotkey",) + k)
    def type_text(self, t): self.log.append(("type", t))


def hand(ext, dx=0.0, pinch=False):
    """Main synthétique, doigts vers le haut. ext = [index, majeur, annulaire, auriculaire]."""
    lm = np.zeros((21, 3), np.float32)
    lm[0] = (0.5, 0.9, 0)
    for f, (x, e) in enumerate(zip([0.40, 0.47, 0.54, 0.61], ext)):
        b = 5 + 4 * f
        lm[b] = (x, 0.65, 0)
        lm[b + 1:b + 4] = [(x, 0.55, 0), (x, 0.45, 0), (x, 0.35, 0)] if e else [(x, 0.58, 0), (x, 0.66, 0), (x, 0.72, 0)]
    lm[1:5] = [(0.43, 0.82, 0), (0.38, 0.74, 0), (0.33, 0.67, 0), (0.26, 0.60, 0)]
    if not any(ext):
        lm[3], lm[4] = (0.42, 0.70, 0), (0.40, 0.66, 0)
    if pinch:
        lm[4] = lm[8] + (0.005, 0.005, 0)
    lm[:, 0] += dx
    return lm


def make():
    io = FakeIO()
    g = InputGate(io)
    g.enable()
    return io, g, HandControl(g, Calibration(smoothing=0.0))


def feed(hc, frames, t0=0.0, dt=1 / 30):
    outs = []
    for i, lm in enumerate(frames):
        outs.append(hc.update(lm, t0 + i * dt))
    return outs, t0 + len(frames) * dt


OPEN = [1, 1, 1, 1]


def test_poses():
    c = Calibration()
    P = lambda lm: pose_of(ShapeTracker().update(lm), c)  # noqa: E731
    assert P(hand(OPEN)) == "palm"
    assert P(hand([1, 1, 0, 0])) == "two"
    assert P(hand([1, 1, 1, 0])) == "three"
    assert P(hand([0, 0, 0, 0])) == "fist"
    assert P(hand(OPEN, pinch=True)) == "pinch"


def test_fist_with_thumb_on_index_is_not_a_click():
    io, g, hc = make()
    fist = hand([0, 0, 0, 0]); fist[4] = fist[8] + (0.005, 0, 0)
    feed(hc, [fist] * 20)
    assert not [e for e in io.log if e[0] in ("click", "down")]


def test_disabled_gate_does_nothing():
    io = FakeIO(); g = InputGate(io); hc = HandControl(g, Calibration(smoothing=0.0))
    feed(hc, [hand(OPEN, dx=0.01 * i) for i in range(10)] + [hand(OPEN, pinch=True)] * 5 + [hand(OPEN)] * 3)
    assert io.log == []


def test_small_move_goes_far():
    io, g, hc = make()
    feed(hc, [hand([1, 0, 0, 0], dx=0.015 * i) for i in range(10)])
    assert 960 - io.pos[0] > 450  # 13,5 % d'image -> plus de 450 px


def test_click_and_native_double_click():
    io, g, hc = make()
    seq = [hand(OPEN)] * 3 + [hand(OPEN, pinch=True)] * 4 + [hand(OPEN)] * 2
    outs, t = feed(hc, seq)
    outs2, _ = feed(hc, [hand(OPEN, pinch=True)] * 4 + [hand(OPEN)] * 2, t0=t)
    clicks = [o["click"] for o in outs + outs2 if "click" in o]
    assert clicks == ["single", "double"]
    assert [e for e in io.log if e[0] == "click"] == [("click", "left", 1)] * 2  # double natif Windows


def test_cursor_frozen_while_pinching():
    io, g, hc = make()
    feed(hc, [hand(OPEN)] * 3)
    before = list(io.pos)
    feed(hc, [hand(OPEN, dx=0.01 * i, pinch=True) for i in range(5)], t0=1.0)
    assert io.pos == before


def test_hold_pinch_drags_then_drops():
    io, g, hc = make()
    _, t = feed(hc, [hand(OPEN)] * 3 + [hand(OPEN, pinch=True)] * 20)  # ~0,66 s
    feed(hc, [hand(OPEN, dx=0.01 * i, pinch=True) for i in range(5)] + [hand(OPEN)] * 3, t0=t)
    kinds = [e[0] for e in io.log if e[0] in ("down", "up", "click")]
    assert kinds == ["down", "up"]
    assert any(e[0] == "move" for e in io.log)


def test_two_fingers_scroll_vertical_three_horizontal():
    io, g, hc = make()
    up = [hand([1, 1, 0, 0]) for _ in range(4)]
    for i, lm in enumerate(up):
        lm[:, 1] -= 0.01 * i  # la main monte
    feed(hc, up + [hand([1, 1, 0, 0]) - np.array([0, 0.05, 0], np.float32)] * 1)
    assert any(e[0] == "scroll" and e[1] > 0 and e[2] == 0 for e in io.log)
    io2, g2, hc2 = make()
    feed(hc2, [hand([1, 1, 1, 0], dx=-0.012 * i) for i in range(8)])
    assert any(e[0] == "scroll" and e[2] != 0 and e[1] == 0 for e in io2.log)


def test_fist_clutch_stops_cursor():
    io, g, hc = make()
    feed(hc, [hand([1, 0, 0, 0])] * 3)
    before = list(io.pos)
    feed(hc, [hand([0, 0, 0, 0], dx=0.02 * i) for i in range(10)], t0=1.0)
    assert io.pos == before


def test_still_palm_toggles_sleep_and_blocks_everything():
    io, g, hc = make()
    outs, t = feed(hc, [hand(OPEN)] * 70)  # ~2,3 s immobile
    assert hc.state == "ASLEEP"
    n = len(io.log)
    feed(hc, [hand(OPEN, pinch=True)] * 5 + [hand(OPEN)] * 3, t0=t)
    assert len(io.log) == n  # en veille : aucun clic


def test_stop_releases_held_button():
    io, g, hc = make()
    feed(hc, [hand(OPEN)] * 3 + [hand(OPEN, pinch=True)] * 20)
    assert ("down", "left") in io.log
    g.stop("test")
    assert io.log[-1] == ("up", "left") and not g.enabled


def test_lost_hand_releases_drag_and_no_jump_on_return():
    io, g, hc = make()
    feed(hc, [hand(OPEN)] * 3 + [hand(OPEN, pinch=True)] * 20)
    hc.lost()
    assert io.log[-1] == ("up", "left")
    before = list(io.pos)
    hc.update(hand(OPEN, dx=0.3), 5.0)
    assert io.pos == before
