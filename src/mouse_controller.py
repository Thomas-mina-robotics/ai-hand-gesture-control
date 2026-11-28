"""Map normalized hand coordinates to the primary monitor using PyAutoGUI."""

from src.smoothing import PointerSmoother
from src.utils import clamp


class MouseController:
    def __init__(self, settings, backend=None):
        if backend is None:
            import pyautogui as backend

            backend.FAILSAFE = True
            backend.PAUSE = 0.015
        self.backend = backend
        self.margin = settings.pointer_margin
        self.smoother = PointerSmoother(settings.pointer_alpha)

    def reset(self):
        self.smoother.reset()

    def move(self, point):
        width, height = self.backend.size()
        span = 1 - 2 * self.margin
        x, y = (clamp((coordinate - self.margin) / span) for coordinate in point)
        pad = min(8, width // 4, height // 4)
        target = (pad + x * (width - 1 - 2 * pad), pad + y * (height - 1 - 2 * pad))
        if self.smoother.position is None:
            self.smoother.reset(tuple(self.backend.position()))
        self.backend.moveTo(*self.smoother.update(target))

    def click(self):
        self.backend.click(button="left")

    def scroll(self, steps):
        if steps:
            self.backend.scroll(steps)
