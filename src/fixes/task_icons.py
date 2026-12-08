"""The icons on the task rows, tabs and section headers, from `icons/tasks/`.

A `QIcon` passes through ok-script's icon lookup untouched. The tasks use Blue Archive art. The plain app icons are SVGs drawn
in two colours that follow the theme, since ok-script can only tint an icon one colour.
"""

from pathlib import Path

from PySide6.QtCore import QByteArray
from PySide6.QtCore import QRect
from PySide6.QtCore import QRectF
from PySide6.QtCore import QSize
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtGui import QIconEngine
from PySide6.QtGui import QImage
from PySide6.QtGui import QPainter
from PySide6.QtGui import QPixmap
from PySide6.QtSvg import QSvgRenderer

from ok import Logger

from src.fixes.framework import import_ui

logger = Logger.get_logger(__name__)

# Absolute, because the app can be started from a shortcut whose working directory is not the install folder.
ICON_DIR = Path(__file__).resolve().parents[2] / "icons" / "tasks"
# The two colours every SVG in `ICON_DIR` is drawn in. They only mark what to swap, so an SVG still previews on a dark background.
INK_PLACEHOLDER = "#FFFFFF"
KEY_PLACEHOLDER = "#4FC3FF"
# Key mark colours, by whether the theme is dark. The darker light-theme shade holds over 4.5:1 on white.
BLUE = {True: "#4FC3FF", False: "#0A6FB0"}
# ok-script's theme, or None when it has moved, in which case the tasks go without icons rather than failing to load.
theme = import_ui("kit.theme", "theme")


class TwoToneEngine(QIconEngine):
    """Draws an icon's SVG in the current theme's colours, looked up on every draw so a live theme switch reaches it."""

    def __init__(self, markup: str):
        """Keep the SVG to draw later.

        Args:
            markup: The SVG text, drawn in `INK_PLACEHOLDER` and `KEY_PLACEHOLDER`.
        """
        super().__init__()
        self.markup = markup
        # The ink and key colours `renderer` was built for, so the SVG is only re-parsed when the theme changes.
        self.colours: tuple[str, str] | None = None
        self.renderer: QSvgRenderer | None = None

    def paint(self, painter: QPainter, rect: QRect, mode: QIcon.Mode, state: QIcon.State):
        """Draw the icon.

        Args:
            painter: The painter to draw with.
            rect: The area to fill.
            mode: Ignored, as no caller draws these disabled.
            state: Ignored for the same reason.
        """
        colours = (theme.color("text").name(), BLUE[theme.is_dark()])
        if colours != self.colours:
            themed = self.markup.replace(INK_PLACEHOLDER, colours[0]).replace(KEY_PLACEHOLDER, colours[1])
            self.renderer = QSvgRenderer(QByteArray(themed.encode("ascii")))
            self.colours = colours
        self.renderer.render(painter, QRectF(rect))

    def scaledPixmap(self, size: QSize, mode: QIcon.Mode, state: QIcon.State, scale: float) -> QPixmap:
        """Draw the icon into a pixmap, which is how the task rows use it.

        Args:
            size: The size wanted, in device-independent pixels.
            mode: Passed to `paint`.
            state: Passed to `paint`.
            scale: The screen's device pixel ratio.

        Returns:
            A transparent pixmap holding the icon.
        """
        image = QImage(size * scale, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        self.paint(painter, image.rect(), mode, state)
        painter.end()
        pixmap = QPixmap.fromImage(image)
        pixmap.setDevicePixelRatio(scale)
        return pixmap

    def pixmap(self, size: QSize, mode: QIcon.Mode, state: QIcon.State) -> QPixmap:
        """Draw the icon into a pixmap at normal scale.

        Args:
            size: The size wanted.
            mode: Passed to `paint`.
            state: Passed to `paint`.

        Returns:
            A transparent pixmap holding the icon.
        """
        return self.scaledPixmap(size, mode, state, 1.0)

    def clone(self) -> "TwoToneEngine":
        """Copy the engine, which Qt asks for when a `QIcon` is detached.

        Returns:
            A new engine drawing the same icon.
        """
        return TwoToneEngine(self.markup)


def game_art(title: str) -> QIcon:
    """Load the Blue Archive art for a task or part.

    Args:
        title: The task's or part's name, whose file is that name lowercased with underscores, such as `daily_run.png`.

    Returns:
        The art, or a blank icon when there is no file for it.
    """
    path = ICON_DIR / f"{title.lower().replace(' ', '_')}.png"
    if not path.is_file():
        logger.warning(f"no art for the task icon {title}")
        return QIcon()
    return QIcon(str(path))


def two_tone(name: str) -> QIcon:
    """Load one SVG icon from `ICON_DIR`.

    Args:
        name: The file's name without `.svg`, such as `parts`.

    Returns:
        An icon that follows the theme, or a blank one when the file or the theme is missing.
    """
    if theme is None:
        return QIcon()
    try:
        return QIcon(TwoToneEngine((ICON_DIR / f"{name}.svg").read_text(encoding="ascii")))
    except OSError as error:
        logger.warning(f"could not load the task icon {name}: {error}")
        return QIcon()
