"""Open a list row marked `reorder_only` in a dialog that can only move its items, never add or remove one.

ok-script's Edit List dialog always offers Remove, and with `options_available` also an Available Options panel. A row whose list
must name every option, such as Daily Run's Run order, sets `reorder_only: True` in its `config_type` entry to get the plain dialog
with Add and Remove hidden, which leaves Move Up and Move Down.
"""

from typing import Any
from typing import Callable

from ok import Logger

from src.fixes.framework import import_ui

logger = Logger.get_logger(__name__)

# What is patched or relied on here, as `(module under ok.ui.qt, class, attribute)`. The dialog's `move_up` is what reorders.
TARGETS = [("tasks.config_form", "ConfigForm", "_create_config_widget"), ("tasks.config_editors", "ListEditor", "open_dialog"),
           ("tasks.ModifyListDialog", "ModifyListDialog", "move_up")]
# The `config_type` flag that opts a list row in.
REORDER_ONLY = "reorder_only"

# Set once the patches are in, so a second `apply` changes nothing.
_patched = False


def marking_reorder_only(original: Callable) -> Callable:
    """Wrap `ConfigForm._create_config_widget` so a row built from a `reorder_only` type carries the flag, which it never sees itself.

    Args:
        original: The unbound `_create_config_widget` being replaced.

    Returns:
        The replacement.
    """
    def _create_config_widget(self, key: str, value: Any) -> Any:
        """Build the row, then copy the flag onto it.

        Args:
            self: The settings card building the row.
            key: The row's config key.
            value: The row's saved value.

        Returns:
            The row.
        """
        widget = original(self, key, value)
        the_type = (self.config_type or {}).get(key)
        if isinstance(the_type, dict) and the_type.get(REORDER_ONLY):
            widget.reorder_only = True
        return widget

    return _create_config_widget


def reordering_only(original: Callable, dialog_class: type) -> Callable:
    """Wrap `ListEditor.open_dialog` so a `reorder_only` row opens the plain dialog with Add and Remove hidden.

    Args:
        original: The unbound `open_dialog` being replaced.
        dialog_class: ok-script's `ModifyListDialog`.

    Returns:
        The replacement.
    """
    def open_dialog(self):
        """Open the reorder-only dialog for a flagged row, or the usual one otherwise.

        Args:
            self: The list row whose Modify button was clicked.
        """
        if not getattr(self, "reorder_only", False):
            original(self)
            return
        # Without `options_available` the dialog shows the saved names as they are, which suits names already in English.
        dialog = dialog_class(self.config.get(self.key), self.window())
        for button in (getattr(dialog, "add_button", None), getattr(dialog, "remove_button", None)):
            if button is not None:
                button.hide()
        dialog.list_modified.connect(self._list_modified)
        dialog.exec()

    return open_dialog


def apply():
    """Patch the settings form and list rows so a `reorder_only` row opens a dialog that can only reorder."""
    global _patched
    if _patched:
        return
    config_form = import_ui("tasks.config_form", "ConfigForm")
    list_editor = import_ui("tasks.config_editors", "ListEditor")
    dialog_class = import_ui("tasks.ModifyListDialog", "ModifyListDialog")
    if config_form is None or list_editor is None or dialog_class is None:
        logger.warning("list rows have changed shape, leaving the Run order dialog as ok-script draws it")
        return
    config_form._create_config_widget = marking_reorder_only(config_form._create_config_widget)
    list_editor.open_dialog = reordering_only(list_editor.open_dialog, dialog_class)
    _patched = True
