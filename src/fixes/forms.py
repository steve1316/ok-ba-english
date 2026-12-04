"""Give every settings row the height it needs, show a list's value under its label, and hide the China-only notifiers.

ok-script's form top-aligns its layout, which caps each row at its size hint and cuts off a description that wraps further. Its
list rows reserve a wide control column that squeezes the label, and its Notification page offers four CN messaging apps.
"""

import importlib
from typing import Any
from typing import Callable

from PySide6.QtCore import Qt

from ok import Logger
from ok import og

from src.fixes.framework import import_ui

logger = Logger.get_logger(__name__)

# What is patched here, as `(module under ok.ui.qt, class, attribute)`.
TARGETS = [("tasks.config_form", "ConfigForm", "add_buttons"), ("tasks.config_editors", "ListEditor", "__init__"),
           ("tasks.config_editors", "ListEditor", "update_value")]
# Where ok-script names its global settings. Read by name, so a rename leaves the notifiers shown rather than stopping startup.
GLOBAL_CONFIG_MODULE = "ok.util.GlobalConfig"
# The switches taken off the Settings page, as constant names in `GLOBAL_CONFIG_MODULE`, by section. A sub-setting only renders through
# its parent, so it goes too.
HIDDEN_SETTINGS = {
    "NOTIFICATION_OPTION_NAME": ("WECOM_NOTIFICATION_ENABLED", "QQ_BOT_NOTIFICATION_ENABLED", "QQ_NOTIFICATION_ENABLED", "WECHAT_NOTIFICATION_ENABLED"),
}

# Set once the patches are in, so a second `apply` changes nothing.
_patched = False


def fitting_rows(original: Callable) -> Callable:
    """Wrap `ConfigForm.add_buttons`, the form's last step before it measures itself, so each row gets its full height.

    Args:
        original: The unbound `add_buttons` being replaced.

    Returns:
        The replacement.
    """
    def add_buttons(self):
        """Drop the layout's alignment, then run the original.

        Args:
            self: The settings card being built.
        """
        # A box layout with an alignment caps each row at its size hint.
        self.viewLayout.setAlignment(Qt.AlignmentFlag(0))
        original(self)

    return add_buttons


def value_under_label(original: Callable) -> Callable:
    """Wrap `ListEditor.__init__` so the value sits under the row's text and the control column holds only the button.

    Args:
        original: The unbound `__init__` being replaced.

    Returns:
        The replacement.
    """
    def __init__(self, *args: Any, **kwargs: Any):
        """Build the row, then move its value under the label.

        Args:
            self: The list row being built.
            *args: Passed through to the original.
            **kwargs: Passed through to the original.
        """
        original(self, *args, **kwargs)
        try:
            self.control.layout().removeWidget(self.list_label)
            self._row_layout.itemAt(0).layout().addWidget(self.list_label)
        except AttributeError as error:
            logger.warning(f"list rows have changed shape, leaving the value beside its button: {error}")
            return
        self.list_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        # Green, like the other marks of what the user picked.
        self.list_label.setProperty("tone", "success")
        # `set_control` gave the holder a fixed width. With no minimum, the row's alignment shrinks it to the button.
        self.control.setMinimumWidth(0)
        self.update_value()

    return __init__


def hiding_an_empty_value(original: Callable) -> Callable:
    """Wrap `ListEditor.update_value` so an empty list leaves no blank line under the row's text.

    Args:
        original: The unbound `update_value` being replaced.

    Returns:
        The replacement.
    """
    def update_value(self):
        """Show the value, or nothing at all when the list is empty.

        Args:
            self: The list row.
        """
        original(self)
        self.list_label.setVisible(bool(self.list_label.text()))

    return update_value


def hide_settings(global_config: Any):
    """Take `HIDDEN_SETTINGS` off the Settings page and turn off any that were saved on, since nothing could turn them off afterwards.

    Args:
        global_config: The framework's global config, with its sections already registered.
    """
    try:
        names = importlib.import_module(GLOBAL_CONFIG_MODULE)
        for section_name, key_names in HIDDEN_SETTINGS.items():
            section = getattr(names, section_name)
            option, saved = global_config.config_options[section], global_config.get_config(section)
            for key in (getattr(names, key_name) for key_name in key_names):
                option.config_type.setdefault(key, {})["hidden"] = True
                if saved.get(key):
                    saved[key] = False
                    logger.info(f"turned off the hidden setting {key}")
    except (ImportError, AttributeError, KeyError) as error:
        logger.warning(f"global settings have changed shape, leaving the notifiers shown: {error}")


def apply():
    """Patch the settings form and list rows, and hide the China-only notifiers before the Settings page is built."""
    global _patched
    if _patched:
        return
    config_form = import_ui("tasks.config_form", "ConfigForm")
    if config_form is not None:
        config_form.add_buttons = fitting_rows(config_form.add_buttons)
    list_editor = import_ui("tasks.config_editors", "ListEditor")
    if list_editor is not None:
        list_editor.__init__ = value_under_label(list_editor.__init__)
        list_editor.update_value = hiding_an_empty_value(list_editor.update_value)
    hide_settings(og.global_config)
    _patched = True
