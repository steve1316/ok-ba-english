"""Give a list row's Edit List dialog a line of help at the top, and let its chosen list be reordered by dragging.

ok-script's Edit List dialog has no room for help, and its chosen list only moves with Move Up and Move Down. A row sets `list_help`
in its `config_type` entry, such as Daily Run's Run order, to get the help above the two panels and drag-to-reorder on the right.
"""

from typing import Any
from typing import Callable

from PySide6.QtWidgets import QAbstractItemView
from ok import Logger

from src.fixes.framework import import_ui

logger = Logger.get_logger(__name__)

# What is patched or relied on here, as `(module under ok.ui.qt, class, attribute)`. A drag calls the dialog's `update_list_actions`
# so Move Up and Move Down follow the moved row.
TARGETS = [("tasks.config_form", "ConfigForm", "_create_config_widget"), ("tasks.config_editors", "ListEditor", "open_dialog"),
           ("tasks.ModifyListDialog", "ModifyListDialog", "update_list_actions"), ("kit.labels", "Label", "setText")]
# The `config_type` key that opts a list row in, holding the help text.
LIST_HELP = "list_help"

# Set once the patches are in, so a second `apply` changes nothing.
_patched = False


def marking_list_help(original: Callable) -> Callable:
    """Wrap `ConfigForm._create_config_widget` so a row built from a type with `list_help` carries the help, which it never sees itself.

    Args:
        original: The unbound `_create_config_widget` being replaced.

    Returns:
        The replacement.
    """
    def _create_config_widget(self, key: str, value: Any) -> Any:
        """Build the row, then copy the help onto it.

        Args:
            self: The settings card building the row.
            key: The row's config key.
            value: The row's saved value.

        Returns:
            The row.
        """
        widget = original(self, key, value)
        the_type = (self.config_type or {}).get(key)
        if isinstance(the_type, dict) and the_type.get(LIST_HELP):
            widget.list_help = the_type[LIST_HELP]
        return widget

    return _create_config_widget


def explaining(original: Callable, dialog_class: type, label_class: type) -> Callable:
    """Wrap `ListEditor.open_dialog` so a row with help opens the same dialog with the help on top and a draggable chosen list.

    Args:
        original: The unbound `open_dialog` being replaced.
        dialog_class: ok-script's `ModifyListDialog`.
        label_class: ok-script's kit `Label`.

    Returns:
        The replacement.
    """
    def open_dialog(self):
        """Open the dialog with help and dragging for a row with help, or the usual one otherwise.

        Args:
            self: The list row whose Modify button was clicked.
        """
        help_text = getattr(self, "list_help", "")
        if not help_text:
            original(self)
            return
        dialog = dialog_class(self.config.get(self.key), self.window(), options_available=self.options_available,
                              allow_duplication=self.allow_duplication)
        try:
            dialog.body.insertWidget(0, label_class(help_text, "caption", dialog.panel, word_wrap=True))
            dialog.list_widget.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
            dialog.list_widget.model().rowsMoved.connect(dialog.update_list_actions)
        except AttributeError as error:
            logger.warning(f"the Edit List dialog has changed shape, opening it without help or dragging: {error}")
        dialog.list_modified.connect(self._list_modified)
        dialog.exec()

    return open_dialog


def apply():
    """Patch the settings form and list rows so a row with `list_help` opens an Edit List dialog with help and dragging."""
    global _patched
    if _patched:
        return
    config_form = import_ui("tasks.config_form", "ConfigForm")
    list_editor = import_ui("tasks.config_editors", "ListEditor")
    dialog_class = import_ui("tasks.ModifyListDialog", "ModifyListDialog")
    label_class = import_ui("kit.labels", "Label")
    if None in (config_form, list_editor, dialog_class, label_class):
        logger.warning("list rows have changed shape, leaving the Edit List dialog as ok-script draws it")
        return
    config_form._create_config_widget = marking_list_help(config_form._create_config_widget)
    list_editor.open_dialog = explaining(list_editor.open_dialog, dialog_class, label_class)
    _patched = True
