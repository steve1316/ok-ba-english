"""Serve a debug run's frame, OCR and input on localhost for `scripts/ba_mcp.py`.

Each command that touches the game runs as an ok-script executor job, so it lands on the bot's own thread between
tasks and never races one. Adapted from ok-czn-english's bridge. `apply()` starts it on a debug run only.
"""

import base64
import http.server
import json
import re
import threading
import time
from typing import Any
from typing import Callable

import cv2
from PySide6.QtCore import QTimer

from ok import BaseTask
from ok import Logger
from ok import og

from src.fixes.framework import import_ui

logger = Logger.get_logger(__name__)

# Loopback only, so nothing off this machine can reach it. `scripts/ba_mcp.py` carries the same address.
HOST = "127.0.0.1"
PORT = 47823
# Seconds a command waits for its executor job. A running one-time task holds the executor until it ends.
ACTION_TIMEOUT = 20
# Seconds the bot waits after a remote input before the next frame is read.
AFTER_INPUT = 1
# JPEG quality for frames sent out. A 1080p frame comes to ~0.3 MB.
QUALITY = 90
# The functions a request may name, so a path can never reach anything else in the module.
COMMANDS = ("ping", "status", "connect", "screenshot", "texts", "click", "swipe", "scroll", "press_key", "settings", "set_setting", "set_running")
# Seconds since the last request before the title bar stops saying the MCP bridge is connected.
STALE = 15
# How often, in milliseconds, the title bar is brought up to date.
TITLE_CHECK = 2000
# Most bytes a request's body may have, so a huge Content-Length cannot hold the handler.
BODY_LIMIT = 1 << 20
# Seconds between wheel notches. Notches sent back to back merge into one.
WHEEL_GAP = 0.1
# Caps on one scroll and one key hold, so a single command always ends inside `ACTION_TIMEOUT`.
MAX_NOTCHES = 20
MAX_HOLD = 5

# `time.monotonic()` of the last request, from the MCP bridge's pings or a tool call.
_last_contact = None
_patched = False


class Remote(http.server.BaseHTTPRequestHandler):
    """Answer `POST /<command>` with a JSON body of keyword arguments, replying `{"ok", "result" | "error"}`."""

    def do_POST(self):
        """Run one command and reply with its result, or with the error it raised. A request a web page could have sent is refused first."""
        global _last_contact
        body = b""
        refusal = self.length_refusal()
        if refusal is None:
            # Read before any reply: body bytes arriving after the socket closes make Windows reset the connection.
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            refusal = self.refusal()
        if refusal is not None:
            status_code, message = refusal
            self.reply(status_code, message.encode("utf-8"), "text/plain; charset=utf-8")
            return
        _last_contact = time.monotonic()
        name = self.path.strip("/")
        try:
            if not switched_on():
                raise PermissionError("the Enable MCP Server switch is off")
            if name not in COMMANDS:
                raise KeyError(f"unknown command {name!r}, expected one of {', '.join(COMMANDS)}")
            reply = {"ok": True, "result": globals()[name](**json.loads(body or b"{}"))}
        except Exception as error:
            reply = {"ok": False, "error": f"{type(error).__name__}: {error}"}
        self.reply(200, json.dumps(reply, ensure_ascii=False, default=str).encode("utf-8"), "application/json; charset=utf-8")

    def refusal(self) -> tuple[int, str] | None:
        """Refuse a request that did not come from a tool on this machine, such as a web page or a DNS-rebound name.

        Returns:
            `(status, message)` to reply with, or None to serve the request.
        """
        port = self.server.server_address[1]
        host = (self.headers.get("Host") or "").lower()
        if host not in (f"{HOST}:{port}", f"localhost:{port}"):
            return 403, f"refused: Host {host!r} is not {HOST}:{port} or localhost:{port}"
        if "Origin" in self.headers:
            return 403, "refused: the request came from a web page"
        if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
            return 415, "refused: send the body as Content-Type application/json"
        return None

    def length_refusal(self) -> tuple[int, str] | None:
        """Refuse a body that cannot be read by its Content-Length.

        Returns:
            `(status, message)` to reply with, or None to read the body.
        """
        if "Transfer-Encoding" in self.headers:
            return 411, "refused: send the body with a Content-Length, not chunked"
        length = (self.headers.get("Content-Length") or "0").strip()
        if not length.isdecimal():
            return 400, f"refused: Content-Length {length[:32]!r} is not a number of bytes"
        if len(length) > len(str(BODY_LIMIT)) or int(length) > BODY_LIMIT:
            return 413, f"refused: the body is over {BODY_LIMIT} bytes"
        return None

    def reply(self, status_code: int, data: bytes, content_type: str):
        """Send one complete response.

        Args:
            status_code: The HTTP status code from `do_POST`.
            data: The body, already encoded.
            content_type: The body's Content-Type header.
        """
        self.send_response(status_code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format: str, *args: Any):
        """Keep each request out of the console.

        Args:
            format: The format string `http.server` passes in.
            *args: Its arguments.
        """


def _executor() -> Any:
    """Return ok-script's task executor.

    Returns:
        The `TaskExecutor` the app built.

    Raises:
        RuntimeError: The executor has not been built yet.
    """
    if og.executor is None:
        raise RuntimeError("the task executor has not started")
    return og.executor


def _task(name: str) -> BaseTask:
    """Find a registered task by its class name.

    Args:
        name: The class name a request gave, such as `DailyRunTask`.

    Returns:
        The registered task instance.

    Raises:
        KeyError: No task has that name.
    """
    task = _executor().get_task_by_class_name(name)
    if task is None:
        raise KeyError(f"no task named {name!r}")
    return task


def _hands() -> BaseTask:
    """Pick a registered task to call `click`, `ocr` and friends through. Every task shares the same executor and device.

    Returns:
        The first registered task.

    Raises:
        RuntimeError: No task is registered.
    """
    tasks = _executor().get_all_tasks()
    if not tasks:
        raise RuntimeError("no task is registered to act through")
    return tasks[0]


def on_bot_thread(action: Callable[[BaseTask], Any]) -> Any:
    """Connect the device if needed, then run an action as an executor job and wait for it.

    Args:
        action: Takes the task from `_hands` and acts through it.

    Returns:
        What `action` returned.

    Raises:
        TimeoutError: The job did not finish in `ACTION_TIMEOUT` seconds, usually because a one-time task holds the executor.
    """
    task = _hands()

    def run() -> Any:
        """Connect if needed, then act.

        Returns:
            What `action` returned.
        """
        _ensure_device()
        return action(task)

    job = _executor().submit(run, name="bridge")
    try:
        return job.future.result(ACTION_TIMEOUT)
    except TimeoutError:
        job.cancel()
        raise TimeoutError(f"the executor did not run the job in {ACTION_TIMEOUT}s - a task is probably running")


def _ensure_device():
    """Connect the selected device if capture is not running yet, the way the Start button would, without launching the game.

    Raises:
        RuntimeError: No device is selected, the game is not running, or it could not be connected.
    """
    if _executor().connected():
        return
    og.device_manager.do_refresh(True)
    device = og.device_manager.get_preferred_device()
    if device is None:
        raise RuntimeError("no device selected - pick the game window or emulator in the GUI")
    # `start_device` launches a device that is not running. The Start button skips it when `start_exe` is off, so the bridge refuses instead.
    if not device["connected"] and not og.app.start_controller.start_exe:
        raise RuntimeError("the game or its emulator is not running - start it, then connect again")
    if not og.app.start_controller.start_device(initial_refresh_done=True):
        raise RuntimeError("the selected device could not be connected - see the app log")


def ping() -> None:
    """Do nothing. Serving the request is what marks the MCP helper as alive, and `status` would also try to reconnect a closed emulator."""


def status() -> dict:
    """Report the running task, whether capture is connected, and which tasks are switched on.

    Returns:
        `running`, `connected`, `paused` and an `enabled` map by task class name.
    """
    executor = _executor()
    current = executor.current_task
    return {
        "running": type(current).__name__ if current is not None else None,
        "connected": executor.connected(),
        "paused": bool(executor.paused),
        "enabled": {type(task).__name__: task.enabled for task in executor.get_all_tasks()},
    }


def connect() -> dict:
    """Connect the selected device on the bot's thread, then report status.

    Connecting captures a check frame, and ok-script's BitBlt capture then works only on the thread that took it.
    When already connected it skips the job, which a running task would block.

    Returns:
        The same map as `status`.
    """
    if not _executor().connected():
        on_bot_thread(lambda task: None)
    return status()


def screenshot() -> dict:
    """Capture a fresh frame. While a task holds the executor, use its last frame instead.

    Returns:
        `jpeg` as base64, plus the frame's `width` and `height` in pixels.

    Raises:
        RuntimeError: Nothing has been captured yet.
    """
    try:
        frame = on_bot_thread(lambda task: task.next_frame())
    except TimeoutError:
        frame = _executor().nullable_frame()
    if frame is None:
        raise RuntimeError("no frame captured yet")
    _, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, QUALITY])
    return {"jpeg": base64.b64encode(jpeg.tobytes()).decode("ascii"), "width": frame.shape[1], "height": frame.shape[0]}


def texts(x: float = 0.0, y: float = 0.0, to_x: float = 1.0, to_y: float = 1.0, match: str | None = None) -> list[dict]:
    """OCR a fresh frame, or one region of it.

    Args:
        x: Left edge of the region, as a fraction of the frame width.
        y: Top edge of the region, as a fraction of the frame height.
        to_x: Right edge of the region, as a fraction of the frame width.
        to_y: Bottom edge of the region, as a fraction of the frame height.
        match: Optional regex from the tool call. Only boxes whose text matches it are returned.

    Returns:
        One `{text, x, y, confidence}` per box, with its centre as fractions of the frame.
    """
    pattern = re.compile(match, re.IGNORECASE) if match else None

    def read(task: BaseTask) -> list[dict]:
        """Read a fresh frame and OCR the region.

        Args:
            task: The task from `_hands`.

        Returns:
            The boxes, as `texts` describes.
        """
        task.next_frame()
        boxes = task.ocr(x, y, to_x, to_y, match=pattern)
        width, height = task.width, task.height
        return [{"text": box.name, "x": round((box.x + box.width / 2) / width, 3), "y": round((box.y + box.height / 2) / height, 3),
                 "confidence": round(box.confidence, 3)} for box in boxes]

    return on_bot_thread(read)


def _send(label: str, act: Callable[[BaseTask], Any]) -> str:
    """Log one input and run it on the bot's thread.

    Args:
        label: What the log line calls the input.
        act: Takes the task from `_hands` and sends the input.

    Returns:
        `label`, so the tool call shows what was sent.
    """
    def sending(task: BaseTask):
        """Log and send the input.

        Args:
            task: The task from `_hands`.
        """
        logger.info(f"remote {label}")
        act(task)

    on_bot_thread(sending)
    return label


def click(x: float, y: float) -> str:
    """Click a point, given as fractions of the frame.

    Args:
        x: Horizontal position, 0 to 1.
        y: Vertical position, 0 to 1.

    Returns:
        A label naming the click.

    Raises:
        ValueError: A coordinate is outside 0 to 1.
    """
    if not (0 <= x <= 1 and 0 <= y <= 1):
        raise ValueError("x and y are fractions of the frame, from 0 to 1")
    return _send(f"click at ({x:.3f}, {y:.3f})", lambda task: task.click_relative(x, y, after_sleep=AFTER_INPUT))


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
    def act(task: BaseTask):
        """Convert the fractions to pixels and swipe.

        Args:
            task: The task from `_hands`.
        """
        w, h = task.width, task.height
        task.swipe(int(from_x * w), int(from_y * h), int(to_x * w), int(to_y * h), duration=duration, after_sleep=AFTER_INPUT)

    return _send(f"swipe ({from_x:.3f}, {from_y:.3f}) -> ({to_x:.3f}, {to_y:.3f})", act)


def scroll(count: int) -> str:
    """Turn the mouse wheel over the game, which may be in the background.

    The game drops a wheel message unless it is told it is the active window first, which Genshin's `operate` does.

    Args:
        count: Wheel notches, at most `MAX_NOTCHES` either way. Positive scrolls up, negative scrolls down.

    Returns:
        A label naming the scroll.

    Raises:
        ValueError: `count` is past `MAX_NOTCHES`.
    """
    if abs(count) > MAX_NOTCHES:
        raise ValueError(f"count is at most {MAX_NOTCHES} notches either way")
    step = 1 if count > 0 else -1

    def act(task: BaseTask):
        """Post the notches one at a time inside one activate/deactivate pair.

        Args:
            task: The task from `_hands`.

        Raises:
            NotImplementedError: The interaction is not Genshin, so it has no `operate`.
            RuntimeError: A wheel post failed. `operate` logs the error and returns None instead of raising it.
        """
        hands = task.executor.interaction
        if not hasattr(hands, "operate"):
            raise NotImplementedError(f"scroll needs the Genshin interaction, not {type(hands).__name__}")
        def notches() -> bool:
            """Post each notch with a gap so the game counts them all.

            Returns:
                True once every notch was posted.
            """
            for _ in range(abs(count)):
                hands.do_post_scroll(-1, -1, step)
                task.sleep(WHEEL_GAP)
            return True

        if not hands.operate(notches):
            raise RuntimeError("the wheel did not reach the game - see the app log")
        task.sleep(AFTER_INPUT)

    return _send(f"scroll {count}", act)


def press_key(key: str, hold: float = 0.02) -> str:
    """Press a key, such as `esc`, or hold one down.

    Args:
        key: The key name ok-script sends.
        hold: Seconds the key stays down, at most `MAX_HOLD`.

    Returns:
        A label naming the key.

    Raises:
        ValueError: `hold` is past `MAX_HOLD`.
    """
    if not 0 < hold <= MAX_HOLD:
        raise ValueError(f"hold is more than 0 and at most {MAX_HOLD} seconds")
    return _send(f"key {key} for {hold}s", lambda task: task.send_key(key, down_time=hold, after_sleep=AFTER_INPUT))


def settings(task: str) -> dict:
    """Read every setting a task carries.

    Args:
        task: The task's class name.

    Returns:
        The task's settings by config key.
    """
    return dict(_task(task).config)


def set_setting(key: str, value: Any, task: str) -> Any:
    """Change one setting on a task, saved to its config file as the settings card would.

    Args:
        key: The config key.
        value: The new value, of the type the setting already holds.
        task: The task's class name.

    Returns:
        The value now stored.

    Raises:
        KeyError: The task has no such setting.
        ValueError: ok-script's validation refused the value.
    """
    config = _task(task).config
    if key not in config:
        raise KeyError(f"{task} has no setting {key!r}")
    config[key] = value
    if config[key] != value:
        raise ValueError(f"{task} refused {value!r} for {key!r}")
    logger.info(f"remote set {task} {key} = {value!r}")
    return config[key]


def set_running(task: str, running: bool) -> dict:
    """Start or stop a task, as its Start and Stop buttons would.

    Args:
        task: The task's class name, such as `DailyRunTask`.
        running: True to start it, False to stop it.

    Returns:
        The same map as `status`.
    """
    target = _task(task)
    if running:
        og.app.start_controller.start(target)
    else:
        target.disable()
        target.unpause()
    logger.info(f"remote {'start' if running else 'stop'} {task}")
    return status()


def switched_on() -> bool:
    """Whether the `Enable MCP Server` switch is on, which is to say ok-script's own server is running.

    Returns:
        True also when there is no app to ask, as in a test.
    """
    app = getattr(og, "ok", None)
    return app is None or getattr(app, "_mcp_server", None) is not None


def show_connection():
    """Add "MCP connected" to the main window's title bar while the MCP bridge is pinging."""
    main_window = import_ui("MainWindow", "MainWindow")
    if main_window is None:
        return
    original_init = main_window.__init__

    def patched_init(self: Any, *args: Any, **kwargs: Any):
        """Build the window as usual, then start a timer that keeps the title's badge current.

        Args:
            self: The `MainWindow` being built.
            *args: Passed through to the original `__init__`.
            **kwargs: Passed through to the original `__init__`.
        """
        original_init(self, *args, **kwargs)
        title = self.title_bar.title_label.text()

        def update():
            """Show or clear the badge by how recently the bridge pinged."""
            connected = switched_on() and _last_contact is not None and time.monotonic() - _last_contact < STALE
            wanted = f"{title}  MCP connected" if connected else title
            if self.title_bar.title_label.text() != wanted:
                self.title_bar.set_title(wanted)

        # Parented to the window, so it stops when the window goes.
        timer = QTimer(self)
        timer.timeout.connect(update)
        timer.start(TITLE_CHECK)

    main_window.__init__ = patched_init


def apply():
    """Serve the remote control, on a debug run only."""
    global _patched
    if _patched:
        return
    _patched = True
    if not (og.config or {}).get("debug"):
        return
    show_connection()
    try:
        server = http.server.ThreadingHTTPServer((HOST, PORT), Remote)
    except OSError as error:
        logger.warning(f"remote control could not listen on {HOST}:{PORT}: {error}")
        return
    threading.Thread(target=server.serve_forever, name="remote", daemon=True).start()
    logger.info(f"debug run, remote control listening on http://{HOST}:{PORT}")
