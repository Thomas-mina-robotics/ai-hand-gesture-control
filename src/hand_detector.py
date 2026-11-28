"""Local MediaPipe hand detection and preview drawing."""

from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen
from zipfile import is_zipfile
import shutil

from src.utils import ROOT

MODEL_URL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
DEFAULT_MODEL = ROOT / ".models" / "hand_landmarker.task"
CHAINS = ((0, 1, 2, 3, 4), (0, 5, 6, 7, 8), (5, 9, 10, 11, 12),
          (9, 13, 14, 15, 16), (13, 17, 18, 19, 20), (0, 17))


def resolve_model(path=None):
    if path is not None:
        chosen = Path(path).expanduser()
        if not chosen.is_file():
            raise FileNotFoundError(f"Model file not found: {chosen}")
        return chosen
    if DEFAULT_MODEL.is_file() and is_zipfile(DEFAULT_MODEL):
        return DEFAULT_MODEL
    DEFAULT_MODEL.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=DEFAULT_MODEL.parent, suffix=".download", delete=False) as temporary:
        downloaded = Path(temporary.name)
    try:
        with urlopen(MODEL_URL, timeout=20) as response, downloaded.open("wb") as target:
            shutil.copyfileobj(response, target)
        if not is_zipfile(downloaded):
            raise RuntimeError("MediaPipe model download was incomplete or invalid.")
        downloaded.replace(DEFAULT_MODEL)
    finally:
        downloaded.unlink(missing_ok=True)
    return DEFAULT_MODEL


class HandDetector:
    def __init__(self, settings, model_path=None):
        import cv2
        import mediapipe as mp

        self.cv2 = cv2
        self.mp = mp
        self.max_width = settings.detection_width
        vision = mp.tasks.vision
        options = vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(resolve_model(model_path))),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=1,
            min_hand_detection_confidence=settings.presence_confidence,
            min_hand_presence_confidence=settings.presence_confidence,
            min_tracking_confidence=0.5,
        )
        self.landmarker = vision.HandLandmarker.create_from_options(options)
        self.last_ms = -1

    def __enter__(self):
        return self

    def __exit__(self, kind, value, traceback):
        self.landmarker.close()

    def detect(self, frame, now):
        import numpy as np

        height, width = frame.shape[:2]
        if width > self.max_width:
            reduced_height = max(1, round(height * self.max_width / width))
            frame = self.cv2.resize(frame, (self.max_width, reduced_height), interpolation=self.cv2.INTER_AREA)
        rgb = self.cv2.cvtColor(frame, self.cv2.COLOR_BGR2RGB)
        timestamp = max(self.last_ms + 1, round(now * 1000))
        self.last_ms = timestamp
        image = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        result = self.landmarker.detect_for_video(image, timestamp)
        if not result.hand_landmarks:
            return ()
        return tuple((point.x, point.y) for point in result.hand_landmarks[0])


def draw_hand(frame, points, margin):
    import cv2

    height, width = frame.shape[:2]
    outline_a = (round(width * margin), round(height * margin))
    outline_b = (width - 1 - outline_a[0], height - 1 - outline_a[1])
    cv2.rectangle(frame, outline_a, outline_b, (103, 115, 124), 1)
    if not points:
        return
    pixels = [(round(x * width), round(y * height)) for x, y in points]
    for chain in CHAINS:
        for left, right in zip(chain, chain[1:]):
            cv2.line(frame, pixels[left], pixels[right], (156, 234, 121), 2, cv2.LINE_AA)
    for index, center in enumerate(pixels):
        radius = 5 if index in (4, 8, 12) else 3
        cv2.circle(frame, center, radius, (238, 237, 217), -1, cv2.LINE_AA)
