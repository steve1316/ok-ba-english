"""Cut the icon templates out of saved game frames.

Copies each source frame from git-ignored `captures/` into `ok_templates/` as PNG and writes its boxes into the COCO file there,
dropping any source frame no longer listed. Then it exports the crops to `assets/templates/`, where ok-script's matcher reads them. Re-running rebuilds the same files.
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
FRAMES = ROOT / "captures"
SOURCE = ROOT / "ok_templates"
TARGET = ROOT / "assets" / "templates"


class Feature(NamedTuple):
    """One template and where to cut it from."""

    # Template name that tasks pass to `find_one`.
    name: str
    # Frame under `FRAMES` that the box is measured on, such as `framework/pc/notice`.
    frame: str
    # Pixel box `[x, y, w, h]` on that frame, 2137x1202 for `pc/` and 1920x1080 for `android/`.
    box: list[int]


FEATURES = [
    # White X of the Notice web view, cut tight because the page behind it changes.
    Feature("notice_close", "framework/pc/notice", [1856, 177, 34, 26]),
    # The Android Notice's X, a thick cross on a dark circle further up and right.
    Feature("notice_close_android", "framework/android/notice", [1837, 48, 34, 32]),
    # Envelope in the lobby top bar.
    Feature("lobby_mail", "framework/pc/lobby", [1900, 40, 56, 42]),
    # Arrows on the hidden lobby's restore button, cut inside its white card because the lobby art shows around it.
    Feature("lobby_restore", "framework/pc/lobby_idle", [2020, 34, 60, 46]),
    # Keystone Pieces' rocks on a Crafting materials tile, cut inside the tile art without the "x532" count.
    Feature("keystone_piece", "crafting/pc/w17", [1222, 288, 92, 70]),
    # The same rocks on Android, whose bolder count sits lower in the tile.
    Feature("keystone_piece_android", "crafting/android/c05_step1_materials", [1312, 262, 96, 62]),
    # The red minus a filled materials tile shows at its top right, cut inside its white circle.
    Feature("craft_minus", "crafting/pc/w09", [1341, 257, 40, 28]),
]

if __name__ == "__main__":
    store = CocoTemplateStore(str(SOURCE))
    by_frame = defaultdict(list)
    for feature in FEATURES:
        by_frame[feature.frame].append({"category": feature.name, "bbox": feature.box})
    wanted = {f"{frame.replace('/', '_')}.png" for frame in by_frame}
    for stale in [item["path"].name for item in store.list_images() if item["path"].name not in wanted]:
        store.delete_image(stale)
    for frame, annotations in by_frame.items():
        image = cv2.imread(str(FRAMES / f"{frame}.jpg"))
        if image is None:
            sys.exit(f"missing frame {FRAMES / f'{frame}.jpg'}")
        source = f"{frame.replace('/', '_')}.png"
        cv2.imwrite(str(SOURCE / source), image)
        store.replace_annotations(source, annotations)
    generate_templates(coco_json=str(store.coco_path), target_folder=str(TARGET), image_folder=str(SOURCE))
    print(f"exported {len(FEATURES)} templates to {TARGET}")
    sys.exit(0)
