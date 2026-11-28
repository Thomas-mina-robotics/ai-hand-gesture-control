"""Desktop camera preview, arming controls, and guarded command dispatch."""

import math
import sys
from dataclasses import dataclass
from time import monotonic

from PySide6.QtCore import Qt, QThread, QTimer
from PySide6.QtGui import QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QApplication, QCheckBox, QFrame, QHBoxLayout, QLabel,
                               QMainWindow, QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from src.gesture_recognizer import GestureRecognizer, HandPose
from src.hand_detector import HandDetector, draw_hand
from src.mouse_controller import MouseController
from src.volume_controller import VolumeController


@dataclass(frozen=True)
class Sample:
    frame: object
    pose: HandPose | None
    timestamp: float
    fps: float


class CaptureWorker(QThread):
    def __init__(self, settings, model, demo, parent):
        super().__init__(parent)
        self.settings = settings
        self.model = model
        self.demo = demo
        self.latest = None
        self.error = None

    def run(self):
        capture = None
        try:
            import cv2

            source = self.settings.camera if self.demo is None else str(self.demo)
            capture = cv2.VideoCapture(source)
            if not capture.isOpened():
                raise OSError(f"Could not open {'camera' if self.demo is None else 'demo'}: {source}")
            if self.demo is None:
                capture.set(cv2.CAP_PROP_FRAME_WIDTH, self.settings.camera_width)
                capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self.settings.camera_height)
                capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            source_fps = capture.get(cv2.CAP_PROP_FPS)
            period = 1 / source_fps if math.isfinite(source_fps) and source_fps > 0 else 1 / 30
            if self.isInterruptionRequested():
                return
            with HandDetector(self.settings, self.model) as detector:
                fps = 0.0
                previous = None
                while not self.isInterruptionRequested():
                    started = monotonic()
                    ok, frame = capture.read()
                    if not ok:
                        if self.demo is None or previous is None:
                            raise OSError("Could not read a frame from the selected source.")
                        break
                    frame = cv2.flip(frame, 1)
                    now = monotonic()
                    points = detector.detect(frame, now)
                    height, width = frame.shape[:2]
                    pose = HandPose.from_landmarks(points, width, height)
                    draw_hand(frame, points, self.settings.pointer_margin)
                    passed = monotonic()
                    if previous is not None:
                        rate = 1 / max(passed - previous, 1e-6)
                        fps = rate if not fps else 0.8 * fps + 0.2 * rate
                    previous = passed
                    self.latest = Sample(frame, pose, now, fps)
                    if self.demo is not None:
                        remaining = max(0, period - (passed - started))
                        while remaining > 0 and not self.isInterruptionRequested():
                            pause = min(0.025, remaining)
                            self.msleep(max(1, round(pause * 1000)))
                            remaining -= pause
        except Exception as error:
            self.error = str(error) or type(error).__name__
        finally:
            if capture is not None:
                capture.release()


class Preview(QLabel):
    def __init__(self):
        super().__init__("Start the camera to preview your hand.")
        self.setObjectName("preview")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(320, 250)
        self.image = None

    def reset(self, message):
        self.image = None
        self.setText(message)

    def show_frame(self, frame):
        height, width = frame.shape[:2]
        self.image = QImage(frame.data, width, height, frame.strides[0], QImage.Format.Format_BGR888).copy()
        self.scale_frame()

    def scale_frame(self):
        if self.image is not None:
            scaled = self.image.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.setPixmap(QPixmap.fromImage(scaled))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.scale_frame()


class Dashboard(QMainWindow):
    def __init__(self, settings, model=None, demo=None):
        super().__init__()
        self.settings, self.model, self.demo = settings, model, demo
        self.worker = self.rendered = self.mouse = self.volume = None
        self.volume_error = None
        self.moving = self.closing = False
        self.gestures = GestureRecognizer(settings)
        self.setWindowTitle("AI Hand Gesture Control")
        self.resize(1040, 650)

        self.preview = Preview()
        self.status = QLabel("Camera off")
        self.status.setObjectName("status")
        self.readout = QLabel("Mouse | No hand | — FPS")
        self.note = QLabel("System control is disabled until you enable it.")
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setWordWrap(True)
        self.enable = QCheckBox("Enable system control")
        self.enable.setEnabled(False)
        self.enable.toggled.connect(self.arm)
        self.start = QPushButton("Play demo" if demo is not None else "Start camera")
        self.start.setObjectName("primary")
        self.start.clicked.connect(self.start_capture)
        self.stop = QPushButton("Stop")
        self.stop.setEnabled(False)
        self.stop.clicked.connect(self.stop_capture)
        self.escape = QShortcut(QKeySequence("Esc"), self)
        self.escape.activated.connect(self.disarm)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)

        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(22, 18, 22, 18)
        title = QLabel("AI Hand Gesture Control")
        title.setObjectName("title")
        outer.addWidget(title)
        columns = QHBoxLayout()
        columns.setSpacing(14)
        outer.addLayout(columns, 1)
        viewer = QVBoxLayout()
        viewer.addWidget(self.preview, 1)
        viewer.addWidget(self.readout)
        columns.addLayout(viewer, 1)
        side = QFrame()
        side.setObjectName("side")
        side.setFixedWidth(285)
        panel = QVBoxLayout(side)
        panel.addWidget(self.status)
        panel.addWidget(self.start)
        panel.addWidget(self.stop)
        panel.addWidget(self.enable)
        panel.addSpacing(10)
        for heading, detail in (
            ("Move", "Point with the index finger."),
            ("Left click", "Touch thumb to index, then release."),
            ("Scroll", "Raise index and middle fingers and move up or down."),
            ("Volume mode", "Hold thumbs up to switch modes. Change the thumb–index gap."),
            ("Pause / resume", "Hold a fist to pause. Open your palm to resume."),
        ):
            label = QLabel(heading)
            label.setObjectName("label")
            panel.addWidget(label)
            description = QLabel(detail)
            description.setWordWrap(True)
            panel.addWidget(description)
        panel.addStretch()
        columns.addWidget(side)
        outer.addWidget(self.note)
        self.setStyleSheet("""
            QMainWindow { background: #111b22; }
            QWidget { color: #e4eef2; font-size: 13px; }
            #title { font-size: 25px; font-weight: 700; }
            #status, #label { color: #9fe8d1; font-weight: 700; }
            #preview { background: #090f14; border: 1px solid #314652; border-radius: 8px; }
            #side { background: #182731; border: 1px solid #314652; border-radius: 8px; }
            QPushButton { background: #293e4a; border: 1px solid #425967; border-radius: 6px; padding: 7px; }
            QPushButton#primary { background: #a9ebd6; color: #10291f; font-weight: 700; }
            QPushButton:disabled, QPushButton#primary:disabled { background: #202b33; color: #879ba6; }
        """)

    def start_capture(self):
        if self.worker is not None:
            return
        self.rendered = None
        self.gestures = GestureRecognizer(self.settings)
        self.preview.reset("Opening camera and loading the hand model…" if self.demo is None else "Opening demo…")
        self.status.setText("Loading")
        self.note.setText("First launch may download the MediaPipe model.")
        self.start.setEnabled(False)
        self.stop.setEnabled(True)
        self.worker = CaptureWorker(self.settings, self.model, self.demo, self)
        self.worker.finished.connect(self.finish)
        self.worker.start()
        self.timer.start(25)

    def stop_capture(self):
        if self.worker is not None:
            self.disarm()
            self.enable.setEnabled(False)
            self.stop.setEnabled(False)
            self.worker.requestInterruption()
            self.status.setText("Stopping…")

    def arm(self, enabled):
        self.gestures = GestureRecognizer(self.settings)
        self.mouse = self.volume = None
        self.volume_error = None
        self.moving = False
        if enabled and self.demo is None:
            try:
                self.mouse = MouseController(self.settings)
            except Exception as error:
                self.enable.setChecked(False)
                self.note.setText(f"Mouse control unavailable: {error}")
                return
            self.note.setText("Hold an open palm to arm. Esc in this window or a screen corner stops control.")
        elif not enabled:
            self.note.setText("Preview only. System control is disabled.")

    def disarm(self):
        self.gestures.pause()
        self.enable.setChecked(False)

    def dispatch(self, output):
        if self.mouse is None:
            return
        action, value = output.action, output.value
        if self.moving and action != "move":
            self.mouse.reset()
        self.moving = action == "move"
        if action == "volume":
            if sys.platform != "win32" or self.volume_error:
                return
            try:
                if self.volume is None:
                    self.volume = VolumeController()
                self.volume.set_level(value)
            except Exception as error:
                self.volume_error = str(error) or type(error).__name__
                self.note.setText(f"Windows audio control unavailable: {self.volume_error}")
            return
        try:
            if action == "move":
                self.mouse.move(value)
            elif action == "click":
                self.mouse.click()
            elif action == "scroll":
                self.mouse.scroll(value)
        except Exception as error:
            self.disarm()
            self.note.setText(f"System control stopped: {str(error) or type(error).__name__}")

    def poll(self):
        if self.worker is None:
            return
        sample = self.worker.latest
        if sample is None or sample is self.rendered:
            if self.rendered is not None and monotonic() - self.rendered.timestamp > self.settings.hand_lost_timeout:
                self.gestures.pause()
                if self.enable.isChecked() and self.stop.isEnabled():
                    self.status.setText("Paused · tracking interrupted")
            return
        first = self.rendered is None
        self.rendered = sample
        self.preview.show_frame(sample.frame)
        if first and self.stop.isEnabled():
            self.enable.setEnabled(self.demo is None)
            self.note.setText("Demo playback · preview only." if self.demo is not None else "Preview only. Enable system control when ready.")
        if not self.stop.isEnabled():
            return
        valid = monotonic() - sample.timestamp <= self.settings.hand_lost_timeout
        output = self.gestures.step(sample.pose if valid else None, sample.timestamp)
        state = "Preview only" if not self.enable.isChecked() else ("Paused · open palm to resume" if output.paused else "Control active")
        self.status.setText(state)
        volume = ""
        if output.mode == "Volume":
            if output.action == "volume":
                volume = f" | {output.value:.0%}"
            if sys.platform != "win32":
                volume += " | Windows output only"
        self.readout.setText(f"{output.mode} | {output.gesture} | {sample.fps:.1f} FPS{volume}")
        if valid:
            self.dispatch(output)

    def finish(self):
        self.timer.stop()
        self.disarm()
        worker = self.worker
        self.worker = None
        self.status.setText("Camera off" if self.demo is None else "Demo finished")
        self.stop.setEnabled(False)
        self.start.setEnabled(True)
        self.enable.setEnabled(False)
        if worker.error:
            self.note.setText(f"Error: {worker.error}")
        elif self.rendered is None and worker.latest is not None:
            self.preview.show_frame(worker.latest.frame)
        worker.deleteLater()
        if self.closing:
            self.close()

    def closeEvent(self, event):
        if self.worker is not None:
            self.closing = True
            self.stop_capture()
            event.ignore()
        else:
            event.accept()


def launch(settings, model=None, demo=None):
    app = QApplication([])
    window = Dashboard(settings, model, demo)
    window.show()
    return app.exec()
