"""Low-pass filtering and a small dead zone for cursor movement."""

import math


class PointerSmoother:
    def __init__(self, alpha, dead_zone=2.0):
        self.alpha = alpha
        self.dead_zone = dead_zone
        self.reset()

    def reset(self, position=None):
        self.position = position

    def update(self, target):
        if self.position is None:
            self.position = target
        elif math.dist(self.position, target) >= self.dead_zone:
            x, y = self.position
            self.position = (x + self.alpha * (target[0] - x), y + self.alpha * (target[1] - y))
        return tuple(round(coordinate) for coordinate in self.position)
