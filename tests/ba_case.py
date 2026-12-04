"""The shared base for tests that run a task on saved game frames.

Wraps ok-script's `TaskTestCase` with the app config, English OCR, frame loading from git-ignored `captures/`, and a recorder for
the clicks and keys a task sends. `run_tests.ps1` gives each module its own process, so one subclass per module is enough.
"""

import copy
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import ok.test as ok_test
from ok.test.TaskTestCase import TaskTestCase
from ok.ui.qt.common.config import Language

from src.config import config

CAPTURES = Path(__file__).resolve().parent.parent / "captures"
# Folder under `captures/` that a bare frame name, such as `lobby`, is read from.
SHARED_FRAMES = "framework/pc"
# Seconds to wait for ok-script's background OCR load before the first test reads text.
OCR_INIT_TIMEOUT = 60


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


class BATestCase(TaskTestCase):
    """Run one task class against saved frames with no game attached."""

    config = copy.deepcopy(config)
    lang = Language.ENGLISH

    @classmethod
    def setUpClass(cls):
        """Start ok-script on the image capture method, with task config in a temp folder, and wait for OCR to load."""
        cls.config["config_folder"] = tempfile.mkdtemp(prefix="ok-ba-tests-")
        super().setUpClass()
        thread = getattr(ok_test.ok.task_executor, "_ocr_init_thread", None)
        if thread is not None:
            thread.join(timeout=OCR_INIT_TIMEOUT)

    def setUp(self):
        """Start each test like a fresh run. The task object is shared by the whole class, so state from the last test is cleared."""
        super().setUp()
        self.task.lobby_seen = False

    def show(self, *frames: str | np.ndarray):
        """Queue frames in order, one per capture, and make the first one current. The last one repeats.

        ok-script's own `set_images` reverses the list and drops the first frame, so it cannot play a sequence.

        Args:
            *frames: Frame names for `load_frame`, or frames it already loaded.
        """
        queue = [load_frame(f) if isinstance(f, str) else f for f in frames]
        ok_test.ok.device_manager.capture_method.do_get_frame = lambda: queue.pop(0) if len(queue) > 1 else queue[0]
        self.task.next_frame()

    def show_timed(self, *frames: tuple[str, float]):
        """Play frames on a clock instead of one per capture, for code that times how long a screen holds. The last one repeats.

        Args:
            *frames: `(stem, seconds)` pairs, each shown for its seconds from the first capture on.
        """
        loaded = [(load_frame(name), seconds) for name, seconds in frames]
        start = None

        def serve() -> np.ndarray:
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

    def show_per_input(self, sent: list, *frames: str):
        """Show each next frame only once an input was sent, for a game that changes only on input. The last one repeats.

        Args:
            sent: The list from `record_inputs`, whose length picks the frame.
            *frames: Frame names for `load_frame`, the first shown before any input.
        """
        loaded = [load_frame(name) for name in frames]
        ok_test.ok.device_manager.capture_method.do_get_frame = lambda: loaded[min(len(sent), len(loaded) - 1)]
        self.task.next_frame()

    def record_inputs(self) -> list:
        """Patch the task's click and key calls so they are recorded instead of sent.

        Returns:
            A list that fills with `(x, y)` for each click and the key name for each key press, in order.
        """
        sent = []
        clicks = mock.patch.object(self.task, "click_relative", side_effect=lambda x, y, *_, **__: sent.append((x, y)))
        keys = mock.patch.object(self.task, "send_key", side_effect=lambda key, *_, **__: sent.append(key))
        for patcher in (clicks, keys):
            patcher.start()
            self.addCleanup(patcher.stop)
        return sent
