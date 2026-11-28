"""Configuration and small numerical helpers shared by the application."""

import json
import math
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def clamp(value, low=0.0, high=1.0):
    return max(low, min(high, value))


def angle(a, vertex, c):
    ab = (a[0] - vertex[0], a[1] - vertex[1])
    cb = (c[0] - vertex[0], c[1] - vertex[1])
    length = math.hypot(*ab) * math.hypot(*cb)
    if length < 1e-9:
        return 0.0
    dot = ab[0] * cb[0] + ab[1] * cb[1]
    return math.degrees(math.acos(clamp(dot / length, -1.0, 1.0)))


@dataclass(frozen=True)
class Settings:
    camera: int = 0
    camera_width: int = 640
    camera_height: int = 480
    detection_width: int = 640
    presence_confidence: float = 0.55
    pointer_margin: float = 0.12
    pointer_alpha: float = 0.32
    pinch_close: float = 0.28
    pinch_open: float = 0.42
    scroll_step: float = 0.036
    pause_hold: float = 0.32
    resume_hold: float = 0.42
    mode_hold: float = 0.70
    click_hold: float = 0.09
    hand_lost_timeout: float = 0.8
    volume_min_gap: float = 0.18
    volume_max_gap: float = 1.0

    def __post_init__(self):
        positive = (self.camera_width, self.camera_height, self.detection_width, self.scroll_step,
                    self.pause_hold, self.resume_hold, self.mode_hold, self.click_hold, self.hand_lost_timeout)
        if self.camera < 0 or not all(math.isfinite(value) and value > 0 for value in positive):
            raise ValueError("Camera number and timing/dimension settings are invalid.")
        if not 0 <= self.pointer_margin < 0.45 or not 0 < self.pointer_alpha <= 1:
            raise ValueError("Pointer margin or smoothing is invalid.")
        if not 0 < self.presence_confidence <= 1:
            raise ValueError("Presence confidence must be in (0, 1].")
        if not 0 < self.pinch_close < self.pinch_open or not 0 <= self.volume_min_gap < self.volume_max_gap:
            raise ValueError("Check the pinch and volume distance ranges.")

    @classmethod
    def load(cls, path):
        with Path(path).open(encoding="utf-8") as source:
            return cls(**json.load(source))
