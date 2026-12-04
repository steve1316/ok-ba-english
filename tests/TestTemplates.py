"""Checks that each icon template is found on its own screen and not on a look-alike one.

The templates in `assets/templates/` are cut from saved frames by `scripts/make_templates.py`. A template that also matches on
the wrong screen would make the page probes lie, so each one is checked both ways.
"""

import unittest

from tests.ba_case import ANDROID_FRAMES
from tests.ba_case import BATestCase
from src.tasks.BaseBATask import BaseBATask

# (feature, frame, whether it should be found there)
CASES = [
    ("notice_close", "notice", True),
    ("lobby_mail", "lobby", True),
    ("lobby_mail", "mailbox_empty", False),
    ("notice_close", "mailbox_empty", False),
    ("lobby_restore", "lobby_idle", True),
    ("lobby_restore", "lobby", False),
    ("notice_close_android", f"{ANDROID_FRAMES}/notice", True),
    ("notice_close_android", f"{ANDROID_FRAMES}/lobby", False),
]


class TestTemplates(BATestCase):
    task_class = BaseBATask

    def test_each_feature_found_only_where_it_belongs(self):
        for feature, frame, expected in CASES:
            with self.subTest(feature=feature, frame=frame):
                self.show(frame)
                found = self.task.find_one(feature, threshold=0.8)
                self.assertEqual(found is not None, expected, f"{feature} on {frame}: {found}")


if __name__ == "__main__":
    unittest.main()
