"""Checks that `current_page` names every saved screen, at the capture size and at the smallest supported size.

The page probes are the base every navigation step stands on. A probe that misreads one screen sends a task the wrong way,
and a probe that only holds at 2137x1202 breaks on a 1280x720 window or the emulator.
"""

import unittest
from unittest import mock

from ok import Box

from tests.ba_case import ANDROID_FRAMES
from tests.ba_case import SMALL
from tests.ba_case import BATestCase
from tests.ba_case import load_frame
from src.tasks.BaseBATask import BaseBATask
from src.tasks.pages import CAFE_2
from src.tasks.pages import CRAFT_NOTICE
from src.tasks.pages import SHOP
from src.tasks.pages import SWEEP_NOTICE
from src.tasks.pages import TC_RESULT

# Saved frame and the page or popup it shows. Bare stems are Steam frames. The Android client draws some icons differently, so it is checked too.
SCREENS = {
    "lobby": "lobby",
    "lobby_idle": "lobby_idle",
    "mailbox_empty": "mailbox",
    "tasks": "tasks",
    "attendance": "attendance",
    "notice": "notice",
    "menu": "menu",
    "quit": "quit",
    f"{ANDROID_FRAMES}/lobby": "lobby",
    f"{ANDROID_FRAMES}/lobby_ui_hidden_icon": "lobby_idle",
    f"{ANDROID_FRAMES}/mailbox": "mailbox",
    f"{ANDROID_FRAMES}/tasks": "tasks",
    f"{ANDROID_FRAMES}/attendance": "attendance",
    f"{ANDROID_FRAMES}/notice": "notice",
    f"{ANDROID_FRAMES}/menu": "menu",
    f"{ANDROID_FRAMES}/quit": "quit",
    # Live captures, skipped on a machine without them. "CLICK TO START" blinks, so the title must hold without it.
    "core_loop/start/04_title": "title",
    "core_loop/start/05_title_blink": "title",
    "core_loop/start/01_unpacking": "unpacking",
    "core_loop/start/03_loading": "loading",
    "core_loop/start/08_black_loading": "loading",
    # The lobby is drawn but still loading, so it does not count as the lobby yet.
    "core_loop/reset/07_lobby_now_loading": "loading",
    "core_loop/start/android/04_title": "title",
    "core_loop/start/android/01_resetting": "unpacking",
    "core_loop/start/android/06_loading": "loading",
    "core_loop/start/android/08_loading_fade": "loading",
    "core_loop/shop/03_cash_shop_recommendations": "cash_shop",
    "core_loop/shop/04_general_daily_free_pack": "shop_daily",
    "core_loop/shop/07_general_daily_claimed": "shop_daily",
    "core_loop/shop/05_purchase_free_confirm": "purchase",
    # Each Cafe is named by its "Move to Cafe No. N" button, which names the other one. Dialogs over a Cafe win over the Cafe.
    "cafe/invite/00_cafe1_available": "cafe_1",
    "cafe/02_cafe1_main": "cafe_1",
    "cafe/13_cafe2_zoomed_out": "cafe_2",
    "cafe/01_cafe1_visitor_guide": "guide",
    "cafe/invite/01_list_pinned": "momotalk",
    "cafe/invite/03_list_rank_lowest_first": "momotalk",
    "cafe/invite/02_sort_panel": "sort",
    # Lessons. The panels are dialogs over the location map, and the rank-up card is a popup over the report.
    "lesson/01_lesson_locations": "lesson",
    "lesson/02_schale_office": "select_location",
    "lesson/03_all_locations": "all_locations",
    "lesson/11_residence_all_locations": "all_locations",
    "lesson/04_location_info_hangar": "location_info",
    "lesson/06_relationship_rank_up": "rank_up",
    "lesson/07_lesson_report": "lesson_report",
    # The Shop. Its purchase and refresh dialogs open over the grid, and the reward list over both.
    "shop/android/normal_top": "shop",
    "shop/android/tc_top": "shop",
    "shop/android/tc_two_ticked": "shop",
    "shop/android/tc_purchase_dialog": "shop_buy",
    "shop/android/tc_refresh_dialog": "shop_refresh",
    "shop/android/normal_refresh_dialog": "shop_refresh",
    "shop/android/tc_reward": "reward",
    # Bounty. Mission Info opens over the Stage List, and the sweep's Notice and Sweep Complete over Mission Info.
    "bounty/android/01_campaign": "campaign",
    "bounty/android/02_location_select": "bounty_select",
    "bounty/android/13_location_zero": "bounty_select",
    "bounty/android/03_stage_list": "stage_list",
    "bounty/android/15_desert_list": "stage_list",
    "bounty/android/04_mission_info": "mission_info",
    "bounty/android/05_max": "mission_info",
    "bounty/android/06_sweep_notice": "sweep_notice",
    "bounty/android/07_after_confirm_6": "sweep_done",
    "bounty/android/10_summary_clean": "sweep_done",
    "scrimmage/android/00_academy_select": "scrimmage_select",
    "scrimmage/android/01_gehenna_list": "stage_list",
    "scrimmage/android/02_millennium_list": "stage_list",
    "scrimmage/android/03_trinity_list": "stage_list",
    "scrimmage/android/04_mission_info": "mission_info",
    "scrimmage/android/05_max": "mission_info",
    "scrimmage/android/07_after_cancel": "mission_info",
    "scrimmage/android/06_sweep_notice": "sweep_notice",
    "commissions/android/00_request_select": "commissions_select",
    "commissions/android/03_request_select": "commissions_select",
    "commissions/android/01_base_defense_list": "stage_list",
    "commissions/android/04_base_defense_list": "stage_list",
    "commissions/android/10_stage_list_after": "stage_list",
    "commissions/android/02_mission_info": "mission_info",
    "commissions/android/05_mission_info": "mission_info",
    "commissions/android/06_max": "mission_info",
    "commissions/android/08_after_cancel": "mission_info",
    "commissions/android/09_minus": "mission_info",
    "commissions/android/07_sweep_notice": "sweep_notice",
    # Mission. Stages with Concentrated Command tabs open a taller Mission Info, whose title sits higher.
    "mission/android/03_area_latest": "mission_area",
    "mission/android/07_hard": "mission_area",
    "mission/android/21_area29": "mission_area",
    "mission/android/04_info_30-5": "mission_info",
    "mission/android/05_info_next": "mission_info",
    "mission/android/08_info_hard_30-3": "mission_info",
    "mission/android/10_hard_notice": "sweep_notice",
    "mission/android/13_multi_sweep": "multi_sweep",
    "mission/android/14_tab2": "multi_sweep",
    "mission/android/17_tab3": "multi_sweep",
    "mission/android/15_sweep_content": "sweep_content",
    # Tactical Challenge. The opponent and result dialogs open over its page, and the result's Confirm sits where the invite probe looks.
    "tactical_challenge/android/t00_campaign": "campaign",
    "tactical_challenge/android/t01_tc_entry": "tactical",
    "tactical_challenge/android/t07_daily_claimed": "tactical",
    "tactical_challenge/android/t11_after_result": "tactical",
    "tactical_challenge/android/t13_standby_done": "tactical",
    "tactical_challenge/android/t06_daily_claim": "reward",
    "tactical_challenge/android/t08_opponent": "tc_opponent",
    "tactical_challenge/android/t12_tap_in_standby": "tc_opponent",
    "tactical_challenge/android/t09_formation": "tc_formation",
    "tactical_challenge/android/t10_after_mobilize_c": "tc_result",
    # Crafting.
    "crafting/pc/w03": "craft_list",
    "crafting/pc/w37": "craft_list",
    "crafting/pc/w02": "reward",
    "crafting/pc/w04": "craft_materials",
    "crafting/pc/w17": "craft_materials",
    "crafting/pc/w26": "craft_materials",
    "crafting/pc/w13": "craft_map",
    "crafting/pc/w30": "craft_map",
    "crafting/pc/w16": "craft_ready",
    "crafting/pc/w33": "craft_ready",
    "crafting/pc/w34": "craft_notice",
    "crafting/android/c04_slots_empty": "craft_list",
    "crafting/android/c03_claim_all_reward": "reward",
    "crafting/android/c05_step1_materials": "craft_materials",
    "crafting/android/c07_ten_pieces_unlock_lit": "craft_materials",
    # Club. The Social menu is a popup over the lobby, whose template still matches through it, and the reward popup's Confirm matches
    # the invite probe.
    "club/pc/w02": "social",
    "club/pc/w03": "club_reward",
    "club/pc/w04": "club",
    "club/android/a02_social": "social",
    "club/android/a03_reward": "club_reward",
    "club/android/a04_club": "club",
    # MomoTalk from the lobby. The window is a dialog the lobby template still matches through, and the chat tab and story panel sit over it.
    "momotalk/pc/m01_student_tab": "momotalk",
    "momotalk/pc/m02_unread_tab": "momotalk_unread",
    "momotalk/pc/m04_reply_two": "momotalk_unread",
    "momotalk/pc/m16_chat_ended": "momotalk_unread",
    "momotalk/pc/m07_story_panel": "relationship_stories",
    "momotalk/pc/m09_story_screen": "story",
    "momotalk/pc/m11_skip_summary": "story_skip",
    "momotalk/pc/m12_reward": "reward",
}


class TestPages(BATestCase):
    task_class = BaseBATask

    def test_current_page_names_each_frame_at_each_size(self):
        for size in (None, SMALL):
            for frame, expected in SCREENS.items():
                with self.subTest(frame=frame, size=size):
                    self.show(load_frame(frame, size))
                    self.assertEqual(self.task.current_page(), expected)

    def test_a_word_of_a_longer_title_does_not_name_its_page(self):
        # A dim overlay splits "Cash Shop" into "Cash" and "Shop", and a live run took the Cash Shop for the Shop.
        self.show("core_loop/shop/android/06_reward")
        self.assertIsNone(self.task.current_page({SHOP}))

    def test_a_split_title_beside_a_stray_piece_still_names_its_page(self):
        # What the Battle Result box read live on MuMu, the end of "Season" beside the dialog included. A run timed out on it.
        with mock.patch.object(self.task, "read_texts", return_value=["on", "Battle", "Result"]):
            self.assertEqual(self.task.current_page({TC_RESULT}), TC_RESULT)

    def test_live_misreads_still_name_their_screen(self):
        # Both read this way on Steam: a stray letter inside the Notice, and "Cafe No.1" as "Cafe No.7".
        with mock.patch.object(self.task, "read_texts", return_value=["Proceed", "I with Material", "Synthesis?"]):
            self.assertEqual(self.task.current_page({CRAFT_NOTICE}), CRAFT_NOTICE)
        self.show("run1208/cafe2")
        self.assertEqual(self.task.current_page({CAFE_2}), CAFE_2)

    def test_words_on_one_line_are_joined_left_to_right(self):
        # OCR splits the Scrimmage sweep Notice into words a few pixels apart in height, and "Sweep" sat above the "to" it follows.
        words = [Box(1180, 509, 100, 40, name="Sweep"), Box(673, 512, 80, 40, name="Use"), Box(900, 513, 260, 40, name="Ticket 24, AP 0 to"),
                 Box(960, 565, 220, 40, name="24 time(s)?")]
        self.show("lobby")
        with mock.patch.object(self.task, "ocr", return_value=words):
            self.assertEqual(self.task.read_texts((0.30, 0.41, 0.70, 0.51)), ["Use", "Ticket 24, AP 0 to", "Sweep", "24 time(s)?"])
            self.assertEqual(self.task.current_page({SWEEP_NOTICE}), SWEEP_NOTICE)


if __name__ == "__main__":
    unittest.main()
