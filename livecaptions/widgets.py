"""The building blocks of the windows."""

import ctypes
from ctypes import wintypes

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QIcon, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractButton, QAbstractSlider, QComboBox, QHBoxLayout, QLabel,
                               QPushButton, QSizePolicy, QStyle, QStyleOptionButton, QStylePainter,
                               QVBoxLayout, QWidget)

from . import theme
from .captionbox import CaptionBox, wrap

MARGIN = 18  # at the left and right of a page
CONTENT = 530  # the width between them
ICON_INSET = 11  # from the edge of the close button to its cross
BACK_INSET = 9  # from the edge of the back button to its arrow


def round_corners(window):
    """Windows 11 rounds the corners and adds a shadow. Earlier versions ignore this."""
    corners, rounded = 33, ctypes.c_int(2)
    ctypes.windll.dwmapi.DwmSetWindowAttribute(wintypes.HWND(int(window.winId())), corners,
                                               ctypes.byref(rounded), ctypes.sizeof(rounded))


def as_page(widget):
    """Fill the background. Taking the focus itself leaves no control outlined."""
    widget.setObjectName("page")
    widget.setAttribute(Qt.WA_StyledBackground)
    widget.setFocusPolicy(Qt.ClickFocus)


def page_layout(page, title, bottom=18):
    """Put the title bar on a page, and return the layout for what goes under it."""
    as_page(page)
    # An icon is smaller than its button. Move the first and the last one so that the icons
    # themselves, not the buttons, line up with the edges of the page.
    title.layout().setContentsMargins(MARGIN - (BACK_INSET if title.starts_with_button else 0), 6,
                                      MARGIN - ICON_INSET, 0)
    layout = QVBoxLayout(page)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(12)
    layout.addWidget(title)
    content = QVBoxLayout()
    content.setContentsMargins(MARGIN, 0, MARGIN, bottom)
    layout.addLayout(content, 1)
    return content


def set_up_controls(window):
    """Show the hand pointer over everything that can be clicked.

    Outline a control only when it is reached with the Tab key, not when it is clicked.
    """
    for kind in (QAbstractButton, QAbstractSlider, QComboBox):
        for control in window.findChildren(kind):
            control.setFocusPolicy(Qt.TabFocus)
            control.setCursor(Qt.PointingHandCursor)
            if kind is QComboBox:
                control.view().viewport().setCursor(Qt.PointingHandCursor)


def label(words, name="label", **options):
    result = QLabel(words, **options)
    result.setObjectName(name)
    return result


class Note(QLabel):
    """Text that wraps at a fixed width.

    An ordinary QLabel that wraps makes its page's height depend on the width. Qt then refuses
    to make the window lower than its tallest page, and leaves a part of that page showing.
    """

    def __init__(self, name, width):
        super().__init__(wordWrap=True)
        self.setObjectName(name)
        self.setFixedWidth(width)

    def hasHeightForWidth(self):
        return False

    def setText(self, words):
        super().setText(words)
        self.ensurePolished()
        self.setFixedHeight(self.heightForWidth(self.width()))


class IconButton(QPushButton):
    def __init__(self, name, words, on_click, size=18, side=32):
        super().__init__()
        self.setObjectName("icon")
        self.setFixedSize(side, side)
        self.setIconSize(QSize(size, size))
        self._size = size
        self.show_icon(name, words)
        self.clicked.connect(on_click)

    def show_icon(self, name, words):
        self.setIcon(theme.icon(name, size=self._size))
        self.setToolTip(words)
        self.setAccessibleName(words)


class TitleBar(QWidget):
    """Stands in for the Windows title bar. Drag it to move the window."""

    def __init__(self, first, title, *buttons, name="title"):
        super().__init__()
        self.starts_with_button = isinstance(first, IconButton)
        self.title = label(title, name)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(7)
        row.addWidget(first)
        if self.starts_with_button:
            row.addSpacing(-5)  # there is already room beside the icon
        row.addWidget(self.title, 1)
        for button in buttons:
            row.addWidget(button)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.window().windowHandle().startSystemMove()


class Picture(QWidget):
    """An icon that is not a button."""

    def __init__(self, name, size=20):
        super().__init__()
        self._name = name
        self.setFixedSize(size, size)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        theme.draw_icon(painter, self._name, theme.SOFT, self.rect())


class Bars(QWidget):
    """Yellow bars that move while the app listens, and are still and gray when paused."""

    HEIGHTS = (6, 13, 9, 15, 7, 11, 5, 14, 8, 12)

    def __init__(self):
        super().__init__()
        self.setFixedSize(20, 20)
        self._step = 0
        self._listening = False
        self._timer = QTimer(self, interval=160)
        self._timer.timeout.connect(self._advance)

    def set_listening(self, on):
        self._listening = on
        self._run()

    def _run(self):
        if self._listening and self.isVisible():
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def showEvent(self, event):
        self._run()

    def hideEvent(self, event):
        self._run()

    def _advance(self):
        self._step += 1
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(theme.YELLOW if self._listening else theme.GROOVE))
        for bar in range(5):
            height = self.HEIGHTS[(self._step + 3 * bar) % len(self.HEIGHTS)]
            painter.drawRoundedRect(QRectF(1 + 3.8 * bar, 10 - height / 2, 2.4, height), 1.2, 1.2)


class BigButton(QPushButton):
    """The wide button at the bottom. `set_busy` swaps its icon for a spinner."""

    TURNS = 12
    GAP = 11  # between the icon and the words

    def __init__(self, name, words, picture, on_click):
        super().__init__(words)
        self.setObjectName(name)
        self.setFixedHeight(46)
        self.setIconSize(QSize(16, 16))
        self._words, self._picture = words, theme.icon(picture, theme.INK, 16)
        self.setIcon(self._picture)
        self.clicked.connect(on_click)
        self._turn = 0
        self._timer = QTimer(self, interval=80)
        self._timer.timeout.connect(self._spin)

    def set_busy(self, words):
        """Show `words` and a spinner, or go back to normal if there are none."""
        self.setEnabled(not words)
        self.setText(words or self._words)
        if words:
            self._timer.start()
            self._spin()
        else:
            self._timer.stop()
            self.setIcon(self._picture)

    def _spin(self):
        self._turn = (self._turn + 1) % self.TURNS
        self.setIcon(theme.icon("spinner", theme.SOFT, 16, self._turn * 360 // self.TURNS))

    def paintEvent(self, event):
        """Center the icon and the capital letters on the same line, which Qt itself does not."""
        painter = QStylePainter(self)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        option.text, option.icon = "", QIcon()
        painter.drawControl(QStyle.CE_PushButton, option)
        metrics = QFontMetricsF(self.font())
        side = self.iconSize().width()
        left = (self.width() - side - self.GAP - metrics.horizontalAdvance(self.text())) / 2
        middle = self.height() / 2
        self.icon().paint(painter, round(left), round(middle - side / 2), side, side)
        painter.setPen(QColor(theme.INK if self.isEnabled() else theme.MUTED))
        painter.drawText(QPointF(left + side + self.GAP, middle + metrics.capHeight() / 2),
                         self.text())


class Switch(QAbstractButton):
    def __init__(self, words, checked):
        super().__init__(checkable=True, checked=checked)
        self.setAccessibleName(words)
        self.setFixedSize(46, 28)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        on = self.isChecked()
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(theme.WHITE if on else theme.GROOVE))
        painter.drawRoundedRect(QRectF(2, 2, 42, 24), 12, 12)
        painter.setBrush(QColor(theme.INK if on else theme.WHITE))
        painter.drawEllipse(QPointF(32 if on else 14, 14), 9, 9)
        if self.hasFocus():
            painter.setPen(QPen(QColor("#7aa7ff"), 1.5))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(QRectF(1, 1, 44, 26), 13, 13)


class Choice(QComboBox):
    """A list to pick from. `plain` leaves out the box around it and moves the text right."""

    def __init__(self, words, plain=False):
        super().__init__()
        self.setAccessibleName(words)
        self._plain = plain
        self.setFixedHeight(32 if plain else 38)
        self.setMinimumWidth(150)
        if not plain:
            self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)

    def wheelEvent(self, event):
        event.ignore()  # scrolling past must not change it

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        area = QRectF(self.rect())
        if not self._plain or self.hasFocus():
            painter.setPen(QPen(QColor(theme.WHITE), 1.5) if self.hasFocus() else Qt.NoPen)
            painter.setBrush(Qt.NoBrush if self._plain else QColor(
                theme.PANEL_HOVER if self.underMouse() and self.isEnabled() else theme.PANEL))
            painter.drawRoundedRect(area.adjusted(1, 1, -1, -1), 6, 6)
        color = theme.SOFT if self.isEnabled() else theme.GROOVE
        edge = 2 if self._plain else 10
        theme.draw_icon(painter, "down", color, QRectF(area.right() - edge - 14, area.center().y() - 7,
                                                       14, 14))
        text = area.adjusted(12, 0, -edge - 22, 0)
        painter.setPen(QColor(color))
        words = self.fontMetrics().elidedText(self.currentText(), Qt.ElideRight, int(text.width()))
        painter.drawText(text, Qt.AlignVCenter | (Qt.AlignRight if self._plain else Qt.AlignLeft),
                         words)


class InfoButton(QPushButton):
    """An "i" that explains something in a bubble above it when pointed at, focused or pressed."""

    GAP = 3  # between the bubble and the button

    def __init__(self, words):
        super().__init__()
        self.setObjectName("icon")
        self.setFixedSize(28, 28)
        self.setAccessibleName(words)
        self._words, self._bubble = words, None
        self.clicked.connect(self._explain)

    def _explain(self):
        page = self.parentWidget()
        while page.parentWidget() and page.objectName() != "page":
            page = page.parentWidget()
        if self._bubble is None:
            self._bubble = label(self._words, "bubble", parent=page)
            self._bubble.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._bubble.adjustSize()
        center = self.mapTo(page, self.rect().center())
        left = min(center.x() - self._bubble.width() // 2, page.width() - MARGIN - self._bubble.width())
        self._bubble.move(max(MARGIN, left), center.y() - self.height() // 2 - self.GAP
                          - self._bubble.height())
        self._bubble.raise_()
        self._bubble.show()

    def _hide(self):
        if self._bubble:
            self._bubble.hide()

    def enterEvent(self, event):
        super().enterEvent(event)
        self._explain()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self._hide()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self._explain()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self._hide()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._hide()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if self.hasFocus():
            painter.setPen(QPen(QColor(theme.WHITE), 1.5))
            painter.drawRoundedRect(QRectF(1, 1, 26, 26), 5, 5)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(theme.EDGE))
        painter.drawEllipse(QRectF(5, 5, 18, 18))
        theme.draw_icon(painter, "info", theme.SOFT, QRectF(7, 7, 14, 14))


class Preview(QWidget):
    """The desktop background with a sample caption, which can be dragged if `draggable`.

    The sample has the size, darkness and place that the caption box will have. The text is
    larger than true to scale, so that it can be read.
    """

    dragged = Signal(float, float)  # shares of the room it has to move, as in CaptionBox.shares

    SIZE = 16 / 22  # pixels here for each point on the screen
    WIDTH = CONTENT
    TALLEST = 0.7  # height as a share of the width, in case the screen is upright

    def __init__(self, settings, box, wallpaper, draggable=False):
        super().__init__()
        self._settings, self._box, self._draggable = settings, box, draggable
        self._wallpaper = wallpaper
        wallpaper.changed.connect(self.update)
        self._grabbed = None
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMouseTracking(draggable)
        self.setAccessibleName("Preview of the captions")

    def fit(self, screen):
        """Take the shape of the screen, so that places on both correspond."""
        shape = screen.geometry()
        self.setFixedHeight(round(self.WIDTH * min(shape.height() / shape.width(), self.TALLEST)))

    def showEvent(self, event):
        super().showEvent(event)
        self._wallpaper.check()

    def _font(self):
        font = QFont("Segoe UI")
        font.setPixelSize(max(1, round(self._settings.text_size * self.SIZE)))
        return font

    def _sample(self):
        """The lines, and the rectangle around them."""
        metrics = QFontMetricsF(self._font())
        margin = metrics.height() * 0.4
        grip = metrics.height() if self._draggable else 0
        length, count = self._box.shape(self._settings.position)
        widest = min(metrics.averageCharWidth() * length, self.width() * 0.94 - 2 * margin - grip)
        lines = wrap(CaptionBox.SAMPLE, widest, metrics.horizontalAdvance)[:count]
        width = max(map(metrics.horizontalAdvance, lines)) + 2 * margin + grip
        height = metrics.height() * len(lines) + margin
        x, y = self._box.shares()
        return lines, QRectF(x * (self.width() - width), y * (self.height() - height), width, height)

    def mousePressEvent(self, event):
        area = self._sample()[1]
        if self._draggable and event.button() == Qt.LeftButton and area.contains(event.position()):
            self._grabbed = event.position() - area.topLeft()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self._grabbed is None:
            if self._draggable:
                over = self._sample()[1].contains(event.position())
                self.setCursor(Qt.OpenHandCursor if over else Qt.ArrowCursor)
            return
        area = self._sample()[1]
        corner = event.position() - self._grabbed
        shares = (corner.x() / max(1, self.width() - area.width()),
                  corner.y() / max(1, self.height() - area.height()))
        self.dragged.emit(*(min(max(share, 0.0), 1.0) for share in shares))

    def mouseReleaseEvent(self, event):
        self._grabbed = None
        self.setCursor(Qt.ArrowCursor)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        frame = QPainterPath()
        frame.addRoundedRect(QRectF(self.rect()), 10, 10)
        painter.setClipPath(frame)
        self._wallpaper.draw(painter, self.rect(), self.screen())
        lines, area = self._sample()
        metrics = QFontMetricsF(self._font())
        margin = metrics.height() * 0.4
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor.fromRgbF(0, 0, 0, self._settings.darkness / 100))
        painter.drawRoundedRect(area, 5, 5)
        left = area.left() + margin
        if self._draggable:
            side = metrics.height() * 0.7
            theme.draw_icon(painter, "grip", theme.WHITE,
                            QRectF(left - side * 0.2, area.center().y() - side / 2, side, side))
            left += metrics.height()
        painter.setFont(self._font())
        shadow = metrics.height() / 25
        for color, offset in ((Qt.black, shadow), (Qt.white, 0)):
            painter.setPen(color)
            for row, line in enumerate(lines):
                painter.drawText(QPointF(left + offset, area.top() + margin / 2 + metrics.ascent()
                                         + offset + row * metrics.height()), line)
