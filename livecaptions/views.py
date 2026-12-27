"""The main page, the page with the recent lines, and the small window shown while listening."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QTextBlockFormat, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QHBoxLayout, QTextEdit, QVBoxLayout, QWidget

from . import theme
from .widgets import (CONTENT, Bars, BigButton, IconButton, InfoButton, Note, Picture, Preview,
                      TitleBar, as_page, label, page_layout, round_corners, set_up_controls)


def _row(*widgets):
    row = QHBoxLayout()
    row.setSpacing(8)
    for widget in widgets[:-1]:
        row.addWidget(widget)
    row.addStretch()
    row.addWidget(widgets[-1])
    return row


class HomePage(QWidget):
    def __init__(self, settings, box, wallpaper, language, music, correct, translate,
                 on_start, on_folder, on_settings, on_minimize, on_close):
        super().__init__()
        self.preview = Preview(settings, box, wallpaper)
        self.start = BigButton("start", "Start captions", "play", on_start)
        self.note = Note("warning", CONTENT)
        self.note.hide()
        layout = page_layout(self, TitleBar(
            Picture("cc"), "Live captions",
            IconButton("page", "Open the saved captions", on_folder),
            IconButton("gear", "Settings", on_settings),
            IconButton("minimize", "Minimize", on_minimize),
            IconButton("close", "Quit", on_close)))
        layout.addWidget(self.preview)
        layout.addStretch()
        layout.addLayout(_row(label("Language"), language))
        layout.addLayout(_row(
            label("Music mode"),
            InfoButton("Improves captions when the music is loud"), music))
        layout.addLayout(_row(
            label("Correct mistakes"),
            InfoButton("Fixes misheard words using Ollama, but can guess wrong"), correct))
        layout.addLayout(_row(
            label("Translate"),
            InfoButton("English to French and French to English, using Ollama"), translate))
        layout.addSpacing(8)
        layout.addWidget(self.note)
        layout.addWidget(self.start)

    def show_note(self, words):
        self.note.setText(words)
        self.note.setVisible(bool(words))


class ListeningPage(QWidget):
    """The finished phrases, the newest one brighter than the rest."""

    def __init__(self, on_stop, on_minimize, on_close):
        super().__init__()
        self.bars = Bars()
        self._title = TitleBar(self.bars, "Live captions",
                               IconButton("minimize", "Back to the small window", on_minimize),
                               IconButton("close", "Quit", on_close))
        self.lines = QTextEdit(readOnly=True)
        self.lines.setPlaceholderText("Finished phrases appear here.")
        self.lines.document().setDocumentMargin(0)
        self.lines.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._note = Note("warning", CONTENT)
        self._note.hide()
        layout = page_layout(self, self._title)
        layout.addWidget(self.lines, 1)
        layout.addWidget(self._note)
        layout.addWidget(BigButton("stop", "Stop captions", "stop", on_stop))

    def show_state(self, listening, problem):
        self._title.title.setText("Live captions" if listening else "Live captions (paused)")
        self.bars.set_listening(listening)
        self._note.setText(problem)
        self._note.setVisible(bool(problem))

    def dim(self):
        """Make the newest line look like the earlier ones."""
        cursor = QTextCursor(self.lines.document().lastBlock())
        cursor.select(QTextCursor.BlockUnderCursor)
        cursor.mergeCharFormat(self._color(theme.MUTED))

    def add(self, words):
        bar = self.lines.verticalScrollBar()
        at_end = bar.value() >= bar.maximum() - 4  # else someone is reading earlier lines
        self.dim()
        cursor = QTextCursor(self.lines.document())
        cursor.movePosition(QTextCursor.End)
        spacing = QTextBlockFormat()
        spacing.setBottomMargin(13)
        if self.lines.document().isEmpty():
            cursor.setBlockFormat(spacing)
        else:
            cursor.insertBlock(spacing)
        cursor.insertText(words, self._color(theme.WHITE))
        if at_end:
            bar.setValue(bar.maximum())

    def update_phrase(self, original, correction, translation):
        """Correct a phrase and put its translation under it. It may not be the newest any more."""
        bar = self.lines.verticalScrollBar()
        at_end = bar.value() >= bar.maximum() - 4
        last = block = self.lines.document().lastBlock()
        while block.isValid() and block.text() != original:
            block = block.previous()
        if not block.isValid():
            return
        newest = block == last
        cursor = QTextCursor(block)
        cursor.movePosition(QTextCursor.EndOfBlock)
        if correction:
            cursor.movePosition(QTextCursor.StartOfBlock, QTextCursor.KeepAnchor)
            cursor.insertText(correction, self._color(theme.WHITE if newest else theme.MUTED))
        if translation:
            cursor.insertText("\u2028" + translation,  # a new line in the same paragraph
                              self._color(theme.YELLOW if newest else theme.MUTED))
        if at_end:
            bar.setValue(bar.maximum())

    @staticmethod
    def _color(color):
        result = QTextCharFormat()
        result.setForeground(QColor(color))
        return result


class MiniWindow(QWidget):
    """Sits in a corner, on top of other windows, while the app listens."""

    MARGIN = 24

    def __init__(self, on_enlarge, on_pause, on_close):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowMinimizeButtonHint | Qt.WindowSystemMenuHint)
        as_page(self)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle("Live captions")
        self.setFixedSize(284, 90)
        self._on_close, self._placed = on_close, False
        self._bars = Bars()
        self._status = label("Listening")
        self._pause = IconButton("pause", "Pause", on_pause)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(17, 6, 6, 10)
        layout.setSpacing(6)
        layout.addWidget(TitleBar(Picture("cc"), "Live captions",
                                  IconButton("minimize", "Minimize", self.showMinimized, 16),
                                  IconButton("enlarge", "Show the recent lines", on_enlarge, 16),
                                  name="miniTitle"))
        row = QHBoxLayout()
        row.setSpacing(7)
        row.addWidget(self._bars)
        row.addWidget(self._status, 1)
        row.addWidget(self._pause)
        layout.addLayout(row)
        set_up_controls(self)
        self.setFocus()

    def show_state(self, listening, problem, details):
        self._bars.set_listening(listening)
        self._status.setText("Cannot save yet" if problem else "Listening" if listening else "Paused")
        self._status.setToolTip(problem or details)
        if listening:
            self._pause.show_icon("pause", "Pause")
        else:
            self._pause.show_icon("play", "Resume")

    def place(self, screen):
        """Go to the top right corner of `screen`, unless it has been put somewhere already."""
        if not self._placed:
            self._placed = True
            area = screen.availableGeometry()
            self.move(area.right() - self.width() - self.MARGIN, area.top() + self.MARGIN)

    def showEvent(self, event):
        super().showEvent(event)
        round_corners(self)

    def closeEvent(self, event):
        event.accept()
        self._on_close()
