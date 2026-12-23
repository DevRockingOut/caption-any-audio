"""The settings window. Every change applies at once."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QSlider, QSpinBox, QVBoxLayout)

from .hotkey import ALT, CONTROL, SHIFT, WINDOWS, is_usable, shortcut_name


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


class SettingsWindow(QDialog):
    """Changes `settings`, then emits `changed`. Shows samples in `box` while it is open.

    `is_free(shortcut)` says whether no other app has that shortcut.
    `pause_hotkey(on)` turns the current one off, or back on.
    """

    changed = Signal()

    def __init__(self, parent, settings, box, is_free, pause_hotkey):
        super().__init__(parent)
        self.setWindowTitle("Live captions settings")
        self._settings, self._box, self._is_free = settings, box, is_free

        self._text_size = QSpinBox(minimum=16, maximum=60, suffix=" pt", value=settings.text_size)
        self._text_size.valueChanged.connect(lambda value: self._set(text_size=value))
        self._darkness = QSlider(Qt.Horizontal, minimum=0, maximum=100, value=settings.darkness)
        self._darkness_label = QLabel()
        self._darkness_label.setMinimumWidth(self.fontMetrics().horizontalAdvance("100%"))
        self._darkness.valueChanged.connect(lambda value: self._set(darkness=value))
        darkness = QHBoxLayout()
        darkness.addWidget(self._darkness, 1)
        darkness.addWidget(self._darkness_label)

        self._position = QComboBox()
        self._position.addItem("Bottom", "bottom")
        self._position.addItem("Top", "top")
        self._position.activated.connect(self._choose_position)
        self._drag = QPushButton("Drag it into place", checkable=True, autoDefault=False)
        self._drag.toggled.connect(self._set_unlocked)
        position = QHBoxLayout()
        position.addWidget(self._position, 1)
        position.addWidget(self._drag)
        box.moved.connect(self._on_moved)

        look = QFormLayout()
        look.addRow("Text size", self._text_size)
        look.addRow("Box darkness", darkness)
        look.addRow("Position", position)

        self._save_text = QCheckBox("Save captions to a text file (.txt), with times",
                                    checked=settings.save_text)
        self._save_text.toggled.connect(lambda on: self._set(save_text=on))
        self._save_srt = QCheckBox("Save subtitles for video players (.srt)",
                                   checked=settings.save_srt)
        self._save_srt.toggled.connect(lambda on: self._set(save_srt=on))
        self._folder = QLineEdit(readOnly=True)
        choose = QPushButton("Choose…", autoDefault=False)
        choose.clicked.connect(self._choose_folder)
        folder = QHBoxLayout()
        folder.addWidget(self._folder, 1)
        folder.addWidget(choose)
        folder_note = QLabel("A new folder is used the next time you press Start.")
        saving = QVBoxLayout()
        saving.addWidget(self._save_text)
        saving.addWidget(self._save_srt)
        saving.addLayout(folder)
        saving.addWidget(folder_note)

        self._speed = QComboBox()
        self._speed.addItem("More accurate", "accurate")
        self._speed.addItem("Faster", "faster")
        self._speed.setCurrentIndex(self._speed.findData(settings.speed))
        self._speed.setToolTip("Faster shows words a little sooner and uses more of the graphics "
                               "card. It makes no difference to saved text, or while Songs and loud "
                               "music is on.")
        self._speed.activated.connect(lambda: self._set(speed=self._speed.currentData()))
        self._hotkey = HotkeyField()
        self._hotkey.listening.connect(pause_hotkey)
        self._hotkey.listening.connect(self._on_listening)
        self._hotkey.pressed.connect(self._on_hotkey)
        self._hotkey_note = QLabel(wordWrap=True)
        other = QFormLayout()
        other.addRow("Caption speed", self._speed)
        other.addRow("Hide and show", self._hotkey)
        other.addRow("", self._hotkey_note)

        layout = QVBoxLayout(self)
        for title, content in (("Caption box", look), ("Saving", saving), ("Captions", other)):
            group = QGroupBox(title)
            group.setLayout(content)
            layout.addWidget(group)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.setMinimumWidth(460)
        self._show_values()

    def _set(self, **values):
        for name, value in values.items():
            setattr(self._settings, name, value)
        self._show_values()
        self.changed.emit()

    def _show_values(self):
        self._darkness_label.setText(f"{self._settings.darkness}%")
        self._folder.setText(self._settings.folder)
        self._hotkey.setText(shortcut_name(self._settings.hotkey))
        self._hotkey_note.setText("Click the shortcut to change it. Other apps cannot use it "
                                  "while this one is running.")
        dragged = isinstance(self._settings.position, dict)
        if dragged and self._position.count() == 2:
            self._position.addItem("Where I dragged it")
        elif not dragged and self._position.count() == 3:
            self._position.removeItem(2)
        self._position.setCurrentIndex(
            2 if dragged else self._position.findData(self._settings.position))

    def _choose_position(self):
        if self._position.currentData():
            self._set(position=self._position.currentData())

    def _set_unlocked(self, on):
        self._drag.setText("Done dragging" if on else "Drag it into place")
        self._box.set_unlocked(on)

    def _on_moved(self, place):
        self._set(position=place)

    def _choose_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Save captions in", self._settings.folder)
        if folder:
            self._set(folder=folder)

    def _on_listening(self, on):
        if on:
            self._hotkey_note.setText("Press the new shortcut now.")
        else:
            self._show_values()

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

    def showEvent(self, event):
        super().showEvent(event)
        self._box.set_preview(True)

    def hideEvent(self, event):
        super().hideEvent(event)
        self._drag.setChecked(False)
        self._box.set_preview(False)
