"""The ok-script app definition for Blue Archive (Global).

One `config` dict drives both targets: the Steam client through the `windows` block and an Android emulator through
the `adb` block. Tasks read the screen in fractions of a 16:9 frame, so the same code runs on either.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# The GitHub Action stamps the release version here.
version = "dev"

config = {
    'debug': False,
    'use_gui': True,
    'config_folder': 'configs',
    'gui_icon': 'icons/icon.png',
    'gui_title': 'ok-ba-english',
    # Shown as "Start Blue Archive" on the run bar.
    'game_name': 'Blue Archive',
    'version': version,
    'my_app': ['src.globals', 'Globals'],
    'wait_until_before_delay': 0,
    'wait_until_check_delay': 0,
    'wait_until_settle_time': 0,
    'start_timeout': 120,
    'ocr': {
        'lib': 'onnxocr',
        'params': {'use_openvino': False},
    },
    'windows': {
        'exe': ['BlueArchive.exe'],
        'hwnd_class': 'UnityWndClass',
        # Players start the game themselves. On, ok-script's Start would launch it, which also needs admin rights.
        'start_exe': False,
        # The Steam client ignores a plain posted click. Genshin briefly moves the real cursor to the spot, which it accepts.
        'interaction': ['Genshin'],
        'capture_method': ['WGC', 'BitBlt_RenderFull'],
        'check_hdr': False,
        'force_no_hdr': False,
        'require_bg': True,
    },
    'adb': {
        # The Global Android client. Tasks refuse to start unless the emulator is at 1920x1080, 240 DPI.
        'packages': ['com.nexon.bluearchive'],
    },
    'supported_resolution': {
        'ratio': '16:9',
        'resize_to': [(1920, 1080), (1600, 900), (1280, 720)],
        'min_size': (1280, 720),
        'force_ratio': True,
    },
    'window_size': {
        'width': 1200,
        'height': 800,
        'min_width': 1000,
        'min_height': 600,
    },
    'links': {
        'default': {
            'github': 'https://github.com/steve1316/ok-ba-english',
            'share': 'https://github.com/steve1316/ok-ba-english/releases',
            'faq': 'https://github.com/steve1316/ok-ba-english',
        }
    },
    'screenshots_folder': 'screenshots',
    'template_matching': {
        'template_folder': str(ROOT / 'assets' / 'templates'),
        'default_horizontal_variance': 0.002,
        'default_vertical_variance': 0.002,
        'default_threshold': 0.8,
    },
    # Off for the user GUI. `main_debug.py` turns it on for the coding agent.
    'mcp': {
        'enabled': False,
        'port': 8775,
        'artifact_directory': str(ROOT / 'logs' / 'mcp'),
    },
    'onetime_tasks': [
        ['src.tasks.DailyRunTask', 'DailyRunTask'],
        ['src.tasks.single_parts', 'RunCafeEarnings'],
        ['src.tasks.single_parts', 'RunCafeInvite'],
        ['src.tasks.single_parts', 'RunCafeHeadpat'],
        ['src.tasks.single_parts', 'RunLessons'],
        ['src.tasks.single_parts', 'RunMomoTalk'],
        ['src.tasks.single_parts', 'RunClub'],
        ['src.tasks.single_parts', 'RunMail'],
        ['src.tasks.single_parts', 'RunFreeDailyPack'],
        ['src.tasks.single_parts', 'RunShop'],
        ['src.tasks.single_parts', 'RunBuyAP'],
        ['src.tasks.single_parts', 'RunMission'],
        ['src.tasks.single_parts', 'RunEvent'],
        ['src.tasks.single_parts', 'RunBounty'],
        ['src.tasks.single_parts', 'RunScrimmage'],
        ['src.tasks.single_parts', 'RunCommissions'],
        ['src.tasks.single_parts', 'RunTacticalChallenge'],
        ['src.tasks.single_parts', 'RunCrafting'],
        ['src.tasks.single_parts', 'RunTasks'],
    ],
    'trigger_tasks': [],
}
