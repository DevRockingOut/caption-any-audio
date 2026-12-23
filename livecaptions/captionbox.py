"""The black caption box that stays on top of everything else."""

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter
from PySide6.QtWidgets import QApplication, QWidget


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

    Every phrase starts on a new line and the left edge never moves, so words
    stay in place while more are added.
    """

    moved = Signal(dict)  # dragged to a new place, as kept in Settings.position

    SAMPLE = "This is how your captions will look. Et voilà en français."
    LINES = 2
    LINE_LENGTH = 45  # average characters
    LINGER = 3000  # ms on screen after the last phrase has ended
    FROM_EDGE = 0.08  # share of the screen height, clear of the player's controls
    VISIBLE = 0.4  # least darkness while it can be dragged; clicks go through a clear box
    FLAGS = (Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
             | Qt.WindowDoesNotAcceptFocus)

    def __init__(self, window, settings):
        super().__init__(None, self.FLAGS | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle("Caption box")
        self._window, self._settings = window, settings
        self._concealed = self._preview = self._unlocked = False
        self._grabbed = None  # where on the box the mouse took hold of it
        self._finished = self._live = ""
        self._lines = []
        self._silence = QTimer(self, singleShot=True, interval=self.LINGER)
        self._silence.timeout.connect(self.clear)
        self.apply_settings()

    def apply_settings(self):
        self.setFont(QFont("Segoe UI", self._settings.text_size))
        self._refresh()

    def set_preview(self, on):
        """Show a sample whenever there are no captions, so that settings can be judged."""
        self._preview = on
        self._refresh()

    def set_unlocked(self, on):
        """Let the mouse drag the box. It shows the sample meanwhile."""
        self._unlocked, self._grabbed = on, None
        self.setWindowFlags(self.FLAGS if on else self.FLAGS | Qt.WindowTransparentForInput)
        self.setCursor(Qt.SizeAllCursor if on else Qt.ArrowCursor)
        self._refresh()  # changing the flags has hidden it

    def show_text(self, words, is_final):
        if is_final:
            self._finished = words or self._finished
            self._live = ""
            self._silence.start()
        elif words:
            self._live = words
            self._silence.stop()
        self._refresh()

    def clear(self):
        self._silence.stop()
        self._finished = self._live = ""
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

    def _refresh(self):
        if self._grabbed is not None:
            return  # the mouse has it
        metrics = QFontMetricsF(self.font())
        margin = metrics.height() * 0.3
        screen = self._screen()
        widest = min(metrics.averageCharWidth() * self.LINE_LENGTH, screen.width() * 0.9 - 2 * margin)
        lines = [line for phrase in (self._finished, self._live)
                 for line in wrap(phrase, widest, metrics.horizontalAdvance)]
        if self._unlocked or self._preview and not lines:
            lines = wrap(self.SAMPLE, widest, metrics.horizontalAdvance)[:self.LINES]
        self._lines = lines[-self.LINES:]
        if self._concealed or not self._lines:
            self.hide()
            return
        width = max(map(metrics.horizontalAdvance, self._lines)) + 2 * margin
        height = metrics.height() * len(self._lines) + margin
        place = self._settings.position
        left = screen.left() + (screen.width() - widest) / 2 - margin
        top = screen.top() + screen.height() * self.FROM_EDGE
        if place == "bottom":
            top = screen.top() + screen.height() * (1 - self.FROM_EDGE) - height
        elif place != "top":
            # The bottom edge stays put. Keep the longest line on the screen.
            left = screen.left() + screen.width() * place["left"]
            left = min(left, screen.left() + screen.width() - widest - 2 * margin)
            top = max(screen.top(), screen.top() + screen.height() * place["bottom"] - height)
        self.setGeometry(round(left), round(top), round(width) + 1, round(height))
        self.update()
        self.show()
        self.raise_()  # above other windows that also stay on top

    def mousePressEvent(self, event):
        if self._unlocked and event.button() == Qt.LeftButton:
            self._grabbed = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event):
        if self._grabbed is not None:
            self.move(event.globalPosition().toPoint() - self._grabbed)

    def mouseReleaseEvent(self, event):
        if self._grabbed is None or event.button() != Qt.LeftButton:
            return
        self._grabbed = None
        box = self.geometry()
        screen = QApplication.screenAt(box.center()) or self._window.screen()
        area = screen.geometry()
        self.moved.emit({
            "screen": screen.name(),
            "left": min(max((box.left() - area.left()) / area.width(), 0), 1),
            "bottom": min(max((box.top() + box.height() - area.top()) / area.height(), 0), 1)})

    def paintEvent(self, event):
        metrics = QFontMetricsF(self.font())
        margin = metrics.height() * 0.3
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        darkness = self._settings.darkness / 100
        if self._unlocked:
            darkness = max(darkness, self.VISIBLE)
        painter.setBrush(QColor.fromRgbF(0, 0, 0, darkness))
        painter.drawRoundedRect(QRectF(self.rect()), 6, 6)
        shadow = metrics.height() / 25  # keeps the words readable when the box is nearly clear
        for color, offset in ((Qt.black, shadow), (Qt.white, 0)):
            painter.setPen(color)
            for row, line in enumerate(self._lines):
                painter.drawText(QPointF(margin + offset, margin / 2 + metrics.ascent() + offset
                                         + row * metrics.height()), line)
