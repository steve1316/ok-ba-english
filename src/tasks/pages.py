"""The screens and popups a task can recognise, and the one cheap check that names each.

A page is known by a template in a fixed spot or by the text in a small OCR box, never by reading the whole screen. Every
sub-page shares one title box, so a single small OCR names all of them.
"""

import re
from typing import NamedTuple

# The sub-page header title, top left. Mailbox, Tasks and Attendance all print their name here.
TITLE_BOX = (0.0, 0.0, 0.4, 0.07)


class Probe(NamedTuple):
    """How to recognise one page or popup on a frame."""

    # Page or popup name, the key it is filed under.
    name: str
    # Template name to find, or None when the probe reads text.
    feature: str | None = None
    # Template for the same icon on the Android client, when it draws it differently. Either template names the page.
    android_feature: str | None = None
    # Pattern the OCR text must match, or None when the probe finds a template.
    title: re.Pattern | None = None
    # OCR box `(x, y, to_x, to_y)` in frame fractions for `title`. Defaults to the shared sub-page title box.
    box: tuple[float, float, float, float] = TITLE_BOX


LOBBY = "lobby"
REWARD = "reward"
FULL = "inventory_full"
TITLE = "title"
CASH_SHOP = "cash_shop"
SHOP_DAILY = "shop_daily"
PURCHASE = "purchase"
AP_PURCHASE = "ap_purchase"
CAFE_1 = "cafe_1"
CAFE_2 = "cafe_2"
GUIDE = "guide"
MOMOTALK = "momotalk"
MOMOTALK_UNREAD = "momotalk_unread"
RELATIONSHIP_STORIES = "relationship_stories"
SORT = "sort"
MOMOTALK_SORT = "momotalk_sort"
INVITE = "invite"
EARNINGS_PANEL = "earnings"
OVERFLOW = "mail_overflow"
LESSON = "lesson"
LOCATION = "select_location"
ALL_LOCATIONS = "all_locations"
LOCATION_INFO = "location_info"
LESSON_REPORT = "lesson_report"
RANK_UP = "rank_up"
SHOP = "shop"
SHOP_BUY = "shop_buy"
SHOP_REFRESH = "shop_refresh"
SHOP_NO_REFRESH = "shop_no_refresh"
CAMPAIGN = "campaign"
BOUNTY_SELECT = "bounty_select"
SCRIMMAGE_SELECT = "scrimmage_select"
COMMISSIONS_SELECT = "commissions_select"
STAGE_LIST = "stage_list"
MISSION_AREA = "mission_area"
MISSION_INFO = "mission_info"
MULTI_SWEEP = "multi_sweep"
SWEEP_CONTENT = "sweep_content"
SWEEP_NOTICE = "sweep_notice"
SWEEP_DONE = "sweep_done"
SWEEP_SKIP = "sweep_skip"
SWEEP_CONFIRM = "sweep_confirm"
FORMATION = "formation"
QUICK_FORMATION = "quick_formation"
BATTLE = "battle"
BATTLE_DONE = "battle_done"
EVENT_BONUS = "event_bonus"
MISSION_RESULT = "mission_result"
REWARD_SKIP = "reward_skip"
EVENT = "event"
EPISODE_INFO = "episode_info"
STORY = "story"
STORY_SKIP = "story_skip"
VIDEO_SKIP = "video_skip"
TACTICAL = "tactical"
TC_FORMATION = "tc_formation"
TC_OPPONENT = "tc_opponent"
TC_RESULT = "tc_result"
TC_RANK_CHANGED = "tc_rank_changed"
CRAFT_LIST = "craft_list"
CRAFT_MATERIALS = "craft_materials"
CRAFT_MAP = "craft_map"
CRAFT_READY = "craft_ready"
CRAFT_NOTICE = "craft_notice"
SOCIAL = "social"
FAQ = "faq"
CLUB = "club"
CLUB_REWARD = "club_reward"
# The Cafe's "Move to Cafe No. N" button, top left. It names the other Cafe, so it tells the two apart.
MOVE_BOX = (0.04, 0.11, 0.18, 0.17)
# Mission Info's title. The tall dialog of a stage with Concentrated Command tabs puts it at y 0.149, the short one at 0.191.
MISSION_INFO_BOX = (0.42, 0.11, 0.58, 0.23)
# Where "Skip" shows while Sweep Complete animates the rewards. The window then grows into its final layout, and a tap at the old Skip
# spot opens an item tooltip, so Skip is clicked only where OCR reads it on that frame.
SKIP_BOX = (0.40, 0.67, 0.60, 0.75)
# Where "Confirm" shows once Sweep Complete reaches its final layout. Only that screen shows Confirm this low in a sweep.
SUMMARY_CONFIRM_BOX = (0.42, 0.78, 0.58, 0.84)
# Crafting's bottom-right action button: "Unlock No. N", "Select Node" or "Start Crafting" name the step.
CRAFT_BUTTON_BOX = (0.75, 0.88, 0.98, 0.95)

PAGES = {probe.name: probe for probe in [
    Probe(LOBBY, feature="lobby_mail"),
    Probe("mailbox", title=re.compile(r"^Mailbox$")),
    Probe("tasks", title=re.compile(r"^Tasks$")),
    Probe("attendance", title=re.compile(r"^Integrated Attendance$")),
    # The Cash Shop's General > Daily tab, named by its one card. Before `CASH_SHOP`, whose title it shares.
    Probe(SHOP_DAILY, title=re.compile(r"^Free Daily Pack$"), box=(0.2, 0.48, 0.4, 0.54)),
    Probe(CASH_SHOP, title=re.compile(r"^Cash Shop$")),
    # OCR reads the button as "Move to Cafe No.2", with no space, and sometimes the 1 as a 7.
    Probe(CAFE_1, title=re.compile(r"Cafe No\.? ?2"), box=MOVE_BOX),
    Probe(CAFE_2, title=re.compile(r"Cafe No\.? ?[17]"), box=MOVE_BOX),
    # The list of locations, and one location's map. The All Locations panel opens over the map.
    Probe(LESSON, title=re.compile(r"^Lesson$")),
    Probe(LOCATION, title=re.compile(r"^Select Location$")),
    Probe(SHOP, title=re.compile(r"^Shop$")),
    Probe(CAMPAIGN, title=re.compile(r"^Campaign$")),
    Probe(EVENT, title=re.compile(r"^Event$")),
    # OCR joins the help icon on, "Tactical Challenge ?", and the daily task toast cuts it to "Tactical Challen".
    Probe(TACTICAL, title=re.compile(r"^Tactical Chall")),
    Probe(TC_FORMATION, title=re.compile(r"^Attack Formation")),
    # Bounty's two screens both title the header "Bounty", so each is known by its own heading. Not Lessons' "Select Location".
    Probe(BOUNTY_SELECT, title=re.compile(r"^Location Select$"), box=(0.50, 0.11, 0.70, 0.19)),
    Probe(SCRIMMAGE_SELECT, title=re.compile(r"^Academy Select$"), box=(0.50, 0.11, 0.70, 0.19)),
    Probe(COMMISSIONS_SELECT, title=re.compile(r"^Request Select$"), box=(0.50, 0.11, 0.70, 0.19)),
    Probe(STAGE_LIST, title=re.compile(r"^Stage List$"), box=(0.66, 0.12, 0.80, 0.19)),
    # The Mission area page, titled "30th Mission".
    Probe(MISSION_AREA, title=re.compile(r"^\d+(st|nd|rd|th) Mission$"), box=(0.15, 0.20, 0.30, 0.26)),
    # After a story OCR joins the help icon on, "Formation ?".
    Probe(FORMATION, title=re.compile(r"^Formation\b")),
    # A battle, known by its AUTO button's label. A full-screen EX cutscene hides it for a moment.
    Probe(BATTLE, title=re.compile(r"^AUTO$"), box=(0.92, 0.91, 0.99, 0.97)),
    # The after-battle screens, each over a dimmed "Battle Complete", so they come before it, in the order `battle.CHAIN` presses them.
    Probe(EVENT_BONUS, title=re.compile(r"Final Rewards Earned"), box=(0.20, 0.55, 0.80, 0.63)),
    Probe(REWARD_SKIP, title=re.compile(r"^Skip"), box=(0.86, 0.03, 0.99, 0.11)),
    # The stars a first clear earned, which some battles show once the rewards are skipped.
    Probe(MISSION_RESULT, title=re.compile(r"MISSION|RESULT"), box=(0.30, 0.28, 0.70, 0.39)),
    Probe(BATTLE_DONE, title=re.compile(r"^Battle Complete$"), box=(0.03, 0.02, 0.37, 0.10)),
    # The story player, known by its Menu button top right. Event Story episodes play one, and so do Story battles before and after the fight.
    Probe(STORY, title=re.compile(r"^Menu$"), box=(0.90, 0.02, 0.98, 0.09)),
    # Crafting. The three steps share the page title, so the action button names each one.
    Probe(CRAFT_LIST, title=re.compile(r"^Crafting List$"), box=(0.65, 0.20, 0.85, 0.27)),
    Probe(CRAFT_MATERIALS, title=re.compile(r"^Unlock No"), box=CRAFT_BUTTON_BOX),
    Probe(CRAFT_MAP, title=re.compile(r"^Select Node"), box=CRAFT_BUTTON_BOX),
    Probe(CRAFT_READY, title=re.compile(r"^Start Crafting"), box=CRAFT_BUTTON_BOX),
    # OCR may join the help icon on, "Club ?".
    Probe(CLUB, title=re.compile(r"^Club\b")),
    # Sweep Complete by its buttons, since a task progress banner can drop over its title. Last, so any titled screen wins.
    Probe(SWEEP_SKIP, title=re.compile(r"^Skip$"), box=SKIP_BOX),
    Probe(SWEEP_CONFIRM, title=re.compile(r"^Confirm$"), box=SUMMARY_CONFIRM_BOX),
]}
# Where to click on the lobby to open each page, in frame fractions.
ENTRY = {
    "mailbox": (0.902, 0.048),
    "tasks": (0.037, 0.340),
    "attendance": (0.174, 0.200),
    CASH_SHOP: (0.106, 0.324),
    LESSON: (0.165, 0.92),
    SHOP: (0.600, 0.92),
    CAMPAIGN: (0.94, 0.92),
    CRAFT_LIST: (0.515, 0.93),
    SOCIAL: (0.42, 0.93),
    MOMOTALK: (0.107, 0.20),
}
# The dot the lobby shows on a page's icon while that page has something to claim, by page name. Red, and on Cafe and Lesson yellow too.
BADGES = {
    CAFE_1: (0.0965, 0.946),
    LESSON: (0.1912, 0.946),
    "mailbox": (0.932, 0.024),
    "tasks": (0.058, 0.352),
    CASH_SHOP: (0.136, 0.353),
    SOCIAL: (0.455, 0.942),
    # The count badge, a red box with the unread count in it.
    MOMOTALK: (0.116, 0.150),
}
# The house icon in every sub-page header. One click goes straight back to the lobby.
HOME = (0.966, 0.033)
# The Back arrow, top left of a sub-page.
BACK = (0.043, 0.05)
# Campaign and the pages under it, each of which `BACK` takes one step closer to Campaign.
CAMPAIGN_PAGES = {CAMPAIGN, EVENT, TACTICAL, MISSION_AREA, BOUNTY_SELECT, SCRIMMAGE_SELECT, COMMISSIONS_SELECT, STAGE_LIST}

# Popups that must stop the run rather than be tapped through. Pyroxene-spend and update prompts go here once captured.
DANGEROUS: dict[str, Probe] = {}
# Shown once per game boot. Waits look for them only until a run first reaches the lobby, in case the player left one open.
LOGIN = {probe.name: probe for probe in [
    # The title screen's Menu button. "CLICK TO START" blinks, so it cannot name the screen on every frame.
    Probe(TITLE, title=re.compile(r"^Menu$"), box=(0.0, 0.85, 0.09, 0.92)),
    Probe("notice", feature="notice_close", android_feature="notice_close_android"),
]}
# Screens the game is busy on. Checked before `PAGES`, since "Now Loading" also shows over a lobby that is not ready yet.
LOADING = {probe.name: probe for probe in [
    Probe("loading", title=re.compile(r"Loading"), box=(0.68, 0.87, 0.93, 0.98)),
    # Before the title screen, and for minutes after a patch.
    Probe("unpacking", title=re.compile(r"Unpacking|Resetting"), box=(0.0, 0.93, 0.45, 1.0)),
]}
# Dialogs a part waits for on purpose. Waits never clear one, and `go_lobby` reads the page under it, so the part that opens one closes it.
# Listed topmost first. `dialog_over` takes a dialog to cover only those listed after it, so reordering changes what a wait accepts.
DIALOGS = {probe.name: probe for probe in [
    # Over Formation, whose header still reads through its dim overlay.
    Probe(QUICK_FORMATION, title=re.compile(r"^Quick Formation$"), box=(0.38, 0.09, 0.62, 0.17)),
    # The Lobby's AP refill dialog. Above the invite dialogs, whose Confirm probe its button matches.
    Probe(AP_PURCHASE, title=re.compile(r"^Purchase AP$"), box=(0.40, 0.21, 0.60, 0.28)),
    # The Shop's purchase ("Notice") and refresh ("Guide") dialogs share their titles with other popups, so each is known by its body.
    Probe(SHOP_BUY, title=re.compile(r"purchase the selected"), box=(0.25, 0.19, 0.75, 0.27)),
    Probe(SHOP_REFRESH, title=re.compile(r"Refresh purchase"), box=(0.3, 0.31, 0.7, 0.37)),
    # The Notice once today's refreshes are used up. Above the invite dialogs, whose Confirm probe its button matches.
    Probe(SHOP_NO_REFRESH, title=re.compile(r"Cannot refresh"), box=(0.35, 0.43, 0.65, 0.50)),
    # OCR splits this title unevenly, such as "Purchase P", "Product".
    Probe(PURCHASE, title=re.compile(r"^Purchase"), box=(0.38, 0.08, 0.62, 0.15)),
    # Tactical Challenge's opponent and result dialogs, over its page. Above the invite dialogs, whose Confirm probe the result's button matches.
    # The result's title reads at y 0.20 on a WIN. A LOSE's dialog is shorter, so its box reaches lower.
    Probe(TC_RESULT, title=re.compile(r"^Battle Result$"), box=(0.40, 0.15, 0.60, 0.35)),
    Probe(TC_OPPONENT, title=re.compile(r"^Battle Opponent$"), box=(0.40, 0.10, 0.60, 0.17)),
    # The Notice Mobilize gets when the picked opponent has moved rank, over Attack Formation. Known by its body, above the invite dialogs.
    Probe(TC_RANK_CHANGED, title=re.compile(r"rank has changed"), box=(0.30, 0.39, 0.70, 0.45)),
    # A sweep's dialogs, the same for Bounty, Scrimmage and Commissions, each over the one after it. Above the invite dialogs, whose
    # Confirm probe their buttons match. The Notice is titled like the login web view, so it is known by its body.
    Probe(SWEEP_NOTICE, title=re.compile(r"to Sweep"), box=(0.30, 0.41, 0.70, 0.51)),
    Probe(SWEEP_DONE, title=re.compile(r"^Sweep Complete$"), box=(0.40, 0.11, 0.60, 0.17)),
    # Steam's OCR flips between "Mission Info" and "Mission n Info" from frame to frame.
    Probe(MISSION_INFO, title=re.compile(r"^Mission( n)? Info$"), box=MISSION_INFO_BOX),
    # An Event Story episode's dialog, over the Event page, and the story player's skip question, over the player.
    Probe(EPISODE_INFO, title=re.compile(r"^Episode Info$"), box=(0.40, 0.19, 0.60, 0.26)),
    Probe(STORY_SKIP, title=re.compile(r"Skip this story"), box=(0.35, 0.59, 0.65, 0.65)),
    # The "Skip?" Notice a tap brings up over a full-screen video, such as an event's song. Read in the quit popup's box, so it costs no OCR of its own.
    Probe(VIDEO_SKIP, title=re.compile(r"^Skip\?$"), box=(0.4, 0.43, 0.6, 0.5)),
    # The Mission area page's Multi-Sweep dialog, and the list it asks to confirm. Their Confirm and Cancel would match the invite probe.
    Probe(MULTI_SWEEP, title=re.compile(r"^Multi-Sweep$"), box=(0.40, 0.10, 0.60, 0.18)),
    Probe(SWEEP_CONTENT, title=re.compile(r"^Sweep Content$"), box=(0.40, 0.10, 0.60, 0.18)),
    # A lesson's dialogs, each over the one after it. The report is above the invite dialogs, whose Confirm probe its button matches.
    Probe(LESSON_REPORT, title=re.compile(r"^Lesson Report$"), box=(0.4, 0.16, 0.6, 0.22)),
    Probe(LOCATION_INFO, title=re.compile(r"^Location Info$"), box=(0.4, 0.13, 0.6, 0.19)),
    Probe(ALL_LOCATIONS, title=re.compile(r"^All Locations$"), box=(0.4, 0.11, 0.6, 0.17)),
    # Crafting's start Notice, above the invite dialogs, whose Confirm probe its own Confirm button matches.
    # OCR can put a stray letter inside the Notice's "Proceed with Material".
    Probe(CRAFT_NOTICE, title=re.compile(r"Proceed\b.*Material"), box=(0.30, 0.40, 0.70, 0.50)),
    # The Club Attendance Reward, over the Club page. Above the invite dialogs, whose Confirm probe its button matches.
    Probe(CLUB_REWARD, title=re.compile(r"Club Attendance"), box=(0.30, 0.19, 0.70, 0.27)),
    # The Cafe's invite flow, each over the one after it, so the topmost is named first. The invite confirm is known only by its button.
    Probe(SORT, title=re.compile(r"^Sort$"), box=(0.32, 0.26, 0.42, 0.32)),
    # The lobby window's own Sort panel, over its unread list and left of the Cafe's.
    Probe(MOMOTALK_SORT, title=re.compile(r"^Sort$"), box=(0.17, 0.29, 0.25, 0.36)),
    Probe(INVITE, title=re.compile(r"^Confirm"), box=(0.25, 0.6, 0.75, 0.88)),
    # MomoTalk opens from the Cafe and from the lobby, whose template still matches through it. The lobby window's title sits further left.
    # Its chat tab and a chat's Relationship Stories panel are named over it.
    Probe(RELATIONSHIP_STORIES, title=re.compile(r"^Relationship Stories$"), box=(0.54, 0.22, 0.75, 0.29)),
    Probe(MOMOTALK_UNREAD, title=re.compile(r"^Unread Messages"), box=(0.17, 0.22, 0.33, 0.28)),
    Probe(MOMOTALK, title=re.compile(r"^MomoTalk$"), box=(0.10, 0.10, 0.48, 0.20)),
    # The Cafe Earnings panel. Its title sits in the reward popup's box, so it costs no OCR of its own.
    Probe(EARNINGS_PANEL, title=re.compile(r"Cafe Earnings"), box=(0.25, 0.15, 0.75, 0.30)),
]}
# Popups that can show at any time, cleared on the way by every wait.
POPUPS = {probe.name: probe for probe in [
    Probe("quit", title=re.compile(r"^Quit\?$"), box=(0.4, 0.43, 0.6, 0.5)),
    Probe("menu", title=re.compile(r"^Menu Tab$"), box=(0.42, 0.22, 0.58, 0.28)),
    # The lobby with its UI hidden. Its restore button shows for a few seconds after any input, and Esc there opens Quit?.
    Probe("lobby_idle", feature="lobby_restore"),
    # A page's help slides, opened by its "?". Its pictures hold sample dialogs with a Confirm, which must never be pressed.
    Probe(FAQ, title=re.compile(r"^FAQ$"), box=(0.40, 0.15, 0.60, 0.22)),
    # Mail, tasks, attendance, shop and login rewards all show this one popup.
    Probe(REWARD, title=re.compile(r"REWARD|ACQUIRED"), box=(0.25, 0.15, 0.75, 0.30)),
    # A claim that would push a capped item, such as AP, past its limit. The claim stays where it is.
    Probe(FULL, title=re.compile(r"Insufficient inventory"), box=(0.3, 0.53, 0.7, 0.63)),
    # AP taken past its limit, by Cafe Earnings or the Free Daily Pack, and sent to the mailbox instead. Titled "Notice" like the login web
    # view, so it is known by its body in the quit popup's box, where OCR reads "as you have" and "ownershin".
    Probe(OVERFLOW, title=re.compile(r"as you have|ownersh"), box=(0.4, 0.43, 0.6, 0.5)),
    # The visitor list each Cafe shows on the way in when its visitors changed.
    Probe(GUIDE, title=re.compile(r"^Visiting Student List$"), box=(0.35, 0.32, 0.65, 0.39)),
    # The full-screen card after a lesson or a headpat, shown only when a student ranked up. Its banner sits near the bottom.
    Probe(RANK_UP, title=re.compile(r"Relationship rank up"), box=(0.25, 0.83, 0.75, 0.90)),
    # The lobby's Social menu. A popup, since the lobby template still matches through its dim overlay, so one left open would pass as the lobby.
    Probe(SOCIAL, title=re.compile(r"^Social$"), box=(0.45, 0.24, 0.65, 0.34)),
]}
