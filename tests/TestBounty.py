"""Checks the Bounty, Scrimmage and Commissions parts and the sweep helper on saved Android frames, from the stock read to the sweep's clicks.

The frames are git-ignored under `captures/bounty/android/` and the Scrimmage and Commissions folders, so a machine without them skips these tests.
"""

import unittest
from contextlib import contextmanager
from unittest import mock

from tests.ba_case import SKIP
from tests.ba_case import SMALL
from tests.ba_case import BATestCase
from tests.ba_case import blank
from tests.ba_case import frames
from tests.ba_case import load_frame
from src.tasks.DailyRunTask import DailyRunTask
from src.tasks.bounty import BOUNTY_TILE
from src.tasks.bounty import BountyPart
from src.tasks.commissions import CommissionsPart
from src.tasks.parts import Result
from src.tasks.scrimmage import ScrimmagePart
from src.tasks.sweep import AP_BOX
from src.tasks.sweep import CLOSE_X
from src.tasks.sweep import COUNT_BOX
from src.tasks.sweep import MAX
from src.tasks.sweep import MINUS
from src.tasks.sweep import NOTICE_BODY_BOX
from src.tasks.sweep import NOTICE_CANCEL
from src.tasks.sweep import NOTICE_CONFIRM
from src.tasks.sweep import START_SWEEP
from src.tasks.sweep import SUMMARY_CONFIRM
from src.tasks.sweep import TICKETS_BOX
from src.tasks.sweep import latest_enter
from src.tasks.sweep import notice_matches
from src.tasks.sweep import skip_to_summary
from src.tasks.sweep import sweep
from src.tasks.sweep import owned

# Where the Bounty and Scrimmage frames are, under `captures/`.
FRAMES = "bounty/android"
SCRIMMAGE = "scrimmage/android"
COMMISSIONS = "commissions/android"
# The Bounty frames that follow a confirmed Notice, through to the Stage List.
AFTER_CONFIRM = frames(FRAMES, "07_after_confirm_6", "08_skip_shown", "11_back_to_info", "12_stage_list_after")
# The three objective stars on Mission Info. Blanked, none of them reads yellow.
STAR_BOX = (0.115, 0.49, 0.145, 0.62)
# Trinity's Stage List: each row's three stars, top row first. Blanked, a row reads short of 3 stars.
TRINITY_ROW_STARS = [(0.540, y - 0.018, 0.586, y + 0.018) for y in (0.284, 0.422, 0.560, 0.698)]


class TestBounty(BATestCase):
    task_class = DailyRunTask

    @contextmanager
    def patched(self, place: str, setting: str = "Bounty Location", extra: dict | None = None):
        """Run the part as if the lobby trip were done and the player had picked a place.

        Args:
            place: The setting's value for this test, such as "Overpass".
            setting: The part's place setting, "Bounty Location" unless the test runs another part.
            extra: The part's other settings, such as "Commissions Sweeps".
        """
        with mock.patch.object(self.task, "go"), mock.patch.object(self.task, "part_config", return_value={setting: place, **(extra or {})}):
            yield

    def test_off_skips_without_leaving_the_lobby(self):
        sent = self.record_inputs()
        with self.patched("Off"):
            self.assertEqual(BountyPart().run(self.task), Result.SKIPPED)
            self.task.go.assert_not_called()
        self.assertEqual(sent, [])

    def test_no_tickets_skips_without_entering(self):
        sent = self.record_inputs()
        self.show_per_input(sent, *frames(FRAMES, "01_campaign", "13_location_zero"))
        with self.patched("Overpass"):
            self.assertEqual(BountyPart().run(self.task), Result.SKIPPED)
        self.assertEqual(sent, [BOUNTY_TILE])

    def test_a_tile_with_no_dot_is_not_opened(self):
        # The Steam Campaign has a dot on Tactical Challenge only.
        for part, place in [(BountyPart(), "Overpass"), (ScrimmagePart(), "Trinity")]:
            with self.subTest(part=part.name):
                sent = self.record_inputs()
                self.show("campaign/pc_only_tc_dot")
                with self.patched(place, part.settings[0].key):
                    self.assertEqual(part.run(self.task), Result.SKIPPED)
                self.assertEqual(sent, [])

    def test_the_set_place_is_entered_and_its_latest_stage_swept(self):
        # Trinity has 4 stages, so its latest is not at the list's bottom edge.
        bounty = ["01_campaign", "02_location_select"]
        # Commissions passes its sweeps setting as the limit, and lets the Notice name any AP total.
        for part, place, shown, extra, ticket, y, limit, any_amount in [
            (BountyPart(), "Overpass", frames(FRAMES, *bounty, "03_stage_list", "04_mission_info"), None, "Bounty Ticket", 0.88, 0, False),
            (BountyPart(), "Desert Railroad", frames(FRAMES, *bounty, "15_desert_list", "04_mission_info"), None, "Bounty Ticket", 0.88, 0, False),
            (ScrimmagePart(), "Trinity", [f"{FRAMES}/01_campaign", *frames(SCRIMMAGE, "00_academy_select", "03_trinity_list", "04_mission_info")], None,
             "Scrimmage Ticket", 0.671, 0, False),
            (ScrimmagePart(), "Gehenna", [f"{FRAMES}/01_campaign", *frames(SCRIMMAGE, "00_academy_select", "01_gehenna_list", "04_mission_info")], None,
             "Scrimmage Ticket", 0.671, 0, False),
            (CommissionsPart(), "Base Defense", [f"{FRAMES}/01_campaign", *frames(COMMISSIONS, "03_request_select", "04_base_defense_list", "05_mission_info")],
             {"Commissions Sweeps": 2}, "AP", 0.880, 2, True),
        ]:
            with self.subTest(part=part.name, place=place):
                sent = self.record_inputs()
                self.show_per_input(sent, *shown)
                with self.patched(place, part.settings[0].key, extra), mock.patch("src.tasks.sweep.sweep", return_value=15) as swept:
                    self.assertEqual(part.run(self.task), Result.DONE)
                swept.assert_called_once_with(self.task, ticket, limit, any_amount)
                self.assert_clicks(sent, [part.tile, part.places[place], (0.873, y)])

    def test_an_unknown_location_fails_without_clicking(self):
        # A setting saved before an option was renamed must not click a missing point.
        sent = self.record_inputs()
        self.show_per_input(sent, *frames(FRAMES, "01_campaign"))
        with self.patched("Old Location"):
            self.assertRaisesRegex(RuntimeError, "Old Location", BountyPart().run, self.task)
        self.assertEqual(sent, [])

    def test_stock_owned(self):
        # Commissions has no tickets, so it reads the top bar's AP.
        for frame, box, want in [(f"{FRAMES}/02_location_select", TICKETS_BOX, 15), (f"{FRAMES}/13_location_zero", TICKETS_BOX, 0),
                                 (f"{SCRIMMAGE}/00_academy_select", TICKETS_BOX, 15), (f"{COMMISSIONS}/03_request_select", AP_BOX, 138)]:
            for size in (None, SMALL):
                with self.subTest(frame=frame, size=size):
                    self.show(load_frame(frame, size))
                    self.assertEqual(owned(self.task, box), want)

    def test_latest_enter_is_the_bottom_one(self):
        # Trinity has 4 stages, so its latest is not at the list's bottom edge.
        for frame, y in [(f"{FRAMES}/03_stage_list", 0.88), (f"{FRAMES}/15_desert_list", 0.88), (f"{FRAMES}/16_classroom_list", 0.88),
                         (f"{SCRIMMAGE}/03_trinity_list", 0.671)]:
            for size in (None, SMALL):
                with self.subTest(frame=frame, size=size):
                    self.show(load_frame(frame, size))
                    x, got = latest_enter(self.task)
                    self.assertAlmostEqual(x, 0.873, places=2)
                    self.assertAlmostEqual(got, y, places=2)

    def test_latest_enter_skips_a_row_short_of_three_stars(self):
        # A player whose newest stage is not 3-starred must get the one above it, and a list with none 3-starred gets nothing.
        for case, blanked, want in [("newest", TRINITY_ROW_STARS[3:], 0.533), ("none", TRINITY_ROW_STARS, None)]:
            for size in (None, SMALL):
                with self.subTest(case=case, size=size):
                    self.show(blank(f"{SCRIMMAGE}/03_trinity_list", *blanked, size=size))
                    got = latest_enter(self.task)
                    if want is None:
                        self.assertIsNone(got)
                    else:
                        self.assertAlmostEqual(got[1], want, places=2)

    def test_a_scrimmage_sweep_confirms_its_notice(self):
        # Scrimmage's Notice names the count after the ticket: "Use Scrimmage Ticket 15, AP 0 to Sweep 15 time(s)?".
        sent = self.record_inputs()
        self.show_per_input(sent, *frames(SCRIMMAGE, "04_mission_info", "05_max", "06_sweep_notice"), *AFTER_CONFIRM)
        self.assertEqual(sweep(self.task, "Scrimmage Ticket"), 15)
        self.assert_clicks(sent, [MAX, START_SWEEP, NOTICE_CONFIRM, SKIP, SUMMARY_CONFIRM, CLOSE_X])

    def test_a_commissions_sweep_stops_at_its_limit(self):
        # Max sets 3 on these frames. A limit under it presses minus down to it, and a limit over it sweeps Max.
        read = self.task.read_texts
        for case, limit, shown, body, want, presses in [
            ("max", 0, ["05_mission_info", "06_max", "07_sweep_notice"], None, 3, [MAX]),
            ("above", 5, ["05_mission_info", "06_max", "07_sweep_notice"], None, 3, [MAX]),
            ("two", 2, ["05_mission_info", "06_max", "09_minus", "07_sweep_notice"], "Use 80 AP to Sweep 2 time(s)?", 2, [MAX, MINUS]),
            ("one", 1, ["05_mission_info", "06_max", "09_minus", "05_mission_info", "07_sweep_notice"], "Use 40 AP to Sweep 1 time(s)?", 1, [MAX, MINUS, MINUS]),
        ]:
            with self.subTest(case=case):
                sent = self.record_inputs()
                self.show_per_input(sent, *frames(COMMISSIONS, *shown), *AFTER_CONFIRM)
                # The real Notice says "Sweep 3", so a smaller count's Notice is swapped in while it is up, after the presses and Start Sweep.
                up = len(presses) + 1
                texts = lambda box: [body] if body and box == NOTICE_BODY_BOX and len(sent) == up else read(box)
                with mock.patch.object(self.task, "read_texts", side_effect=texts):
                    self.assertEqual(sweep(self.task, "AP", limit, any_amount=True), want)
                self.assert_clicks(sent, [*presses, START_SWEEP, NOTICE_CONFIRM, SKIP, SUMMARY_CONFIRM, CLOSE_X])

    def test_a_minus_that_never_lands_stops_before_sweeping(self):
        # The count stays at Max's 3, so sweeping now would spend more AP than the setting allows.
        sent = self.record_inputs()
        self.show_per_input(sent, *frames(COMMISSIONS, "05_mission_info", "06_max", "06_max", "06_max", "06_max", "10_stage_list_after"))
        self.assertRaisesRegex(RuntimeError, "sweep count stuck", sweep, self.task, "AP", 2, any_amount=True)
        self.assertEqual(sent, [MAX, MINUS, MINUS, MINUS, CLOSE_X])

    def test_an_unread_count_is_not_taken_for_nothing_to_sweep(self):
        # A real 0 never reads, so an unread count only means 0 before any number has read. One read after that must not skip the AP.
        read = self.task.read_texts
        for case, shown, clicks in [
            ("one frame", ["05_mission_info", "06_max", "09_minus", "07_sweep_notice", *AFTER_CONFIRM], [MAX, MINUS, START_SWEEP, NOTICE_CONFIRM, SKIP, SUMMARY_CONFIRM, CLOSE_X]),
            ("lost after minus", ["05_mission_info", "06_max", "09_minus", "10_stage_list_after"], [MAX, MINUS, CLOSE_X]),
        ]:
            with self.subTest(case=case):
                sent = self.record_inputs()
                self.show_per_input(sent, *[name if "/" in name else f"{COMMISSIONS}/{name}" for name in shown])
                counts_read = []

                def texts(box):
                    """Miss the count once after minus, or every time after Max's own read, and swap in a "Sweep 2" Notice.

                    Args:
                        box: The box the code under test reads.
                    """
                    if box == COUNT_BOX and len(sent) >= 1:
                        counts_read.append(len(sent))
                        first_after_minus = len(sent) == 2 and counts_read.count(2) == 1
                        if first_after_minus if case == "one frame" else len(counts_read) > 1:
                            return []
                    if case == "one frame" and box == NOTICE_BODY_BOX and len(sent) == 3:
                        return ["Use 80 AP to Sweep 2 time(s)?"]
                    return read(box)

                with mock.patch.object(self.task, "read_texts", side_effect=texts):
                    if case == "one frame":
                        self.assertEqual(sweep(self.task, "AP", 2, any_amount=True), 2)
                    else:
                        self.assertRaisesRegex(RuntimeError, "lost after 3", sweep, self.task, "AP", 2, any_amount=True)
                self.assert_clicks(sent, clicks)

    def test_notice_matches_an_ap_amount(self):
        # An AP Notice names the total cost, not the count, but the count after "Sweep" must still match. A ticket Notice stays exact.
        for text, ticket, any_amount, want in [("Use 120 AP to Sweep 3 time(s)?", "AP", True, True), ("Use 120 Pyroxene to Sweep 3", "AP", True, False),
                                               ("Use 120 AP to Sweep 30", "AP", True, False), ("Use 120 Bounty Ticket to Sweep 3", "Bounty Ticket", False, False)]:
            with self.subTest(text=text):
                self.assertEqual(notice_matches(text, 3, ticket, any_amount), want)

    def test_a_full_sweep_clicks_in_order(self):
        # The tooltip case: the summary's first Confirm only closes an item tooltip, so a second one must follow.
        for case, after_skip, confirms in [("clean", ["08_skip_shown"], 1), ("tooltip", ["09_summary_tooltip", "10_summary_clean"], 2)]:
            with self.subTest(case=case):
                sent = self.record_inputs()
                self.show_per_input(sent, *frames(FRAMES, "04_mission_info", "05_max", "06_sweep_notice", "07_after_confirm_6", *after_skip, "11_back_to_info", "12_stage_list_after"))
                self.assertEqual(sweep(self.task, "Bounty Ticket"), 15)
                self.assert_clicks(sent, [MAX, START_SWEEP, NOTICE_CONFIRM, SKIP, *[SUMMARY_CONFIRM] * confirms, CLOSE_X])

    def test_a_dropped_click_is_sent_again(self):
        # A dropped Max would sweep the default count of 1. A dropped Notice Confirm would leave the Notice up until the sweep timed out.
        for case, shown, clicks in [("max", ["04_mission_info", "04_mission_info", "05_max", "06_sweep_notice"], [MAX, MAX, START_SWEEP, NOTICE_CONFIRM]),
                                    ("notice", ["04_mission_info", "05_max", "06_sweep_notice", "06_sweep_notice"], [MAX, START_SWEEP, NOTICE_CONFIRM, NOTICE_CONFIRM])]:
            with self.subTest(case=case):
                sent = self.record_inputs()
                self.show_per_input(sent, *frames(FRAMES, *shown), *AFTER_CONFIRM)
                self.assertEqual(sweep(self.task, "Bounty Ticket"), 15)
                self.assert_clicks(sent, [*clicks, SKIP, SUMMARY_CONFIRM, CLOSE_X])

    def test_skip_waits_through_loading_and_clicks_skip_once(self):
        # Played on a clock: Loading, then Skip for less than `RETRY_AFTER`, then the summary.
        sent = self.record_inputs()
        self.show_timed((f"{FRAMES}/07_after_confirm_1", 0.3), (f"{FRAMES}/07_after_confirm_6", 0.6), (f"{FRAMES}/08_skip_shown", 60))
        skip_to_summary(self.task)
        self.assert_clicks(sent, [SKIP])

    def test_a_stage_without_three_stars_is_not_swept(self):
        sent = self.record_inputs()
        self.show_per_input(sent, blank(f"{FRAMES}/04_mission_info", STAR_BOX), *frames(FRAMES, "12_stage_list_after"))
        self.assertRaisesRegex(RuntimeError, "needs 3 stars to sweep", sweep, self.task, "Bounty Ticket")
        self.assertEqual(sent, [CLOSE_X])

    def test_a_notice_that_does_not_match_is_cancelled(self):
        # A Notice that spends something else, or another count, must not be confirmed. The "digits" cases hide the count inside a bigger number.
        read = self.task.read_texts
        for case, body in [("ticket", "Use 15 Pyroxene to Sweep 15"), ("count", "Use 5 Bounty Ticket to Sweep 5"),
                           ("tickets digits", "Use 115 Bounty Ticket to Sweep 15"), ("sweep digits", "Use 15 Bounty Ticket to Sweep 150"),
                           ("ticket-first digits", "Use Bounty Ticket 150 to Sweep 15")]:
            with self.subTest(case=case):
                sent = self.record_inputs()
                self.show_per_input(sent, *frames(FRAMES, "04_mission_info", "05_max", "06_sweep_notice", "05_max", "12_stage_list_after"))
                # The body box is also the Notice's probe box, so the body is swapped in only while the Notice is up, after Max and Start Sweep.
                texts = lambda box: [body, "time(s)?"] if box == NOTICE_BODY_BOX and len(sent) == 2 else read(box)
                with mock.patch.object(self.task, "read_texts", side_effect=texts):
                    self.assertRaisesRegex(RuntimeError, "sweep notice read", sweep, self.task, "Bounty Ticket")
                self.assertNotIn(NOTICE_CONFIRM, sent)
                self.assertEqual(sent[-2:], [NOTICE_CANCEL, CLOSE_X])

    def test_nothing_to_sweep_closes_without_starting(self):
        # Commissions with 17 AP: Max leaves the count at 0, so it is clicked once more in case the first was dropped.
        sent = self.record_inputs()
        self.show_per_input(sent, *frames("commissions/android", "02_mission_info", "02_mission_info", "02_mission_info", "01_base_defense_list"))
        self.assertEqual(sweep(self.task, "AP"), 0)
        self.assertEqual(sent, [MAX, MAX, CLOSE_X])


if __name__ == "__main__":
    unittest.main()
