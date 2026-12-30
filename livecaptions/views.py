"""The main page, the page with the recent lines, and the small window shown while listening."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QTextBlockFormat, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QTextEdit, QVBoxLayout, QWidget

from . import theme
from .widgets import (CONTENT, Bars, BigButton, Choice, IconButton, InfoButton, Note, Picture,
                      Preview, Switch, TitleBar, as_page, label, page_layout, round_corners,
                      set_up_controls)


def _row(*widgets):
    row = QHBoxLayout()
    row.setSpacing(8)
    for widget in widgets[:-1]:
        row.addWidget(widget)
    row.addStretch()
    row.addWidget(widgets[-1])
    return row


class PurposePicker(QWidget):
    """What the captions are for. Custom shows the choices that the others make by themselves."""

    changed = Signal()

    PURPOSES = {"videos": ("Videos and music", "Most accurate. Words appear a little later."),
                "calls": ("Live calls", "Words appear sooner. Good when people switch language."),
                "custom": ("Custom", "Your own choices.")}
    ENGINES = {"accurate": "Most accurate", "balanced": "Balanced", "light": "Light"}
    SPEEDS = {"accurate": "More accurate", "faster": "Faster"}

    def __init__(self, settings):
        super().__init__()
        self._settings = settings
        self._group = QButtonGroup(self)  # only one of them can be chosen
        self.buttons = {}
        buttons = QHBoxLayout()
        buttons.setSpacing(7)
        for purpose, (words, _) in self.PURPOSES.items():
            button = QPushButton(words, checkable=True)
            button.setObjectName("purpose")
            button.setFixedHeight(38)
            button.clicked.connect(lambda _, purpose=purpose: self._choose(purpose))
            self._group.addButton(button)
            self.buttons[purpose] = button
            buttons.addWidget(button, 1)
        self._about = label("", "muted")

        self.engine = self._choice("Engine", self.ENGINES)
        self.speed = self._choice("Speed", self.SPEEDS)
        self.music = Switch("Music mode", settings.music)
        self.music.clicked.connect(self._on_custom)
        self._custom = QWidget()
        custom = QVBoxLayout(self._custom)
        custom.setContentsMargins(0, 0, 0, 0)
        custom.addLayout(_row(label("Engine"), InfoButton(
            "Balanced is quicker. Light is for weaker computers"), self.engine))
        custom.addLayout(_row(label("Speed"), InfoButton(
            "Faster uses more of the graphics card"), self.speed))
        custom.addLayout(_row(label("Music mode"), InfoButton(
            "Improves captions when the music is loud"), self.music))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(label("What are you captioning?"))
        layout.addLayout(buttons)
        layout.addWidget(self._about)
        layout.addWidget(self._custom)
        self._show_values()

    def _choice(self, words, options):
        choice = Choice(words, plain=True)
        for value, name in options.items():
            choice.addItem(name, value)
        choice.activated.connect(self._on_custom)
        return choice

    def _choose(self, purpose):
        if purpose != self._settings.purpose:
            self._settings.choose(purpose)
            self._show_values()
            self.changed.emit()

    def _on_custom(self):
        self._settings.engine = self.engine.currentData()
        self._settings.speed = self.speed.currentData()
        self._settings.music = self.music.isChecked()
        self.changed.emit()

    def _show_values(self):
        purpose = self._settings.purpose
        self.buttons[purpose].setChecked(True)
        self._about.setText(self.PURPOSES[purpose][1])
        self._custom.setVisible(purpose == "custom")
        self.layout().activate()  # the window takes its height from this at once
        self.engine.setCurrentIndex(self.engine.findData(self._settings.engine))
        self.speed.setCurrentIndex(self.speed.findData(self._settings.speed))
        self.music.setChecked(self._settings.music)


class HomePage(QWidget):
    def __init__(self, settings, box, wallpaper, language, on_start, on_folder, on_settings,
                 on_minimize, on_close):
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
        self.purpose = PurposePicker(settings)
        layout.addWidget(self.purpose)
        layout.addLayout(_row(label("Language"), language))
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
