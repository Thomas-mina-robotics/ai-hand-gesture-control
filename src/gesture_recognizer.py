"""Hand geometry and a time-based gesture state machine with no OS side effects."""

import math
from dataclasses import dataclass

from src.utils import Settings, angle, clamp

FINGERS = ((5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16), (17, 18, 19, 20))


@dataclass(frozen=True)
class HandPose:
    fingers: tuple[bool, bool, bool, bool]
    index_tip: tuple[float, float]
    palm_y: float
    pinch_gap: float
    index_reach: float
    thumb_up: bool = False

    @classmethod
    def from_landmarks(cls, points, width, height):
        if len(points) != 21 or min(width, height) <= 0:
            return None
        aspect = width / height
        pixel_points = [(float(x) * aspect, float(y)) for x, y in points]
        if not all(math.isfinite(x) and math.isfinite(y) for x, y in pixel_points):
            return None
        wrist = pixel_points[0]
        palm = math.dist(wrist, pixel_points[9])
        if palm < 0.025:
            return None
        extended = []
        for indices in FINGERS:
            base, middle, distal, tip = (pixel_points[index] for index in indices)
            extended.append(angle(base, middle, distal) > 150 and angle(middle, distal, tip) > 145
                            and math.dist(tip, wrist) > math.dist(middle, wrist))
        thumb_base, thumb_joint, thumb_tip = (pixel_points[index] for index in (2, 3, 4))
        thumb_up = (angle(thumb_base, thumb_joint, thumb_tip) > 145
                    and thumb_joint[1] - thumb_tip[1] > 0.18 * palm
                    and thumb_base[1] - thumb_tip[1] > 0.45 * palm)
        return cls(tuple(extended), tuple(map(float, points[8])), float(points[9][1]),
                   math.dist(thumb_tip, pixel_points[8]) / palm,
                   math.dist(pixel_points[5], pixel_points[8]) / palm, thumb_up)


@dataclass(frozen=True)
class Output:
    gesture: str
    mode: str
    paused: bool
    action: str | None = None
    value: tuple[float, float] | int | float | None = None


class GestureRecognizer:
    def __init__(self, settings=Settings()):
        self.settings = settings
        self.mode = "Mouse"
        self.paused = True
        self._gesture = "No hand"
        self._since = 0.0
        self._last_hand = None
        self._scroll_anchor = None
        self._clicked = True
        self._thumb_toggled = False
        self._last_volume = -math.inf

    def pause(self):
        self.paused = True
        self._gesture = "Paused"
        self._scroll_anchor = None
        self._clicked = True

    def classify(self, pose):
        index, middle, ring, little = pose.fingers
        if all(pose.fingers):
            return "Open palm"
        if not any(pose.fingers) and pose.thumb_up:
            return "Thumbs up"
        single_finger = not (middle or ring or little)
        if single_finger and not index and pose.index_reach < 0.48:
            return "Fist"
        if self.mode == "Volume":
            return "Volume spacing" if single_finger else "Neutral"
        if index and middle and not ring and not little:
            return "Two fingers"
        close = self.settings.pinch_open if self._gesture == "Pinch" else self.settings.pinch_close
        if single_finger and pose.pinch_gap <= close:
            return "Pinch"
        return "Pointing" if index and single_finger else "Neutral"

    def step(self, pose, now):
        if pose is None:
            if self._last_hand is not None and now - self._last_hand >= self.settings.hand_lost_timeout:
                self.pause()
            self._gesture = "No hand"
            self._scroll_anchor = None
            self._clicked = True
            return Output("No hand", self.mode, self.paused)

        self._last_hand = now
        gesture = self.classify(pose)
        if gesture != self._gesture:
            self._gesture, self._since = gesture, now
        held = now - self._since
        if gesture != "Two fingers":
            self._scroll_anchor = None
        if gesture != "Thumbs up" and held >= 0.15:
            self._thumb_toggled = False
        if pose.pinch_gap >= self.settings.pinch_open:
            self._clicked = False

        if gesture == "Fist" and held >= self.settings.pause_hold and not self.paused:
            self.pause()
        elif self.paused:
            if gesture == "Open palm" and held >= self.settings.resume_hold:
                self.paused = False
                self._clicked = True
        elif gesture == "Thumbs up" and held >= self.settings.mode_hold and not self._thumb_toggled:
            self.mode = "Volume" if self.mode == "Mouse" else "Mouse"
            self._thumb_toggled = True
            self._clicked = True
        elif gesture == "Pinch" and held >= self.settings.click_hold and not self._clicked:
            self._clicked = True
            return Output(gesture, self.mode, False, "click")
        elif gesture == "Pointing" and held >= 0.06:
            return Output(gesture, self.mode, False, "move", pose.index_tip)
        elif gesture == "Two fingers":
            if self._scroll_anchor is None:
                self._scroll_anchor = pose.palm_y
            elif held >= 0.12:
                steps = math.trunc((self._scroll_anchor - pose.palm_y) / self.settings.scroll_step)
                steps = int(clamp(steps, -4, 4))
                if steps:
                    self._scroll_anchor -= steps * self.settings.scroll_step
                    return Output(gesture, self.mode, False, "scroll", steps)
        elif gesture == "Volume spacing" and held >= 0.15 and now - self._last_volume >= 0.08:
            self._last_volume = now
            minimum, maximum = self.settings.volume_min_gap, self.settings.volume_max_gap
            level = clamp((pose.pinch_gap - minimum) / (maximum - minimum))
            return Output(gesture, self.mode, False, "volume", level)
        return Output(gesture, self.mode, self.paused)
