"""Capture the Steam client's window to a PNG, so screens can be read without running the bot.

It raises the window and grabs the desktop region it covers, so the window must be unobscured. Captures go to
`captures/`, never `screenshots/`, which the framework wipes. Run `python scripts/capture_window.py <name>` to write
`captures/<name>.png`, or add `--watch` to keep grabbing distinct screens while the game is frontmost.
"""

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import win32con
import win32gui
from PIL import Image
from PIL import ImageGrab

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "captures"
WINDOW_TITLE = "Blue Archive"
# Seconds to let the window finish drawing after it is raised.
SETTLE_SECONDS = 0.6
# Share of changed pixels below which two frames count as the same screen. An idle animated menu moves a few percent.
SAME_SCREEN_RATIO = 0.02
# Grey level difference for one thumbnail pixel to count as changed.
PIXEL_CHANGE = 24
# Size frames are shrunk to before comparing.
THUMBNAIL = (160, 90)


def find_window(title: str) -> int:
    """Locate the game window by its exact title.

    Args:
        title: The window title from `--title`.

    Returns:
        The window handle.

    Raises:
        SystemExit: No window with that title is open.
    """
    hwnd = win32gui.FindWindow(None, title)
    if not hwnd:
        raise SystemExit(f"no window titled '{title}' is open, is the game running?")
    return hwnd


def bring_to_front(hwnd: int):
    """Raise the window and wait for it to finish drawing. A refused raise is left for the caller to detect.

    Args:
        hwnd: The window handle from `find_window`.
    """
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    try:
        win32gui.SetForegroundWindow(hwnd)
    except Exception:
        pass
    time.sleep(SETTLE_SECONDS)


def capture(hwnd: int) -> Image.Image:
    """Grab the screen region covered by one window's client area.

    Args:
        hwnd: The window handle from `find_window`.

    Returns:
        The window's client area.
    """
    _, _, width, height = win32gui.GetClientRect(hwnd)
    origin_x, origin_y = win32gui.ClientToScreen(hwnd, (0, 0))
    return ImageGrab.grab(bbox=(origin_x, origin_y, origin_x + width, origin_y + height), all_screens=True)


def fingerprint(image: Image.Image) -> np.ndarray:
    """Shrink an image to a small greyscale array for comparing one frame against the next.

    Args:
        image: A frame from `capture`.

    Returns:
        The downscaled greyscale image as floats.
    """
    return np.asarray(image.convert("L").resize(THUMBNAIL), dtype=float)


def looks_the_same(previous: np.ndarray | None, current: np.ndarray, ratio: float) -> bool:
    """Report whether two frames show the same screen.

    Args:
        previous: Fingerprint of the earlier frame, or None for the first grab.
        current: Fingerprint of the frame just grabbed.
        ratio: Share of changed pixels below which the frames match, from `--threshold`.

    Returns:
        True when the two are close enough to be the same screen.
    """
    if previous is None:
        return False
    return float(np.mean(np.abs(previous - current) > PIXEL_CHANGE)) < ratio


def watch(hwnd: int, name: str, interval: float, ratio: float) -> int:
    """Grab distinct screens for as long as the game stays in front, until Ctrl-C.

    Args:
        hwnd: The window handle from `find_window`.
        name: Basename prefix for the written PNGs, from the command line.
        interval: Seconds between grabs, from `--interval`.
        ratio: Same-screen threshold, from `--threshold`.

    Returns:
        The number of images written.
    """
    OUT_DIR.mkdir(exist_ok=True)
    previous = None
    written = 0
    print("watching, play normally - press Ctrl-C to stop")
    try:
        while True:
            if win32gui.GetForegroundWindow() == hwnd:
                image = capture(hwnd)
                current = fingerprint(image)
                if not looks_the_same(previous, current, ratio):
                    out_path = OUT_DIR / f"{name}_{written:03d}.png"
                    image.save(out_path)
                    written += 1
                    print(out_path)
                previous = current
            time.sleep(interval)
    except KeyboardInterrupt:
        pass
    return written


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("name", help="basename for the PNG written into captures/")
    parser.add_argument("--title", default=WINDOW_TITLE, help="window title to capture")
    parser.add_argument("--watch", action="store_true", help="keep capturing distinct screens while you play")
    parser.add_argument("--interval", type=float, default=2.0, help="seconds between grabs in watch mode")
    parser.add_argument("--threshold", type=float, default=SAME_SCREEN_RATIO, help="share of pixels that must change to count as a new screen")
    args = parser.parse_args()

    hwnd = find_window(args.title)
    if args.watch:
        print(f"wrote {watch(hwnd, args.name, args.interval, args.threshold)} images")
        sys.exit(0)

    bring_to_front(hwnd)
    if win32gui.GetForegroundWindow() != hwnd:
        print(f"could not raise '{args.title}', click it once and run this again", file=sys.stderr)
        sys.exit(1)

    image = capture(hwnd)
    OUT_DIR.mkdir(exist_ok=True)
    out_path = OUT_DIR / f"{args.name}.png"
    image.save(out_path)
    print(f"{out_path}  {image.width}x{image.height}")
    sys.exit(0)
