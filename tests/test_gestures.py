"""Test gestures and controller calls without using a physical mouse or speakers."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from src.gesture_recognizer import GestureRecognizer, HandPose
from src.mouse_controller import MouseController
from src.smoothing import PointerSmoother
from src.utils import Settings
from src.volume_controller import VolumeController

PALM = HandPose((True, True, True, True), (0.5, 0.4), 0.6, 0.9, 1)
POINT = replace(PALM, fingers=(True, False, False, False), pinch_gap=0.7)
PINCH = replace(POINT, fingers=(False, False, False, False), pinch_gap=0.16, index_reach=0.65)
FIST = replace(PINCH, index_reach=0.25)
THUMB = replace(FIST, thumb_up=True)
TWO = replace(POINT, fingers=(True, True, False, False))


def armed():
    engine = GestureRecognizer()
    engine.step(PALM, 0.0)
    assert not engine.step(PALM, 0.44).paused
    engine.step(POINT, 0.46)
    return engine


def test_starts_paused_and_moves_after_open_palm():
    engine = GestureRecognizer()
    assert engine.step(POINT, 0).paused
    assert engine.step(POINT, 1).action is None
    assert engine.step(PALM, 1.1).paused
    assert engine.step(PALM, 1.3).paused
    assert not engine.step(PALM, 1.6).paused
    assert engine.step(POINT, 1.7).action is None
    moved = engine.step(POINT, 1.8)
    assert (moved.action, moved.value) == ("move", POINT.index_tip)


def test_fist_pauses_until_palm_and_lost_hand_pauses_again():
    engine = armed()
    assert not engine.step(FIST, 0.6).paused
    assert engine.step(FIST, 0.95).paused
    assert engine.step(POINT, 1.1).action is None
    engine.step(PALM, 1.2)
    assert not engine.step(PALM, 1.67).paused
    assert engine.step(None, 1.8).action is None
    assert engine.step(None, 2.51).paused
    assert engine.step(POINT, 2.6).action is None


def test_pinch_clicks_once_and_needs_release_after_tracking_loss():
    engine = armed()
    assert engine.step(PINCH, 0.6).action is None
    assert engine.step(PINCH, 0.72).action == "click"
    assert engine.step(PINCH, 0.85).action is None
    engine.step(None, 0.93)
    engine.step(PINCH, 1.0)
    assert engine.step(PINCH, 1.2).action is None
    engine.step(POINT, 1.3)
    engine.step(PINCH, 1.4)
    assert engine.step(PINCH, 1.55).action == "click"


def test_two_fingers_scrolls_up_and_down():
    engine = armed()
    assert engine.step(TWO, 0.55).action is None
    up = engine.step(replace(TWO, palm_y=0.45), 0.75)
    assert (up.action, up.value) == ("scroll", 4)
    down = engine.step(replace(TWO, palm_y=0.64), 0.9)
    assert down.action == "scroll" and down.value < 0
    assert engine.step(POINT, 1.0).action is None
    assert engine.step(TWO, 1.2).action is None


def test_thumbs_up_toggles_once_and_volume_spacing_is_absolute():
    engine = armed()
    assert engine.step(THUMB, 0.6).mode == "Mouse"
    assert engine.step(THUMB, 1.33).mode == "Volume"
    assert engine.step(THUMB, 1.5).mode == "Volume"
    midpoint = replace(POINT, pinch_gap=0.59)
    engine.step(midpoint, 1.6)
    result = engine.step(midpoint, 1.8)
    assert result.action == "volume"
    assert result.value == pytest.approx(0.5)
    assert engine.step(replace(PINCH, pinch_gap=0.1), 1.95).value == 0
    assert engine.step(replace(POINT, pinch_gap=1.5), 2.08).value == 1
    engine.step(THUMB, 2.2)
    assert engine.step(THUMB, 2.92).mode == "Mouse"


def test_landmarks_to_pose():
    points = [(0.5, 0.82)] * 21
    for first, x in ((5, 0.4), (9, 0.5), (13, 0.59), (17, 0.67)):
        for offset, y in enumerate((0.62, 0.50, 0.41, 0.33)):
            points[first + offset] = (x, y)
    pose = HandPose.from_landmarks(points, 640, 480)
    assert pose.fingers == (True,) * 4
    assert pose.index_tip == (0.4, 0.33)
    assert HandPose.from_landmarks(points[:20], 640, 480) is None


def test_smoothing_and_primary_monitor_bounds():
    events = []
    backend = SimpleNamespace(size=lambda: (1000, 800), position=lambda: (500, 400),
                              moveTo=lambda *args: events.append(args),
                              click=lambda **args: events.append(args), scroll=events.append)
    mouse = MouseController(Settings(pointer_alpha=1.0), backend)
    mouse.move((-0.3, 1.4))
    mouse.click()
    mouse.scroll(-3)
    assert events == [(8, 791), {"button": "left"}, -3]
    smoother = PointerSmoother(0.25)
    assert smoother.update((0, 0)) == (0, 0)
    assert smoother.update((40, 80)) == (10, 20)


def test_volume_controller_clamps_and_filters_small_changes():
    calls = []
    endpoint = SimpleNamespace(SetMasterVolumeLevelScalar=lambda level, context: calls.append(level))
    volume = VolumeController(endpoint)
    for level in (-2, 0.01, 0.25, 1.8):
        volume.set_level(level)
    assert calls == [0, 0.25, 1]


def test_pinch_release_boundary_does_not_retrigger_click():
    engine = armed()
    engine.step(PINCH, 0.6)
    assert engine.step(PINCH, 0.75).action == "click"
    boundary = replace(PINCH, pinch_gap=engine.settings.pinch_open)
    assert engine.step(boundary, 0.9).action is None
    assert engine.step(boundary, 1.1).action is None
    assert engine.step(PINCH, 1.2).action is None
    assert engine.step(PINCH, 1.32).action == "click"
