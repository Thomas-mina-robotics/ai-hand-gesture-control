"""Launch the hand gesture dashboard."""

import argparse
from dataclasses import replace
from pathlib import Path

from src.utils import ROOT, Settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", type=int, help="Override the camera number")
    parser.add_argument("--config", type=Path, default=ROOT / "configs" / "default.json")
    parser.add_argument("--model", type=Path, help="Use a local MediaPipe hand_landmarker.task")
    parser.add_argument("--demo", type=Path, help="Preview a recorded video without system control")
    args = parser.parse_args()
    try:
        settings = Settings.load(args.config)
        if args.camera is not None:
            settings = replace(settings, camera=args.camera)
        if args.demo is not None and not args.demo.is_file():
            raise FileNotFoundError(f"Demo video not found: {args.demo}")
        from gui.dashboard import launch

        return launch(settings, args.model, args.demo)
    except (OSError, ValueError, TypeError, ImportError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
