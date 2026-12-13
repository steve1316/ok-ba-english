<div align="center">
  <h1 align="center">
    <img src="icons/icon.png" width="200" alt="ok-ba-english logo"/>
    <br/>
    ok-ba-english
  </h1>

  <p>
    Daily automation for the Global (English) client of Blue Archive, on Steam and Android emulators. It runs your
    routine for you by reading the screen and simulating input, built on
    <a href="https://github.com/ok-oldking/ok-script">ok-script</a>.
  </p>

  <p><i>It only reads the screen and simulates input. It never reads game memory or touches game files.</i></p>
</div>

<div align="center">

![Platform](https://img.shields.io/badge/platform-Windows-blue)
[![GitHub release](https://img.shields.io/github/v/release/steve1316/ok-ba-english)](https://github.com/steve1316/ok-ba-english/releases)
[![Discord](https://img.shields.io/badge/Discord-join-5865F2?logo=discord&logoColor=white)](https://discord.gg/5Yv4kqjAbm)

</div>

> [!NOTE]
> Built for the **Global** client only, in English, on **Steam** or an **Android emulator**.

> [!CAUTION]
> A free, open-source tool for personal use. Use it at your own risk: this project is not responsible for anything that
> happens to your account.

## Quick Start

1. **Download the installer** from [Releases](https://github.com/steve1316/ok-ba-english/releases) and run it. The app
   updates itself on launch.
2. **Set up the game** in English:
   - **Steam:** 1920x1080.
   - **Emulator (MuMu):** 1920x1080 at 240 DPI.
3. **Start Blue Archive yourself.** The app takes over from the title screen or the Lobby.
4. **Pick Steam or your emulator** from the connection button at the top of the app.
5. **Open Daily Run** on the **Tasks** page and press **Run task**.

## The Tasks page

<img src="docs/images/tasks.png" alt="The Tasks page with Daily Run selected, showing its Run Order and settings" />

**Daily Run** does your whole routine. The **Single Parts** tab holds each part on its own, sharing Daily Run's
settings. The **Info** tab shows how a run is going: time elapsed, the last thing the bot did, a summary, and how each
part ended.

<img src="docs/images/single-parts.png" alt="The Single Parts tab with Cafe Headpat selected, showing its Info tab after a run" />

## What it does

| Part | Does |
| --- | --- |
| Cafe | Claims earnings, invites a student to each Cafe and pats everyone |
| Lessons | Takes lessons, favouring students under rank 20 |
| MomoTalk | Answers unread chats, skipping Relationship Stories |
| Club | Claims the attendance reward |
| Crafting | Claims finished crafts and starts new ones |
| Free Daily Pack | Takes the free Cash Shop pack |
| Bounty | Sweeps the latest stage |
| Scrimmage | Sweeps the latest stage |
| Tactical Challenge | Claims rewards and fights the weakest opponent |
| Tasks | Claims finished tasks and the daily reward |
| Mail | Claims all mail |
| Shop | Buys the items you picked |
| Buy AP | Buys AP refills with Pyroxenes |
| Mission | Sweeps a Multi-Sweep list or named stages |
| Event | Plays the event story and runs a Quest stage |
| Commissions | Sweeps the latest stage |

Shop, Buy AP, Mission, Event and Commissions are off until you add them to the Run Order.

Total Assault, Joint Firing Drill, Grand Assault and Final Restriction Release are not covered.

## Settings

**Run Order** decides what Daily Run does and when. Add a part to switch it on, list one twice to run it again, or
disable one to skip it while keeping its place. A part that fails is logged and the rest still run.

| Part | You choose |
| --- | --- |
| Cafe | Whether it runs at all |
| Bounty, Scrimmage | The location or academy |
| Commissions | The request and how many sweeps |
| Crafting | How many slots and nodes |
| Shop | Which items to buy, and Tactical Challenge shop refreshes |
| Buy AP | How many refills a day. It warns above 3, where the price goes up |
| Mission | A Multi-Sweep list, or stages picked from a list, such as `24-3` and `Hard 24-3`, each with its own runs |
| Event | Story on or off, and the Quest stage and runs |
| Tactical Challenge | How many tickets to use |

Every setting has a name and a description. The everyday ones sit at the top, and the rest fold into sections. A
**Changed** tag marks anything you moved off its default, and a folded section counts its changes. Hover a row's info
icon for its fine print.

**Notifications** can go to Windows, Discord, Telegram or email, set up on the **Notification** page.

## Troubleshooting

1. **Steam:** keep the game window uncovered. The bot borrows your mouse for each click, so it cannot run in the
   background.
2. **Clicks do nothing:** run the app as Administrator.
3. **Emulator run stops at once:** check it is at 1920x1080, 240 DPI.
4. **Antivirus:** add the install folder to your exceptions, Windows Defender included.
5. **Wrong reads:** turn off graphics card filters and sharpening, keep the game's default brightness, and close
   overlays that draw over the game.
6. **Still stuck:** check you are on the latest release, then ask on [Discord](https://discord.gg/5Yv4kqjAbm).

---

## Developer Zone

### Running from source

Use a global Python 3.12. There is no venv.

```bash
pip install -r requirements.txt

python main.py          # release mode
python main_debug.py    # debug mode, with a local control port
```

```powershell
.\run_tests.ps1         # every tests\Test*.py, each in its own process, 3 at a time
```

Tests that need a saved game frame are skipped when you do not have it. Frames are not committed.

### Layout

| Path | Holds |
| --- | --- |
| `src/tasks/` | Daily Run, the single parts and how each one plays |
| `src/fixes/` | Patches to ok-script's behavior and interface |
| `src/bridge/` | The debug mode control port |
| `assets/templates/` | Icons the bot matches on screen |
| `scripts/` | Offline tools |

### Offline tools

| Script | Does |
| --- | --- |
| `scripts/capture_window.py <name>` | Saves the game window to `captures/<name>.png` |
| `scripts/ocr_dump.py <image>` | Prints what OCR reads |
| `scripts/make_templates.py` | Cuts the icon templates |
| `scripts/ba_mcp.py` | MCP server that drives a running debug session |

### Releases

Releases are cut by hand with the **Build release on demand** workflow. Leave the version blank to use today's date.

## Credits

* [ok-script](https://github.com/ok-oldking/ok-script)
* [OnnxOCR](https://github.com/ok-oldking/OnnxOCR)
