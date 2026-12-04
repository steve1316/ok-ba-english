"""Cut the icon templates out of saved game frames.

Copies each source frame from git-ignored `captures/framework/pc/` into `ok_templates/` as PNG and writes its boxes into the COCO file
there. Then it exports the crops to `assets/templates/`, where ok-script's matcher reads them. Re-running rebuilds the same files.
Run it from the repo root as `python scripts/make_templates.py` after adding or moving a box in `FEATURES`.
"""

import sys
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple

import cv2

from ok.core.template_store import CocoTemplateStore
from ok.feature.FeatureSet import generate_templates

ROOT = Path(__file__).resolve().parent.parent
FRAMES = ROOT / "captures" / "framework" / "pc"
SOURCE = ROOT / "ok_templates"
TARGET = ROOT / "assets" / "templates"


class Feature(NamedTuple):
    """One template and where to cut it from."""

    # Template name that tasks pass to `find_one`.
    name: str
    # File stem in `FRAMES` that the box is measured on.
    frame: str
    # Pixel box `[x, y, w, h]` on that 2137x1202 frame.
    box: list[int]


FEATURES = [
    # White X of the Notice web view, cut tight because the page behind it changes.
    Feature("notice_close", "notice", [1856, 177, 34, 26]),
    # Envelope in the lobby top bar.
    Feature("lobby_mail", "lobby", [1900, 40, 56, 42]),
    # Arrows on the hidden lobby's restore button, cut inside its white card because the lobby art shows around it.
    Feature("lobby_restore", "lobby_idle", [2020, 34, 60, 46]),
]

if __name__ == "__main__":
    store = CocoTemplateStore(str(SOURCE))
    by_frame = defaultdict(list)
    for feature in FEATURES:
        by_frame[feature.frame].append({"category": feature.name, "bbox": feature.box})
    for frame, annotations in by_frame.items():
        image = cv2.imread(str(FRAMES / f"{frame}.jpg"))
        if image is None:
            sys.exit(f"missing frame {FRAMES / f'{frame}.jpg'}")
        cv2.imwrite(str(SOURCE / f"{frame}.png"), image)
        store.replace_annotations(f"{frame}.png", annotations)
    generate_templates(coco_json=str(store.coco_path), target_folder=str(TARGET), image_folder=str(SOURCE))
    print(f"exported {len(FEATURES)} templates to {TARGET}")
    sys.exit(0)
