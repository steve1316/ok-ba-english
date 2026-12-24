"""The shared base for tests that run a task on saved game frames.

Wraps ok-script's `TaskTestCase` with the app config, English OCR, frame loading from git-ignored `captures/`, and a recorder for
the clicks and keys a task sends. `run_tests.ps1` gives each module its own process, so one subclass per module is enough.
"""

import copy
import hashlib
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np
from onnxocr.onnx_paddleocr import ONNXPaddleOcr

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ok.test as ok_test
from ok.test.TaskTestCase import TaskTestCase
from ok.ui.qt.common.config import Language

from src.config import config

CAPTURES = Path(__file__).resolve().parent.parent / "captures"
# Folder under `captures/` that a bare frame name, such as `lobby`, is read from.
SHARED_FRAMES = "framework/pc"
# Folder under `captures/` with the same shared screens on the Android client, in 1920x1080 frames.
ANDROID_FRAMES = "framework/android"
# The smallest window `supported_resolution` allows, where OCR reads an upscaled crop.
SMALL = (1280, 720)
# Where the Notice's X template matches on each client, in frame fractions. The Android X sits far from the Steam one.
NOTICE_X = (0.876, 0.158)
ANDROID_NOTICE_X = (0.966, 0.059)
# Where OCR reads "Skip" on the captured Sweep Complete frames, which Bounty's and Mission's sweep tests share.
SKIP = (0.498, 0.708)
# Seconds to wait for ok-script's background OCR load before the first test reads text.
OCR_INIT_TIMEOUT = 60
# Seconds `wait_any` holds a new page in tests. Zero, so a wait costs no time. The settle test puts the real hold back.
TEST_SETTLE = 0.0
# OCR engine results by crop, kept for the whole module. Tests repeat the same saved frames, and OCR answers the same for the same pixels.
OCR_RESULTS: dict[tuple, list] = {}
# The engine's own `ocr`, which `cached_ocr` calls on a crop it has not seen.
ENGINE_OCR = ONNXPaddleOcr.ocr


def load_frame(name: str, size: tuple[int, int] | None = None) -> np.ndarray:
    """Read a saved frame from `captures/`, which is git-ignored, so a machine without the frame skips the test.

    Args:
        name: A bare stem such as `lobby` for the shared frames in `SHARED_FRAMES`, or a path under `captures/`.
        size: Optional `(width, height)` to resize to, for checking that probes hold at another resolution.

    Returns:
        The BGR frame.

    Raises:
        unittest.SkipTest: The frame is not on this machine.
    """
    folder = "" if "/" in name else f"{SHARED_FRAMES}/"
    path = CAPTURES / f"{folder}{name}.jpg"
    frame = cv2.imread(str(path))
    if frame is None:
        raise unittest.SkipTest(f"no saved frame {path}")
    return cv2.resize(frame, size, interpolation=cv2.INTER_AREA) if size else frame


def frames(folder: str, *names: str) -> list[str]:
    """Name frames in one `captures/` folder by their stems.

    Args:
        folder: The folder under `captures/`, such as the test module's `FRAMES`.
        names: Stems in that folder, such as "05_max".

    Returns:
        The `captures/` paths `load_frame` takes.
    """
    return [f"{folder}/{name}" for name in names]


def blank(name: str, *boxes: tuple[float, float, float, float], size: tuple[int, int] | None = None) -> np.ndarray:
    """Load a frame and paint boxes a flat colour, so OCR and colour checks read nothing there.

    Args:
        name: A frame stem or `captures/` path, as `load_frame` takes it.
        boxes: `(x, y, to_x, to_y)` boxes in frame fractions, such as `PRICE_BOX`.
        size: Optional `(width, height)` to resize to, as `load_frame` takes it.

    Returns:
        The frame with each box painted over in its median colour.
    """
    frame = load_frame(name, size)
    height, width = frame.shape[:2]
    for box in boxes:
        x, y, to_x, to_y = int(box[0] * width), int(box[1] * height), int(box[2] * width), int(box[3] * height)
        frame[y:to_y, x:to_x] = np.median(frame[y:to_y, x:to_x].reshape(-1, 3), axis=0)
    return frame


def cached_ocr(engine: ONNXPaddleOcr, img: np.ndarray) -> list:
    """Read a crop through the OCR engine once, then answer the same pixels from `OCR_RESULTS`.

    Args:
        engine: The OCR engine ok-script made the call on.
        img: The cropped, possibly upscaled, image ok-script hands the engine.

    Returns:
        A copy of the engine's result, since ok-script turns it into boxes that callers then move.
    """
    key = (hashlib.blake2b(img.tobytes(), digest_size=16).digest(), img.shape)
    if key not in OCR_RESULTS:
        OCR_RESULTS[key] = ENGINE_OCR(engine, img)
    return copy.deepcopy(OCR_RESULTS[key])


class BATestCase(TaskTestCase):
    """Run one task class against saved frames with no game attached."""

    config = copy.deepcopy(config)
    lang = Language.ENGLISH

    @classmethod
    def setUpClass(cls):
        """Start ok-script on the image capture method, with task config in a temp folder and OCR answers cached by crop, and wait for OCR to load."""
        # Removed after `tearDownClass`, once ok-script has shut down. A file still held open must not fail the tests.
        folder = tempfile.TemporaryDirectory(prefix="ok-ba-tests-", ignore_cleanup_errors=True)
        cls.addClassCleanup(folder.cleanup)
        cls.config["config_folder"] = folder.name
        ocr = mock.patch.object(ONNXPaddleOcr, "ocr", cached_ocr)
        ocr.start()
        cls.addClassCleanup(ocr.stop)
        super().setUpClass()
        thread = getattr(ok_test.ok.task_executor, "_ocr_init_thread", None)
        if thread is not None:
            thread.join(timeout=OCR_INIT_TIMEOUT)

    def setUp(self):
        """Start each test like a fresh run, with waits not holding a new page. The task object is shared, so the last test's state is cleared."""
        super().setUp()
        self.task.lobby_seen = False
        settle = mock.patch("src.tasks.BaseBATask.SETTLE", TEST_SETTLE)
        settle.start()
        self.addCleanup(settle.stop)

    def show(self, *frames: str | np.ndarray):
        """Queue frames in order, one per capture, and make the first one current. The last one repeats.

        ok-script's own `set_images` reverses the list and drops the first frame, so it cannot play a sequence.

        Args:
            *frames: Frame names for `load_frame`, or frames it already loaded.
        """
        queue = [load_frame(f) if isinstance(f, str) else f for f in frames]
        ok_test.ok.device_manager.capture_method.do_get_frame = lambda: queue.pop(0) if len(queue) > 1 else queue[0]
        self.task.next_frame()

    def show_timed(self, *frames: tuple[str | np.ndarray, float]):
        """Play frames on a clock instead of one per capture, for code that times how long a screen holds. The last one repeats.

        Args:
            *frames: `(stem or frame, seconds)` pairs, each shown for its seconds from the first capture on.
        """
        loaded = [(load_frame(frame) if isinstance(frame, str) else frame, seconds) for frame, seconds in frames]
        start = None

        def serve() -> np.ndarray:
            """Pick the frame the clock is on, starting the clock at the first capture.

            Returns:
                The frame for the time since the first capture.
            """
            nonlocal start
            start = start or time.time()
            elapsed = time.time() - start
            for frame, seconds in loaded:
                if elapsed < seconds:
                    return frame
                elapsed -= seconds
            return loaded[-1][0]

        ok_test.ok.device_manager.capture_method.do_get_frame = serve
        self.task.next_frame()

    def show_per_input(self, sent: list, *frames: str | np.ndarray):
        """Show each next frame only once an input was sent, for a game that changes only on input. The last one repeats.

        Args:
            sent: The list from `record_inputs`, whose length picks the frame.
            *frames: Frame names for `load_frame`, or frames it already loaded. The first shows before any input.
        """
        loaded = [load_frame(frame) if isinstance(frame, str) else frame for frame in frames]
        ok_test.ok.device_manager.capture_method.do_get_frame = lambda: loaded[min(len(sent), len(loaded) - 1)]
        self.task.next_frame()

    def show_settling(self, sent: list, settle: float, *frames: str):
        """Play frames like a game that ignores input on a page still animating in. The first frame counts as long settled.

        An input moves to the next frame only once the current one has shown for `settle` seconds. Otherwise it is dropped.

        Args:
            sent: The list from `record_inputs`, whose growth counts as input at the next capture.
            settle: Seconds a frame must show before an input moves past it.
            *frames: Frame names for `load_frame`, the first shown before any input. The last one repeats.
        """
        loaded = [load_frame(name) for name in frames]
        index, shown_at, seen = 0, 0.0, 0

        def serve() -> np.ndarray:
            """Move to the next frame if an input arrived since the last capture and the current frame has settled.

            Returns:
                The current frame.
            """
            nonlocal index, shown_at, seen
            if len(sent) > seen and time.time() - shown_at >= settle and index < len(loaded) - 1:
                index, shown_at = index + 1, time.time()
            seen = len(sent)
            return loaded[index]

        ok_test.ok.device_manager.capture_method.do_get_frame = serve
        self.task.next_frame()

    def record_inputs(self) -> list:
        """Patch the task's click, key, list-scroll and wheel calls so they are recorded instead of sent.

        Returns:
            A list that fills with `(x, y)` for each click, the key name for each key press, "scroll" for each list scroll and "wheel" for each
            turn of the wheel, in order.
        """
        sent = []
        clicks = mock.patch.object(self.task, "click_relative", side_effect=lambda x, y, *_, **__: sent.append((x, y)))
        keys = mock.patch.object(self.task, "send_key", side_effect=lambda key, *_, **__: sent.append(key))
        scrolls = mock.patch.object(self.task, "scroll_list", side_effect=lambda *_: sent.append("scroll"))
        wheel = mock.patch.object(self.task, "turn_wheel", side_effect=lambda _: sent.append("wheel") or True)
        for patcher in (clicks, keys, scrolls, wheel):
            patcher.start()
            self.addCleanup(patcher.stop)
        return sent

    def assert_clicks(self, sent: list, points: list[tuple[float, float]]):
        """Check that `sent` holds exactly `points` in order, to 2 places, since a click on a matched template lands a little off a measured point.

        Args:
            sent: The list from `record_inputs`.
            points: The `(x, y)` clicks expected, in frame fractions.
        """
        self.assertEqual(len(sent), len(points), sent)
        for got, want in zip(sent, points):
            self.assertAlmostEqual(got[0], want[0], places=2)
            self.assertAlmostEqual(got[1], want[1], places=2)
