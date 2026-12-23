# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp==2.3.0"]
# ///
"""MCP server giving Claude a debug run's screen, OCR, input and task settings.

Claude Code starts this with `uv run --script` (see `.mcp.json`), so `mcp` lives in uv's own environment. Each tool
forwards to `src/bridge/remote.py`, which only a `python main_debug.py` run serves. Adapted from ok-czn-english.
"""

import base64
import contextlib
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from typing import Any

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

# Where `src/bridge/remote.py` listens.
URL = "http://127.0.0.1:47823"
# Seconds to wait for a reply. Above the remote's own 20s job wait, so its clearer error arrives first.
TIMEOUT = 35
# Seconds between pings, which keep "MCP connected" in the app's title. Below the remote's `STALE`.
HEARTBEAT = 5

server = MCPServer(
    "ba",
    instructions="Drives a running `python main_debug.py` session of the Blue Archive bot (Steam client or emulator). "
                 "Coordinates are fractions of the 16:9 game frame. Commands run between tasks, so stop a running task "
                 "before clicking through screens yourself.",
)


def call(command: str, **kwargs) -> Any:
    """Send one command to the debug run and return its result.

    Args:
        command: The remote command name, one of `remote.COMMANDS`.
        **kwargs: The command's arguments, passed through from the tool call.

    Returns:
        The command's result, decoded from JSON.

    Raises:
        ToolError: The debug run is not answering, or the command failed there.
    """
    request = urllib.request.Request(f"{URL}/{command}", data=json.dumps(kwargs).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            reply = json.load(response)
    except urllib.error.URLError as error:
        raise ToolError(f"nothing answering on {URL} - start `python main_debug.py` first ({error.reason})") from error
    if not reply["ok"]:
        raise ToolError(reply["error"])
    return reply["result"]


def ping():
    """Tell the debug run this bridge is alive, for as long as Claude Code keeps it open. Failures are ignored."""
    while True:
        with contextlib.suppress(Exception):
            call("ping")
        time.sleep(HEARTBEAT)


@server.tool()
def status() -> dict:
    """Report which task is running, whether capture is connected, and which tasks are switched on.

    Returns:
        `running`, `connected`, `paused` and an `enabled` map by task class name.
    """
    return call("status")


@server.tool()
def connect() -> dict:
    """Connect the device picked in the GUI (game window or emulator), as Start would, without running a task.

    Returns:
        The same map as `status`.
    """
    return call("connect")


@server.tool()
def screenshot() -> Image:
    """Capture a fresh game frame. While a task is running, return the frame it last read.

    Returns:
        The frame as a JPEG image.
    """
    return Image(data=base64.b64decode(call("screenshot")["jpeg"]), format="jpeg")


@server.tool()
def texts(x: float = 0.0, y: float = 0.0, to_x: float = 1.0, to_y: float = 1.0, match: str | None = None) -> list:
    """OCR a fresh frame, or one region of it given in fractions of the frame.

    Args:
        x: Left edge of the region, 0 to 1.
        y: Top edge of the region, 0 to 1.
        to_x: Right edge of the region, 0 to 1.
        to_y: Bottom edge of the region, 0 to 1.
        match: Optional regex. Only boxes whose text matches it are returned.

    Returns:
        One `{text, x, y, confidence}` per box, with its centre as fractions of the frame.
    """
    return call("texts", x=x, y=y, to_x=to_x, to_y=to_y, match=match)


@server.tool()
def click(x: float, y: float) -> str:
    """Click a point, given as fractions of the frame.

    Args:
        x: Horizontal position, 0 to 1.
        y: Vertical position, 0 to 1.

    Returns:
        A label naming the click.
    """
    return call("click", x=x, y=y)


@server.tool()
def swipe(from_x: float, from_y: float, to_x: float, to_y: float, duration: float = 0.5) -> str:
    """Swipe between two points given as fractions of the frame.

    Args:
        from_x: Start horizontal position, 0 to 1.
        from_y: Start vertical position, 0 to 1.
        to_x: End horizontal position, 0 to 1.
        to_y: End vertical position, 0 to 1.
        duration: Seconds the swipe takes.

    Returns:
        A label naming the swipe.
    """
    return call("swipe", from_x=from_x, from_y=from_y, to_x=to_x, to_y=to_y, duration=duration)


@server.tool()
def scroll(count: int) -> str:
    """Turn the mouse wheel over the game. In the Cafe, down zooms out (14 notches cross the whole range) and up zooms in.

    Args:
        count: Wheel notches, at most 20 either way. Positive scrolls up, negative scrolls down.

    Returns:
        A label naming the scroll.
    """
    return call("scroll", count=count)


@server.tool()
def press_key(key: str, hold: float = 0.02) -> str:
    """Press a key in the game, or hold one. In the Cafe, held W/A/S/D pans the camera.

    Args:
        key: The key name ok-script sends, such as `esc`.
        hold: Seconds the key stays down, at most 5. A tap moves the Cafe camera ~15 px, and 1 s pans the whole room width.

    Returns:
        A label naming the key.
    """
    return call("press_key", key=key, hold=hold)


@server.tool()
def settings(task: str) -> dict:
    """Read every setting a task carries.

    Args:
        task: The task's class name, such as `DailyRunTask`.

    Returns:
        The task's settings by config key.
    """
    return call("settings", task=task)


@server.tool()
def set_setting(key: str, value: str | int | float | bool | list[str], task: str) -> str | int | float | bool | list[str]:
    """Change one setting on a task, saved as the settings card would.

    Args:
        key: The config key, as `settings` lists it.
        value: The new value, of the type the setting already holds.
        task: The task's class name.

    Returns:
        The value now stored.
    """
    return call("set_setting", key=key, value=value, task=task)


@server.tool()
def set_running(task: str, running: bool) -> dict:
    """Start or stop a task, as its Start and Stop buttons would.

    Args:
        task: The task's class name.
        running: True to start it, False to stop it.

    Returns:
        The same map as `status`.
    """
    return call("set_running", task=task, running=running)


if __name__ == "__main__":
    threading.Thread(target=ping, name="ping", daemon=True).start()
    server.run()
    sys.exit(0)
