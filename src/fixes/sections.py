"""Group a task's settings rows under collapsible headers, each counting its changed rows, with the ungrouped rows above them.

ok-script lays a task's settings out as one flat list. A task opts in with `config_sections`, a list of header title -> keys, and
its card gets the headers, the Changed pills and info icons from `row_hints.py`. The Settings page has no task and is left alone.
"""

from dataclasses import dataclass
from dataclasses import field
from functools import partial

from PySide6.QtCore import QSize
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QHBoxLayout
from PySide6.QtWidgets import QLabel
from PySide6.QtWidgets import QWidget

from ok import Logger
from ok import og
from ok.ui.qt.kit.buttons import Button
from ok.ui.qt.kit.labels import Label

from src.fixes import row_hints
from src.fixes.framework import import_ui

logger = Logger.get_logger(__name__)

# The mixin's private re-layout, name-mangled. Reset Config and any sub-config switch run it.
APPLY_VISIBILITY = "_ConfigContentMixin__apply_sub_config_visibility"
# What is patched here, as `(module under ok.ui.qt, class, attribute)`.
TARGETS = [("tasks.config_form", "ConfigForm", "add_buttons"), ("tasks.config_form", "ConfigContentMixin", APPLY_VISIBILITY)]
# Shown in green after a header's title while some of its rows differ from their defaults. `{}` is how many.
CHANGED = "{} changed"
# Where a card keeps its built sections, as a list of `Section`.
SECTIONS_ATTR = "_ba_sections"
# A header's chevron while its section is open and while it is folded.
OPEN_ICON, FOLDED_ICON = "chevron-down", "chevron-right"
# The side of the art on a header, and its place in the button's layout: after the chevron, before the title.
ART_SIZE, ART_INDEX = 18, 2
# Set once the patches are in, so a second `apply` changes nothing.
_patched = False


@dataclass
class Section:
    """One header and the rows it folds away on a single card."""

    # The title from the task's `config_sections`.
    title: str
    # The row widget holding the button, placed directly above the section's first row.
    header: QWidget
    # The chevron button the user clicks, whose icon shows the open state.
    button: Button
    # The green count of changed rows beside the button, hidden while there are none.
    count: Label
    # The settings row widgets under this header, in display order.
    rows: list = field(default_factory=list)
    # Whether the rows are shown. Starts open, since a short form does not need folding.
    expanded: bool = True


def _build_header(title: str, art: QIcon) -> tuple[QWidget, Button, Label]:
    """Build a header row with a chevron button that toggles its section and a count of its changed rows.

    Args:
        title: The section title from the task's `config_sections`.
        art: The section's icon from the task's `config_section_icons`, blank when it has none.

    Returns:
        A `(header, button, count)` triple.
    """
    header = QWidget()
    layout = QHBoxLayout(header)
    # The button's own padding already spaces the count from the title.
    layout.setSpacing(0)
    button = Button(og.app.tr(title), OPEN_ICON, "subtle")
    if not art.isNull():
        # The button's one icon slot holds the chevron, so the art is a label of its own inside it.
        picture = QLabel(button)
        picture.setPixmap(art.pixmap(QSize(ART_SIZE, ART_SIZE), button.devicePixelRatioF()))
        picture.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        button.layout().insertWidget(ART_INDEX, picture)
    count = Label("", parent=header)
    count.setProperty("tone", "success")
    count.hide()
    layout.addWidget(button)
    layout.addWidget(count)
    layout.addStretch(1)
    return header, button, count


def _update_count(card: QWidget, section: Section):
    """Update a header's count of rows that differ from the task's defaults.

    Args:
        card: The settings card holding the section.
        section: The `Section` whose count is updated.
    """
    changed = sum(1 for row in section.rows if row_hints.changed(card, row.key))
    section.count.setText(f"· {og.app.tr(CHANGED).format(changed)}")
    section.count.setVisible(bool(changed))


def _show_state(section: Section):
    """Show or hide a section's rows and point its chevron to match `expanded`.

    Args:
        section: The `Section` to update.
    """
    section.button.set_icon(OPEN_ICON if section.expanded else FOLDED_ICON)
    for row in section.rows:
        row.setVisible(section.expanded)


def on_change(card: QWidget, *_):
    """Bring the header counts and Changed pills up to date after a value on the card changes.

    Args:
        card: The settings card whose row just changed.
    """
    for section in getattr(card, SECTIONS_ATTR, ()):
        _update_count(card, section)
    row_hints.refresh(card)
    card._adjust_config_content_size()


def toggle(card: QWidget, section: Section, *_):
    """Open a folded section or fold an open one.

    Args:
        card: The card holding the section.
        section: The `Section` whose header was clicked.
    """
    section.expanded = not section.expanded
    _show_state(section)
    card._adjust_config_content_size()


def place_sections(card: QWidget):
    """Put each section's header and rows after the ungrouped rows, then apply each section's open state.

    ok-script's re-layout pulls every row out, puts them back in `config_keys` order and shows them all, so the sections are
    re-placed and re-hidden every time it runs. The caller re-measures the card afterwards.

    Args:
        card: A settings card that has been laid out by `add_sections`.
    """
    layout = card.viewLayout
    grouped = set()
    for section in getattr(card, SECTIONS_ATTR, ()):
        grouped.update(section.rows)
        layout.removeWidget(section.header)
        for row in section.rows:
            layout.removeWidget(row)
    index = max((layout.indexOf(widget) for widget in card.config_widgets if widget not in grouped), default=-1) + 1
    for section in getattr(card, SECTIONS_ATTR, ()):
        for widget in (section.header, *section.rows):
            layout.insertWidget(index, widget)
            index += 1
        _show_state(section)
        # Reset Config lands here without a value_changed, so the counts are rebuilt with the layout.
        _update_count(card, section)
    row_hints.refresh(card)


def add_sections(card: QWidget):
    """Give a freshly built card of a task with `config_sections` its headers, Changed pills and info icons.

    Args:
        card: The card whose rows were just built, before it is measured.
    """
    task_sections = getattr(card.task, "config_sections", None)
    if not task_sections:
        return
    present = [(title, [key for key in keys if key in card.config_widget_by_key]) for title, keys in task_sections]
    grouped = [key for _, keys in present for key in keys]
    # ok-script's own re-layout follows `config_keys`, so the ungrouped rows lead it and the grouped rows trail it.
    card.config_keys[:] = [*(key for key in card.config_keys if key not in grouped), *grouped]
    art = getattr(card.task, "config_section_icons", {})
    sections = []
    for title, keys in present:
        if not keys:
            continue
        header, button, count = _build_header(title, art.get(title, QIcon()))
        section = Section(title, header, button, count, [card.config_widget_by_key[key] for key in keys])
        button.clicked.connect(partial(toggle, card, section))
        sections.append(section)
    row_hints.decorate(card, card.config_keys)
    for row in card.config_widgets:
        if hasattr(row, "value_changed"):
            row.value_changed.connect(partial(on_change, card))
    setattr(card, SECTIONS_ATTR, sections)
    place_sections(card)


def apply():
    """Hook the task settings cards so a task with `config_sections` is drawn with them."""
    global _patched
    if _patched:
        return
    form = import_ui("tasks.config_form", "ConfigForm")
    mixin = import_ui("tasks.config_form", "ConfigContentMixin")
    # Private and name-mangled, so looked up rather than referenced: a rename skips the patch instead of raising.
    original_apply_visibility = getattr(mixin, APPLY_VISIBILITY, None)
    if form is None or original_apply_visibility is None:
        logger.warning("settings forms have changed shape, leaving the settings ungrouped")
        return
    # On the form itself, which overrides the mixin's hook. It is the last step before the card measures itself.
    original_add_buttons = form.add_buttons

    def patched_add_buttons(self):
        """Build the sections, then ok-script's own buttons.

        Args:
            self: The settings card being built.
        """
        try:
            add_sections(self)
        except Exception as error:
            logger.warning(f"could not group the settings into sections: {error}")
        original_add_buttons(self)

    def patched_apply_visibility(self, *args):
        """Run ok-script's re-layout, then put the sections back.

        Args:
            self: The settings card being laid out again.
            *args: Whatever the signal that triggered the re-layout passed.
        """
        original_apply_visibility(self, *args)
        if not hasattr(self, SECTIONS_ATTR):
            return
        try:
            place_sections(self)
            self._adjust_config_content_size()
        except Exception as error:
            logger.warning(f"could not re-place the settings sections: {error}")

    form.add_buttons = patched_add_buttons
    setattr(mixin, APPLY_VISIBILITY, patched_apply_visibility)
    _patched = True
    logger.info("settings grouped into sections")
