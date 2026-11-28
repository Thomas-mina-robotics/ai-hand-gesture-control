# Preview a recorded gesture demo

Record a short clip with one visible hand. Show an open palm, point and move one finger, pinch and release once, raise two fingers while moving vertically, hold thumbs up, then close your fist and reopen your palm.

From the project root, launch the dashboard with the clip:

```sh
python main.py --demo path/to/gestures.mp4
```

Select **Play demo**. The preview shows detected landmarks, the current gesture, mode, and FPS. Demo playback disables system input and Windows volume control.
