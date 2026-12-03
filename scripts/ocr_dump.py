"""Dump the OCR text of a screenshot the way the running app reads it.

Point it at a capture and it prints every text box with its confidence and centre as fractions of the frame, which
is what a task's `ocr(match=...)` and `box_of_screen` take. Run `python scripts/ocr_dump.py <image> [<image> ...]`.
Add `--aggregate` to fold many captures into one list of distinct strings ordered by how often they appeared.
"""

import argparse
import sys
from collections import Counter
from pathlib import Path
from typing import NamedTuple

import cv2
from onnxocr.onnx_paddleocr import ONNXPaddleOcr

# The repo root, put on the path so `src.config` imports when this runs as a script.
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.config import config  # noqa: E402


class TextBox(NamedTuple):
    # The recognised string.
    text: str
    # Recognition confidence, 0 to 1.
    confidence: float
    # Horizontal centre as a fraction of the frame width.
    x: float
    # Vertical centre as a fraction of the frame height.
    y: float


def build_engine() -> ONNXPaddleOcr:
    """Build the OCR engine with the parameters the app runs with, read from `src.config`.

    Returns:
        A configured `ONNXPaddleOcr` instance.
    """
    return ONNXPaddleOcr(use_angle_cls=False, **config.get("ocr", {}).get("params", {}))


def run_ocr(engine: ONNXPaddleOcr, image_path: Path) -> list[TextBox]:
    """Recognise every text box in one image.

    Args:
        engine: The OCR engine from `build_engine`, reused across images.
        image_path: Path to a screenshot given on the command line.

    Returns:
        The boxes ordered top to bottom, then left to right.

    Raises:
        SystemExit: The image cannot be read.
    """
    image = cv2.imread(str(image_path))
    if image is None:
        raise SystemExit(f"could not read image: {image_path}")
    height, width = image.shape[:2]
    boxes = []
    for quad, (text, confidence) in engine.ocr(image)[0] or []:
        x = sum(point[0] for point in quad) / len(quad) / width
        y = sum(point[1] for point in quad) / len(quad) / height
        boxes.append(TextBox(text, confidence, x, y))
    return sorted(boxes, key=lambda box: (round(box.y, 2), box.x))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("images", nargs="+", type=Path, help="screenshots to read")
    parser.add_argument("--aggregate", action="store_true", help="pool every image into one list by frequency")
    parser.add_argument("--min-confidence", type=float, default=0.0, help="drop boxes below this confidence")
    args = parser.parse_args()

    # The console is cp1252 on a default Windows install.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    engine = build_engine()
    seen = Counter()
    best = {}
    for image_path in args.images:
        if not args.aggregate:
            print(f"\n=== {image_path} ===")
        for box in run_ocr(engine, image_path):
            if box.confidence < args.min_confidence:
                continue
            if args.aggregate:
                seen[box.text] += 1
                best[box.text] = max(best.get(box.text, 0.0), box.confidence)
            else:
                print(f"{box.confidence:.3f}  ({box.x:.3f}, {box.y:.3f})  {box.text}")
    for text, count in seen.most_common():
        print(f"{count:4d}x  {best[text]:.3f}  {text}")
    sys.exit(0)
