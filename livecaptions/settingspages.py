"""The settings, on two pages of the app window. Every change applies at once."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (QFileDialog, QGridLayout, QHBoxLayout, QLineEdit, QPushButton,
                               QSlider, QVBoxLayout, QWidget)

from . import theme
from .hotkey import ALT, CONTROL, SHIFT, WINDOWS, is_usable, shortcut_name
from .widgets import Choice, IconButton, Preview, Switch, TitleBar, as_page, label

LABELS = 176  # width of the column on the left


class HotkeyField(QLineEdit):
    """Click it, then press the new shortcut."""

    pressed = Signal(tuple)
    listening = Signal(bool)  # the current shortcut must be off meanwhile, or it would act

    def __init__(self):
        super().__init__(readOnly=True)
        self.setFocusPolicy(Qt.ClickFocus)

    def keyPressEvent(self, event):
        held = event.modifiers()
        modifiers = sum(code for code, flag in ((CONTROL, Qt.ControlModifier), (ALT, Qt.AltModifier),
                                                (SHIFT, Qt.ShiftModifier), (WINDOWS, Qt.MetaModifier))
                        if held & flag)
        if event.key() not in (Qt.Key_Control, Qt.Key_Alt, Qt.Key_Shift, Qt.Key_Meta, Qt.Key_AltGr):
            self.pressed.emit((modifiers, event.nativeVirtualKey()))

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.listening.emit(True)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.listening.emit(False)


class _Page(QWidget):
    """A page with a back arrow, whose controls change `settings` and then emit `changed`."""

    changed = Signal()

    def __init__(self, title, settings, on_back, on_minimize, on_close):
        super().__init__()
        as_page(self)
        self._settings = settings
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(18, 6, 18, 14)
        self._layout.setSpacing(12)
        self._layout.addWidget(TitleBar(IconButton("back", "Back", on_back, 16, 24), title,
                                        IconButton("minimize", "Minimize", on_minimize),
                                        IconButton("close", "Quit", on_close)))

    def _set(self, **values):
        for name, value in values.items():
            setattr(self._settings, name, value)
        self.show_values()
        self.changed.emit()

    def show_values(self):
        raise NotImplementedError


class SettingsPage(_Page):
    """`box` is the caption box. It shows a sample on the screen while the settings are open."""

    PLACES = {"top": "Top of the screen", "bottom": "Bottom of the screen",
              "left": "Left side of the screen", "right": "Right side of the screen"}

    def __init__(self, settings, box, wallpaper, output, on_more, on_back, on_minimize,
                 on_close):
        super().__init__("Settings", settings, on_back, on_minimize, on_close)
        self._preview = Preview(settings, box, wallpaper, draggable=True)
        self._preview.setToolTip("Drag the caption to where you want it.")
        self._preview.dragged.connect(lambda x, y: self._set(position=box.place_at(x, y)))

        self._text_size = QSlider(Qt.Horizontal, minimum=16, maximum=60, value=settings.text_size)
        self._text_size.setAccessibleName("Text size")
        self._text_size.valueChanged.connect(lambda value: self._set(text_size=value))
        small, large = label("A"), label("A")
        small.setStyleSheet("font-size: 12px; font-weight: 400;")
        large.setStyleSheet("font-size: 20px; font-weight: 400;")
        size = QHBoxLayout()
        size.setSpacing(10)
        size.addWidget(small)
        size.addWidget(self._text_size, 1)
        size.addWidget(large)

        self._places = {}
        places = QHBoxLayout()
        places.setSpacing(7)
        for place, words in self.PLACES.items():
            button = QPushButton(checkable=True, toolTip=words, accessibleName=words)
            button.setObjectName("place")
            button.setFixedHeight(38)
            button.setIconSize(QSize(24, 24))
            button.clicked.connect(lambda _, place=place: self._set(position=place))
            self._places[place] = button
            places.addWidget(button, 1)

        rows = QGridLayout()
        rows.setColumnMinimumWidth(0, LABELS)
        rows.setColumnStretch(1, 1)
        rows.setHorizontalSpacing(0)
        rows.setVerticalSpacing(12)
        rows.addWidget(label("Text size"), 0, 0)
        rows.addLayout(size, 0, 1)
        rows.addWidget(label("Position"), 1, 0)
        rows.addLayout(places, 1, 1)
        rows.addWidget(label("Listen to"), 2, 0)
        rows.addWidget(output, 2, 1)

        more = QPushButton("More settings")
        more.setObjectName("row")
        more.setFixedHeight(34)
        more.setLayoutDirection(Qt.LeftToRight)
        arrow = QHBoxLayout(more)
        arrow.setContentsMargins(0, 0, 8, 0)
        arrow.addStretch()
        picture = label("")
        picture.setPixmap(theme.icon("forward", size=16).pixmap(16, 16))
        picture.setAttribute(Qt.WA_TransparentForMouseEvents)
        arrow.addWidget(picture)
        more.clicked.connect(on_more)
        self.status = label("", "muted")

        self._layout.addWidget(self._preview, 1)
        self._layout.addLayout(rows)
        self._layout.addWidget(more)
        self._layout.addWidget(self.status)
        self.show_values()

    def show_values(self):
        for place, button in self._places.items():
            chosen = self._settings.position == place
            button.setChecked(chosen)
            button.setIcon(theme.icon(place, theme.INK if chosen else theme.SOFT, 24))
        self._preview.update()


class MorePage(_Page):
    """`is_free(shortcut)` says whether no other app has that shortcut.
    `pause_hotkey(on)` turns the current one off, or back on.
    """

    def __init__(self, settings, is_free, pause_hotkey, on_back, on_minimize, on_close):
        super().__init__("More settings", settings, on_back, on_minimize, on_close)
        self._is_free = is_free

        self._darkness = QSlider(Qt.Horizontal, minimum=0, maximum=100, value=settings.darkness)
        self._darkness.setAccessibleName("Box darkness")
        self._darkness_label = label("", "muted")
        self._darkness_label.setFixedWidth(38)
        self._darkness_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._darkness.valueChanged.connect(lambda value: self._set(darkness=value))
        darkness = QHBoxLayout()
        darkness.addWidget(self._darkness, 1)
        darkness.addWidget(self._darkness_label)

        self._speed = Choice("Caption speed")
        self._speed.addItem("More accurate", "accurate")
        self._speed.addItem("Faster", "faster")
        self._speed.setCurrentIndex(self._speed.findData(settings.speed))
        self._speed.setToolTip("Faster shows words a little sooner and uses more of the graphics "
                               "card. It makes no difference to saved text, or while Music mode "
                               "is on.")
        self._speed.activated.connect(lambda: self._set(speed=self._speed.currentData()))

        self._save_text = Switch("Save captions", settings.save_text)
        self._save_text.toggled.connect(lambda on: self._set(save_text=on))
        self._save_srt = Switch("Save subtitles", settings.save_srt)
        self._save_srt.toggled.connect(lambda on: self._set(save_srt=on))

        self._folder = QLineEdit(readOnly=True)
        self._folder.setAccessibleName("Folder for saved captions")
        choose = QPushButton("Choose…")
        choose.clicked.connect(self._choose_folder)
        folder = QHBoxLayout()
        folder.setSpacing(8)
        folder.addWidget(self._folder, 1)
        folder.addWidget(choose)

        self._hotkey = HotkeyField()
        self._hotkey.setAccessibleName("Shortcut that hides and shows everything")
        self._hotkey.listening.connect(pause_hotkey)
        self._hotkey.listening.connect(self._on_listening)
        self._hotkey.pressed.connect(self._on_hotkey)
        self._hotkey_note = label("", "muted", wordWrap=True)
        self._hotkey_note.setMinimumHeight(34)
        self._hotkey_note.setAlignment(Qt.AlignTop)

        rows = QGridLayout()
        rows.setColumnMinimumWidth(0, LABELS)
        rows.setColumnStretch(1, 1)
        rows.setHorizontalSpacing(0)
        rows.setVerticalSpacing(6)
        row = 0
        for title, control, note in (
                ("Box darkness", darkness, None),
                ("Caption speed", self._speed, None),
                ("Save captions", self._save_text, "A text file (.txt) with times."),
                ("Save subtitles", self._save_srt, "An .srt file for video players."),
                ("Folder", folder, "A new folder is used the next time you start captions."),
                ("Hide and show", self._hotkey, self._hotkey_note)):
            rows.addWidget(label(title), row, 0)
            if isinstance(control, QHBoxLayout):
                rows.addLayout(control, row, 1)
            elif isinstance(control, Switch):
                rows.addWidget(control, row, 1, Qt.AlignRight)
            else:
                rows.addWidget(control, row, 1)
            if isinstance(control, Switch):  # the note fits beside it
                rows.addWidget(label(note, "muted"), row, 1, Qt.AlignLeft | Qt.AlignVCenter)
            elif note:
                row += 1
                rows.addWidget(label(note, "muted") if isinstance(note, str) else note, row, 1)
            rows.setRowMinimumHeight(row + 1, 10)
            row += 2
        self._layout.addLayout(rows)
        self._layout.addStretch()
        self.show_values()

    def show_values(self):
        self._darkness_label.setText(f"{self._settings.darkness}%")
        self._folder.setText(self._settings.folder)
        self._folder.setToolTip(self._settings.folder)
        self._hotkey.setText(shortcut_name(self._settings.hotkey))
        self._hotkey_note.setText("Click the shortcut to change it. Other apps cannot use it "
                                  "while this one is running.")

    def _choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Save captions in", self._settings.folder)
        if folder:
            self._set(folder=folder)

    def _on_listening(self, on):
        if on:
            self._hotkey_note.setText("Press the new shortcut now.")
        else:
            self.show_values()

    def _on_hotkey(self, shortcut):
        if not is_usable(shortcut):
            self._hotkey_note.setText("Use Ctrl or Alt with a letter, number or arrow, or a key "
                                      "from F1 to F24.")
        elif self._is_free(shortcut):
            self._set(hotkey=shortcut)
            self._hotkey.clearFocus()  # turns the new shortcut on
            self._hotkey_note.setText(f"{shortcut_name(shortcut)} now hides and shows everything.")
        else:
            self._hotkey_note.setText(f"Another app is using {shortcut_name(shortcut)}. "
                                      "Try a different one.")
