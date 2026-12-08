"""Keep the device list on the PC game window, and keep its Refresh from waiting on emulators that are not running.

ok-script lists emulators above the PC window and, once the saved pick is gone, falls back to a connected emulator. The
saved PC pick names the window handle, which changes every game restart, so a running emulator kept taking over. Its
Refresh also dials every installed emulator and reads every process's command line, so each one waited seconds.
"""

from typing import Any
from typing import Callable
from typing import Iterable
from typing import Iterator

import psutil

from ok import Logger
from ok.alas.emulator_windows import Emulator
from ok.alas.emulator_windows import EmulatorManager
from ok.device.DeviceManager import DeviceManager
from ok.ui.qt.shell.connection import capture_options
from ok.ui.qt.shell.run_bar import ConnectionPill
from ok.util.window import windows_graphics_available

logger = Logger.get_logger(__name__)

# Installed emulators are reached on the loopback address. A phone on the network is not, and is always dialled.
# Windows refuses a dial to a closed loopback port only after ~2.1s, measured per closed emulator.
LOOPBACK = "127.0.0.1:"
# Where an emulator's adb port listens.
LISTEN_HOSTS = ("127.0.0.1", "0.0.0.0")

_patched = False


def listening_ports() -> set[int] | None:
    """Read which local TCP ports something is listening on (~0.5ms).

    Returns:
        The set of port numbers, or None when the port table cannot be read.
    """
    try:
        return {connection.laddr.port for connection in psutil.net_connections(kind="tcp4")
                if connection.status == psutil.CONN_LISTEN and connection.laddr.ip in LISTEN_HOSTS}
    except Exception as e:
        logger.warning(f"could not read the listening ports, so emulators are dialled as usual: {e}")
        return None


def dialling_only_listening(original: Callable) -> Callable:
    """Wrap `DeviceManager.adb_connect` so an emulator's address is dialled only while its port is listening.

    Not dialling still checks adb's own device list, so an emulator adb already holds is found.

    Args:
        original: The framework's `adb_connect`.

    Returns:
        The wrapped method.
    """
    def adb_connect(self: DeviceManager, addr: str, try_connect: bool = True) -> Any:
        """Skip the dial to a loopback emulator port nothing listens on, then connect as the framework would.

        Args:
            self: The `DeviceManager`.
            addr: The `host:port` the framework dials.
            try_connect: Whether to dial at all, from the framework's caller.

        Returns:
            What the framework's `adb_connect` returns.
        """
        if try_connect and str(addr).startswith(LOOPBACK):
            ports = listening_ports()
            port = str(addr)[len(LOOPBACK):]
            if ports is not None and port.isdigit() and int(port) not in ports:
                try_connect = False
        return original(self, addr, try_connect)

    return adb_connect


def emulator_exes(processes: Iterable[psutil.Process]) -> Iterator[str]:
    """Yield the executable of every running emulator, reading a path only for a process whose name is an emulator's.

    ok-script reads every process's command line instead, ~0.5s a Refresh on psutil 6 against ~5ms for the names.

    Args:
        processes: Processes as `psutil.process_iter(["name"])` yields them.

    Yields:
        The full path of each running emulator executable.
    """
    for process in processes:
        if not Emulator.is_emulator(process.info.get("name") or ""):
            continue
        try:
            yield process.exe()
        except Exception:
            # Gone, or not ours to read - ok-script skips those too.
            continue


def running_emulators() -> Iterator[str]:
    """Stand in for `EmulatorManager.iter_running_emulator`, which ok-script's emulator discovery calls.

    Yields:
        The full path of each running emulator executable.
    """
    yield from emulator_exes(psutil.process_iter(["name"]))


def pc_first(original: Callable) -> Callable:
    """Wrap `DeviceManager.get_devices` so the PC game window is listed first and the framework's order is kept below it.

    The dropdown and `set_preferred_device(index=...)` both read this order, so they stay in step.

    Args:
        original: The framework's `get_devices`.

    Returns:
        The wrapped method.
    """
    def get_devices(self: DeviceManager) -> list[dict]:
        """List the known devices, PC window first.

        Args:
            self: The `DeviceManager`.

        Returns:
            The framework's list, stably re-sorted.
        """
        return sorted(original(self), key=lambda device: device.get("device") != "windows")

    return get_devices


def falling_back_to_pc(original: Callable) -> Callable:
    """Wrap `DeviceManager.set_preferred_device` so a missing pick falls back to the PC window instead of an emulator.

    A pick that is still listed, or one made by index from the dropdown, is left alone.

    Args:
        original: The framework's `set_preferred_device`.

    Returns:
        The wrapped method.
    """
    def set_preferred_device(self: DeviceManager, imei: str | None = None, index: int = -1) -> Any:
        """Swap a stale pick for the PC window, then set it as the framework would.

        Args:
            self: The `DeviceManager`.
            imei: The device id the caller picked, or None for the saved one.
            index: The dropdown index the caller picked, or -1 when picking by id.

        Returns:
            What the framework's `set_preferred_device` returns.
        """
        if index == -1 and (imei or self.config.get("preferred")) not in self.device_dict:
            imei = next((device["imei"] for device in self.device_dict.values() if device.get("device") == "windows"), imei)
        return original(self, imei, index)

    return set_preferred_device


def naming_a_pc_method(original: Callable) -> Callable:
    """Wrap `DeviceManager.use_windows_capture` so the PC window's saved capture names a method this Windows can run.

    PC and emulator share the one saved value, which the run bar prints as it is. An emulator captured through its window is left alone.

    Args:
        original: The framework's `use_windows_capture`.

    Returns:
        The wrapped method.
    """
    def use_windows_capture(self: DeviceManager) -> Any:
        """Swap a capture that cannot run for the first one that can, then start capture as the framework would.

        Args:
            self: The `DeviceManager`.

        Returns:
            What the framework's `use_windows_capture` returns.
        """
        if (self.get_preferred_device() or {}).get("device") == "windows":
            usable = [name for name in self.windows_capture_config.get("capture_method", []) if name != "WGC" or windows_graphics_available()]
            if usable and self.config.get("capture") not in usable:
                self.config["capture"] = usable[0]
        return original(self)

    return use_windows_capture


def chipping_the_emulator_capture(original: Callable) -> Callable:
    """Wrap `ConnectionPill.update_from` so an emulator gets the capture chip the framework only gives the PC window.

    Args:
        original: The framework's `update_from`.

    Returns:
        The wrapped method.
    """
    def update_from(self: ConnectionPill, device_manager: DeviceManager | None):
        """Fill the pill as the framework does, then name an emulator's capture method.

        Args:
            self: The run bar's `ConnectionPill`.
            device_manager: The framework's device manager, or None before it is up.
        """
        original(self, device_manager)
        device = device_manager.get_preferred_device() if device_manager else None
        if device is None or device.get("device") != "adb":
            return
        _, index, names = capture_options(device_manager, device)
        self.capture_chip.setText(names[index])
        self.capture_chip.setVisible(True)

    return update_from


def apply():
    """List and fall back to the PC window first, dial only listening emulators, and find running ones by name."""
    global _patched
    if _patched:
        return
    DeviceManager.get_devices = pc_first(DeviceManager.get_devices)
    DeviceManager.set_preferred_device = falling_back_to_pc(DeviceManager.set_preferred_device)
    DeviceManager.adb_connect = dialling_only_listening(DeviceManager.adb_connect)
    DeviceManager.use_windows_capture = naming_a_pc_method(DeviceManager.use_windows_capture)
    EmulatorManager.iter_running_emulator = staticmethod(running_emulators)
    ConnectionPill.update_from = chipping_the_emulator_capture(ConnectionPill.update_from)
    _patched = True
    logger.info("PC window listed first and used when the saved pick is gone, emulators dialled only while listening")
