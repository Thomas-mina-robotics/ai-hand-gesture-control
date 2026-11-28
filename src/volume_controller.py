"""Control the Windows default audio output endpoint."""

import sys

from src.utils import clamp


class VolumeController:
    def __init__(self, endpoint=None):
        if endpoint is None:
            if sys.platform != "win32":
                raise OSError("System volume control is available on Windows.")
            from pycaw.pycaw import AudioUtilities

            endpoint = AudioUtilities.GetSpeakers().EndpointVolume
        self.endpoint = endpoint
        self.last_level = None

    def reset(self):
        self.last_level = None

    def set_level(self, level):
        level = round(clamp(level), 2)
        if self.last_level is None or abs(level - self.last_level) >= 0.019:
            self.endpoint.SetMasterVolumeLevelScalar(level, None)
            self.last_level = level
