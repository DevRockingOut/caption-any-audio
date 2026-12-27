"""The black caption box that stays on top of everything else."""

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from . import theme


def wrap(words, width, measure):
    """Split text into lines no wider than `width`. Only ordinary spaces can break."""
    lines = []
    for word in words.split(" "):
        if lines and measure(f"{lines[-1]} {word}") <= width:
            lines[-1] += f" {word}"
        elif word:
            lines.append(word)
    return lines


class CaptionBox(QWidget):
    """Shows the newest two lines, by default near the bottom of the screen that `window` is on.

    At the left or right side of the screen the lines are shorter, and there are four. Every
    phrase starts on a new line. The box does not get narrower until it goes away, so words
    move as little as possible while more are added.

    A translation goes above those lines, in yellow, and stays until the next one replaces it.
    """

    SAMPLE = "This is how your captions will look."
    SHAPE = 45, 2  # average characters in a line, and lines
    SIDE_SHAPE = 26, 4
    LINGER = 3000  # ms on screen after the last phrase has ended
    FROM_EDGE = 0.08  # share of the screen height, clear of the player's controls
    FROM_SIDE = 0.03  # share of the screen width
    FLAGS = (Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
             | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)

    def __init__(self, window, settings):
        super().__init__(None, self.FLAGS)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle("Caption box")
        self._window, self._settings = window, settings
        self._concealed = self._preview = False
        self._finished = self._live = self._translation = ""
        self._lines = []
        self._translated = 0  # how many of the lines, from the top, are a translation
        self._width = 0  # the widest the box has been since it appeared
        self._silence = QTimer(self, singleShot=True, interval=self.LINGER)
        self._silence.timeout.connect(self.clear)
        self.apply_settings()

    def apply_settings(self):
        # Not setFont: the app's style sheet would override it.
        self._font = QFont("Segoe UI", self._settings.text_size)
        self._width = 0
        self._refresh()

    def set_preview(self, on):
        """Show a sample whenever there are no captions, so that settings can be judged."""
        self._preview = on
        self._refresh()

    def follow(self, window):
        """Appear on the screen that `window` is on from now on."""
        self._window = window
        self._refresh()

    def show_text(self, words, is_final):
        if is_final:
            self._finished = words or self._finished
            self._live = ""
            self._silence.start()
        elif words:
            self._live = words
            self._silence.stop()
        self._refresh()

    def correct(self, original, words):
        """Replace a finished phrase, if it is still here."""
        if self._finished == original:
            self._finished = words
            self._refresh()

    def show_translation(self, words):
        self._translation = words
        if words and not self._live:
            self._silence.start()  # leave time to read it
        self._refresh()

    def clear(self):
        self._silence.stop()
        self._finished = self._live = self._translation = ""
        self._width = 0
        self._refresh()

    def conceal(self, concealed):
        """Keep the box off the screen, whatever is said."""
        self._concealed = concealed
        self._refresh()

    def _screen(self):
        """The screen the box was dragged to if it is still there, else the app window's."""
        place = self._settings.position
        chosen = [screen for screen in QApplication.screens()
                  if isinstance(place, dict) and screen.name() == place["screen"]]
        return (chosen[0] if chosen else self._window.screen()).geometry()

    def shape(self, place):
        """The length of a line in average characters, and the number of lines."""
        return self.SIDE_SHAPE if place in ("left", "right") else self.SHAPE

    def _room(self, place, screen):
        """The widest a line can be, the space around the text, and the size of a full box."""
        metrics = QFontMetricsF(self._font)
        margin = metrics.height() * 0.3
        length, count = self.shape(place)
        widest = min(metrics.averageCharWidth() * length, screen.width() * 0.9 - 2 * margin)
        return widest, margin, widest + 2 * margin, metrics.height() * count + margin

    def _corner(self, screen):
        """Where on the screen the top left corner of a full box goes."""
        place = self._settings.position
        _, _, width, height = self._room(place, screen)
        if isinstance(place, dict):
            return (max(0, min(screen.width() * place["left"], screen.width() - width)),
                    max(0, screen.height() * place["bottom"] - height))
        side = screen.width() * self.FROM_SIDE
        left = {"left": side, "right": screen.width() - side - width}.get(
            place, (screen.width() - width) / 2)
        top = {"top": screen.height() * self.FROM_EDGE,
               "bottom": screen.height() * (1 - self.FROM_EDGE) - height}.get(
            place, (screen.height() - height) / 2)
        return left, top

    def shares(self):
        """How far right and down a full box is, as shares (0 to 1) of the room it has to move."""
        screen = self._screen()
        _, _, width, height = self._room(self._settings.position, screen)
        left, top = self._corner(screen)
        return (min(1.0, left / max(1, screen.width() - width)),
                min(1.0, top / max(1, screen.height() - height)))

    def place_at(self, across, down):
        """The Settings.position that has these shares, on the screen the app window is on."""
        screen = self._window.screen()
        area = screen.geometry()
        _, _, width, height = self._room(None, area)
        return {"screen": screen.name(),
                "left": min(1.0, across * max(0, area.width() - width) / area.width()),
                "bottom": min(1.0, (down * max(0, area.height() - height) + height) / area.height())}

    def _refresh(self):
        screen = self._screen()
        place = self._settings.position
        widest, margin, _, _ = self._room(place, screen)
        metrics = QFontMetricsF(self._font)
        lines = [line for phrase in (self._finished, self._live)
                 for line in wrap(phrase, widest, metrics.horizontalAdvance)]
        if self._preview and not lines:
            lines = wrap(self.SAMPLE, widest, metrics.horizontalAdvance)
        count = self.shape(place)[1]
        translation = wrap(self._translation, widest, metrics.horizontalAdvance)[-count:]
        self._translated = len(translation)
        self._lines = translation + lines[-count:]
        if self._concealed or not self._lines:
            self.hide()
            return
        width = max(map(metrics.horizontalAdvance, self._lines)) + 2 * margin
        width, height = math.ceil(width), round(metrics.height() * len(self._lines) + margin)
        if self._finished or self._live or self._translation:
            self._width = width = max(width, self._width)
        # The same shares of the room as the preview uses, so that both look alike.
        across, down = self.shares()
        left = across * max(0, screen.width() - width)
        top = down * max(0, screen.height() - height)
        if place == "top":  # keep the edge itself still when a line is added
            top = screen.height() * self.FROM_EDGE
        elif place == "bottom":
            top = screen.height() * (1 - self.FROM_EDGE) - height
        self.setGeometry(round(screen.left() + left), round(screen.top() + top),
                         width, height)
        self.update()
        self.show()
        self.raise_()  # above other windows that also stay on top

    def paintEvent(self, event):
        metrics = QFontMetricsF(self._font)
        margin = metrics.height() * 0.3
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setFont(self._font)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor.fromRgbF(0, 0, 0, self._settings.darkness / 100))
        painter.drawRoundedRect(QRectF(self.rect()), 6, 6)
        shadow = metrics.height() / 25  # keeps the words readable when the box is nearly clear
        for color, offset in ((Qt.black, shadow), (Qt.white, 0)):
            for row, line in enumerate(self._lines):
                painter.setPen(QColor(theme.YELLOW) if row < self._translated and not offset
                               else color)
                painter.drawText(QPointF(margin + offset, margin / 2 + metrics.ascent() + offset
                                         + row * metrics.height()), line)
