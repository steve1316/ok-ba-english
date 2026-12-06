"""Checks the MomoTalk part: which unread rows it opens, which reply or story it acts on, and when a chat counts as finished.

The frames were captured live on the Steam client and live in git-ignored `captures/momotalk/pc/`, so these tests skip elsewhere.
"""

import unittest
from unittest import mock

from tests.ba_case import BATestCase
from tests.ba_case import load_frame
from src.tasks import battle
from src.tasks.BaseBATask import POPUP_ACTIONS
from src.tasks.BaseBATask import BaseBATask
from src.tasks.momotalk import BEGIN
from src.tasks.momotalk import REPLY
from src.tasks.momotalk import STORY
from src.tasks.momotalk import badged_rows
from src.tasks.momotalk import next_step
from src.tasks.momotalk import read_step
from src.tasks.momotalk import work_chat
from src.tasks.pages import REWARD

PC = "momotalk/pc/"


def pasted(base: str, source: str, rows: tuple[float, float], to_y: float):
    """Load a frame and copy a band of the chat pane from another frame into it, to stage an old message box higher up.

    Args:
        base: The frame stem to paste into.
        source: The frame stem to copy the band from.
        rows: The band's top and bottom in `source`, in frame fractions.
        to_y: Where the band's top lands in `base`, in frame fractions.

    Returns:
        The edited frame.
    """
    frame, other = load_frame(PC + base), load_frame(PC + source)
    height, width = frame.shape[:2]
    top, bottom, left, right = int(rows[0] * height), int(rows[1] * height), int(0.55 * width), int(0.89 * width)
    at = int(to_y * height)
    frame[at:at + bottom - top, left:right] = other[top:bottom, left:right]
    return frame


class TestMomoTalk(BATestCase):
    task_class = BaseBATask

    def assert_step(self, step, kind: str, point: tuple[float, float]):
        """Check a step's kind and that its point lands within 0.02 of a measured one.

        Args:
            step: What `read_step` or `next_step` returned.
            kind: The kind expected, `REPLY` or `STORY`.
            point: The measured click point, in frame fractions.
        """
        self.assertIsNotNone(step)
        self.assertEqual(step.kind, kind)
        self.assertAlmostEqual(step.point[0], point[0], delta=0.02)
        self.assertAlmostEqual(step.point[1], point[1], delta=0.02)

    def test_badged_rows_on_the_unread_list(self):
        # Iroha and Ibuki are waiting on the student, and Makoto's badge is cut off at the bottom edge.
        for frame, expected in [
            ("m02_unread_tab", [("Koyuki", 0.453), ("Kotori", 0.560), ("Subaru", 0.667)]),
            ("m16_chat_ended", [("Kotori", 0.560), ("Subaru", 0.667)]),
        ]:
            with self.subTest(frame=frame):
                self.show(PC + frame)
                rows = badged_rows(self.task)
                self.assertEqual(len(rows), len(expected), rows)
                for row, (name, y) in zip(rows, expected):
                    self.assertTrue(row.name.startswith(name), row)
                    self.assertAlmostEqual(row.y, y, delta=0.02)

    def test_the_reply_option_is_found_under_its_header(self):
        for frame, y in [("m04_reply_two", 0.676), ("m05_reply_one", 0.803), ("m13_after_story_reply", 0.696)]:
            with self.subTest(frame=frame):
                self.show(PC + frame)
                self.assert_step(read_step(self.task), REPLY, (0.745, y))

    def test_a_relationship_story_button_is_found(self):
        self.show(PC + "m17_relationship_event_b")
        self.assert_step(read_step(self.task), STORY, (0.745, 0.817))

    def test_an_old_story_button_higher_up_is_not_pressed(self):
        # After a story the chat goes on below its Relationship Event box, which keeps its button.
        self.show(pasted("m16_chat_ended", "m17_relationship_event_b", (0.72, 0.86), 0.40))
        self.assertIsNone(read_step(self.task))
        self.show(pasted("m13_after_story_reply", "m17_relationship_event_b", (0.72, 0.86), 0.25))
        self.assert_step(read_step(self.task), REPLY, (0.745, 0.696))

    def test_a_finished_chat_reads_no_step(self):
        for frame in ("m16_chat_ended", "m14_typing"):
            with self.subTest(frame=frame):
                self.show(PC + frame)
                self.assertIsNone(read_step(self.task))

    def test_a_changing_pane_keeps_the_chat_open(self):
        # Each frame lasts less than QUIET, so only a wait that ignores the changes would give up before the Reply shows.
        self.show_timed((PC + "m14_typing", 0.6), (PC + "m16_chat_ended", 0.6), (PC + "m14_typing", 0.6), (PC + "m16_chat_ended", 0.6),
                        (PC + "m15_reply_two_b", 1))
        with mock.patch("src.tasks.momotalk.QUIET", 1.0):
            step = next_step(self.task)
        self.assertIsNotNone(step)
        self.assertEqual(step.kind, REPLY)

    def test_a_still_pane_ends_the_chat(self):
        self.show(PC + "m16_chat_ended")
        with mock.patch("src.tasks.momotalk.QUIET", 0.5):
            self.assertIsNone(next_step(self.task))

    def test_a_story_is_begun_skipped_and_the_chat_answered(self):
        sent = self.record_inputs()
        self.show_per_input(sent, *[PC + frame for frame in ("m17_relationship_event_b", "m07_story_panel", "m09_story_screen", "m10_story_menu",
                                                             "m11_skip_summary", "m12_reward", "m13_after_story_reply", "m16_chat_ended")])
        with mock.patch("src.tasks.momotalk.QUIET", 0.5):
            self.assertEqual(work_chat(self.task), 2)
        self.assert_clicks(sent, [(0.745, 0.817), BEGIN, battle.MENU, battle.MENU_SKIP, battle.SKIP_CONFIRM, POPUP_ACTIONS[REWARD], (0.745, 0.696)])


if __name__ == "__main__":
    unittest.main()
