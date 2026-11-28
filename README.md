# AI Hand Gesture Control

A local Python desktop app that tracks one hand with MediaPipe and turns its gestures into pointer, scrolling, and Windows volume commands. OpenCV captures the camera and the PySide6 dashboard shows landmarks, recognized gesture, mode, arming status, and FPS.

## Run from VS Code

Use 64-bit Python 3.11 or 3.12. Clone the project and create an environment:

```sh
git clone https://github.com/Thomas-mina-robotics/ai-hand-gesture-control.git
cd ai-hand-gesture-control
python -m venv .venv
```

Open the folder in VS Code. Run **Python: Select Interpreter** and select `.venv`. In a new terminal, run:

```sh
python -m pip install -r requirements.txt
python main.py
```

1. Select **Start camera** and allow camera access if your OS prompts. The first start downloads the MediaPipe Hand Landmarker model. The camera frames stay on the device.
2. Practice in the preview. When ready, check **Enable system control** and hold an open palm to activate it.
3. Select **Stop** to release the camera. Press **Esc** while the dashboard is focused to disarm, or move the physical pointer into a corner of the primary monitor to trigger the PyAutoGUI fail-safe on the next mouse command.

## Controls

| Gesture | Action |
| --- | --- |
| Index finger extended | Move the pointer. The rectangle in the preview marks the active area. |
| Thumb and index touch briefly, then separate | Left click once per pinch in Mouse mode. |
| Index and middle fingers extended | Move your hand up or down to scroll. |
| Thumbs up, held for about 0.7 seconds | Switch between Mouse and Volume modes. Lower the thumb before switching again. |
| In Volume mode, change the gap between thumb and index | Adjust system volume on Windows. Keep the other three fingers curled. |
| Fist, held for about 0.3 seconds | Pause commands. |
| Open palm, held for about 0.4 seconds | Resume after a pause. |

Tracking loss stops gesture output. After a longer interruption, show an open palm to resume. The mouse targets the primary monitor. Windows provides both mouse and Pycaw volume control. Mouse control on macOS requires Accessibility permission, and on Linux it requires an X11 session supported by PyAutoGUI.

On Debian or Ubuntu, install the system `libgles2` package if MediaPipe reports a missing `libGLESv2.so.2` shared library.

## Configuration and demo

```sh
python main.py --camera 1
python main.py --model path/to/hand_landmarker.task
python main.py --demo path/to/gestures.mp4
```

Edit `configs/default.json` to adjust camera resolution, detection width, pointer smoothing, and gesture thresholds. To reduce CPU load, try lowering `detection_width` to 480. `--demo` plays a recorded video in preview mode with system control disabled. See [demo instructions](demo/README.md).

## Tests

```sh
python -m pytest -q
```

The tests exercise timing, gesture transitions, pointer bounds, click debouncing, scrolling, and volume mapping with deterministic inputs and simulated OS controllers. See [MediaPipe Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker) for the model and [PyAutoGUI’s documentation](https://pyautogui.readthedocs.io/) for platform support.

The project source uses the [MIT License](LICENSE). The MediaPipe model is downloaded separately from Google.
