"""Checks the Tactical Challenge part on saved Android frames: the claims, the ticket and Standby reads, one fight, and the ticket count.

The frames are git-ignored under `captures/tactical_challenge/android/`, so a machine without them skips these tests.
"""

import unittest
from unittest import mock

from tests.ba_case import BATestCase
from src.tasks.DailyRunTask import DailyRunTask
from src.tasks.pages import FULL
from src.tasks.pages import REWARD
from src.tasks.sweep import owned
from src.tasks.tactical import DAILY_CLAIM
from src.tasks.tactical import TICKETS_BOX
from src.tasks.tactical import TIME_CLAIM
from src.tasks.tactical import claim_rewards
from src.tasks.tactical import standby_over
from src.tasks.tactical import wait_standby

# Where the frames are, under `captures/`.
FRAMES = "tactical_challenge/android"


class TestTactical(BATestCase):
    task_class = DailyRunTask

    def test_tickets_and_standby_read_off_the_page(self):
        # t11 is 12 s into Standby after a fight. On t13 it has ended and reads "--".
        for name, tickets, over in [("t01_tc_entry", 5, True), ("t11_after_result", 4, False), ("t13_standby_done", 4, True)]:
            with self.subTest(name):
                self.show(f"{FRAMES}/{name}")
                self.assertEqual(owned(self.task, TICKETS_BOX), tickets)
                self.assertEqual(standby_over(self.task), over)

    def test_only_lit_claims_are_pressed(self):
        # Time Reward is grey on t04, Daily Reward on t07.
        for name, pressed in [("t01_tc_entry", [TIME_CLAIM, DAILY_CLAIM]), ("t04_time_claimed", [DAILY_CLAIM]), ("t07_daily_claimed", [TIME_CLAIM])]:
            with self.subTest(name):
                self.show(f"{FRAMES}/{name}")
                with mock.patch.object(self.task, "click_through", return_value=REWARD) as click, mock.patch.object(self.task, "wait_any"):
                    self.assertTrue(claim_rewards(self.task))
                self.assertEqual([call.args[0] for call in click.call_args_list], pressed)

    def test_a_full_inventory_claim_does_not_count(self):
        self.show(f"{FRAMES}/t04_time_claimed")
        with mock.patch.object(self.task, "click_through", return_value=FULL), mock.patch.object(self.task, "wait_any"), \
                mock.patch.object(self.task, "log_info") as log:
            self.assertFalse(claim_rewards(self.task))
        log.assert_called_with("Tactical Challenge: inventory full, left unclaimed")

    def test_standby_wait_ends_when_the_countdown_does(self):
        with self.subTest("ends"):
            self.show_timed((f"{FRAMES}/t11_after_result", 0.5), (f"{FRAMES}/t13_standby_done", 1))
            wait_standby(self.task)
        with self.subTest("never ends"), mock.patch("src.tasks.tactical.STANDBY_TIMEOUT", 1):
            self.show(f"{FRAMES}/t11_after_result")
            self.assertRaises(TimeoutError, wait_standby, self.task)


if __name__ == "__main__":
    unittest.main()
