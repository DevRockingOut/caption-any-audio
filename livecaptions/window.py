"""The app window and the tray icon. The captions themselves appear in the caption box."""

import ctypes
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont, QIcon, QPainter, QPixmap
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QHBoxLayout, QLabel, QMainWindow,
                               QMenu, QPlainTextEdit, QPushButton, QSystemTrayIcon, QVBoxLayout,
                               QWidget)

from .capture import LoopbackCapture, output_names
from .captionbox import CaptionBox
from .hotkey import Hotkey, shortcut_name
from .pipeline import Pipeline
from .recorder import Recorder
from .settings import CAPTIONS_FOLDER, SETTINGS_FILE, Settings
from .settingswindow import SettingsWindow
from .speech import SpeechDetector, Transcriber

LANGUAGES = {"Automatic": None, "English": "en", "French": "fr"}
APP_ID = "livecaptions-7fabdfac"
SW_HIDE, SW_SHOWNA = 0, 8


def app_icon():
    picture = QPixmap(64, 64)
    picture.fill(Qt.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.white)
    painter.setBrush(Qt.black)
    painter.drawRoundedRect(1, 9, 62, 46, 8, 8)
    font = QFont("Segoe UI", weight=QFont.Bold)
    font.setPixelSize(34)
    painter.setFont(font)
    painter.drawText(picture.rect(), Qt.AlignCenter, "CC")
    painter.end()
    return QIcon(picture)


class Signals(QObject):
    """Carries results from the other threads to the window."""

    loaded = Signal(object, object)
    text = Signal(str, bool)
    delay = Signal(float)
    error = Signal(str)
    hotkey = Signal()


class Window(QMainWindow):
    def __init__(self, settings_file=SETTINGS_FILE):
        super().__init__()
        self._settings_file = settings_file
        self.settings = Settings.load(settings_file)
        self.setWindowTitle("Live captions")
        self.resize(920, 520)
        self._detector = self._transcriber = None
        self._capture = self._pipeline = self._recorder = None
        self._longest_delay = 0.0

        self._language = QComboBox()
        for name, code in LANGUAGES.items():
            self._language.addItem(name, code)
        self._language.setCurrentIndex(self._language.findData(self.settings.language))
        self._language.activated.connect(self._save_choices)
        self._output = QComboBox()
        self._output.activated.connect(self._save_choices)
        self._music = QCheckBox("Songs and loud music", checked=self.settings.music)
        self._music.setToolTip("Also captions singing, auto-tune and voices under loud music. "
                               "It may write a few words that nobody said.")
        self._music.toggled.connect(self._save_choices)
        folder_button = QPushButton("Saved captions")
        folder_button.clicked.connect(self._open_folder)
        settings_button = QPushButton("Settings")
        settings_button.clicked.connect(self._open_settings)
        self._button = QPushButton("Start", enabled=False)
        self._button.clicked.connect(self._toggle)
        controls = QHBoxLayout()
        controls.addWidget(QLabel("Language"))
        controls.addWidget(self._language)
        controls.addWidget(QLabel("Listen to"))
        controls.addWidget(self._output, 1)
        controls.addWidget(self._music)
        controls.addWidget(folder_button)
        controls.addWidget(settings_button)
        controls.addWidget(self._button)

        self._transcript = QPlainTextEdit(readOnly=True)
        self._transcript.setPlaceholderText("Finished phrases appear here.")
        self._transcript.setStyleSheet("font-size: 17px;")

        layout = QVBoxLayout()
        layout.addLayout(controls)
        layout.addWidget(self._transcript, 1)
        body = QWidget()
        body.setLayout(layout)
        self.setCentralWidget(body)

        self._signals = Signals()
        self._signals.loaded.connect(self._on_loaded)
        self._signals.text.connect(self._on_text)
        self._signals.delay.connect(self._on_delay)
        self._signals.error.connect(self._on_error)
        self._signals.hotkey.connect(self._toggle_hidden)
        self._regular_check = QTimer(self, interval=1000)
        self._regular_check.timeout.connect(self._check)
        self._regular_check.start()
        self._save_settings_soon = QTimer(self, singleShot=True, interval=500)
        self._save_settings_soon.timeout.connect(self._save_settings)

        self._saving_problem = QLabel()
        self._hotkey_note = QLabel()
        self._delay = QLabel()
        for label in (self._saving_problem, self._hotkey_note, self._delay):
            self.statusBar().addPermanentWidget(label)

        self._box = CaptionBox(self, self.settings)
        self._hidden = False
        self._hotkey = None
        self._add_tray_icon()
        self._pause_hotkey(False)
        self._settings_window = SettingsWindow(self, self.settings, self._box,
                                               self._is_free, self._pause_hotkey)
        self._settings_window.changed.connect(self._on_settings_changed)

        self._list_outputs()
        self.statusBar().showMessage("Loading the speech model. This can take up to 20 seconds.")
        threading.Thread(target=self._load, daemon=True).start()

    def _add_tray_icon(self):
        menu = QMenu(self)
        self._tray_start = menu.addAction("Start", self._toggle)
        self._tray_start.setEnabled(False)
        self._tray_hide = menu.addAction(self._hide_label(), self._toggle_hidden)
        menu.addAction("Open window", self.open)
        menu.addAction("Settings", self._open_settings)
        menu.addAction("Open captions folder", self._open_folder)
        menu.addSeparator()
        menu.addAction("Quit", self.close)
        self._tray = QSystemTrayIcon(self.windowIcon(), self, toolTip="Live captions")
        self._tray.setContextMenu(menu)
        self._tray.activated.connect(
            lambda reason: reason == QSystemTrayIcon.Trigger and self.open())
        self._tray.show()

    def _hide_label(self):
        return ("Show" if self._hidden else "Hide") + " everything" + (
            "\t" + shortcut_name(self.settings.hotkey) if self._hotkey and self._hotkey.works else "")

    def _toggle_hidden(self):
        """Hide or show the window and the caption box. Captioning carries on."""
        self._hidden = not self._hidden
        if self._hidden:
            self._settings_window.close()
        # Not setVisible: this one keeps the window minimized or maximized if it was, and
        # does not take the keyboard away from the app in front.
        ctypes.windll.user32.ShowWindow(wintypes.HWND(int(self.winId())),
                                        SW_HIDE if self._hidden else SW_SHOWNA)
        self._box.conceal(self._hidden)
        self._tray_hide.setText(self._hide_label())

    def open(self):
        """Bring the window to the front."""
        if self._hidden:
            self._toggle_hidden()
        self.setWindowState(self.windowState() & ~Qt.WindowMinimized)
        self.raise_()
        self.activateWindow()

    def _open_settings(self):
        self.open()
        self._settings_window.show()
        self._settings_window.activateWindow()

    def _open_folder(self):
        folder = Path(self.settings.folder)
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            self.statusBar().showMessage(f"Could not open {folder}. {error.strerror}")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _save_choices(self):
        """Remember what is chosen in this window."""
        self.settings.language = self._language.currentData()
        self.settings.output = self._output.currentData()
        self.settings.music = self._music.isChecked()
        self._on_settings_changed()

    def _on_settings_changed(self):
        self._box.apply_settings()
        self._tray_hide.setText(self._hide_label())
        self._apply_to_models()
        if self._recorder:
            self._recorder.save_text = self.settings.save_text
            self._recorder.save_srt = self.settings.save_srt
        self._save_settings_soon.start()

    def _save_settings(self):
        self._save_settings_soon.stop()
        try:
            self.settings.save(self._settings_file)
        except OSError as error:
            self.statusBar().showMessage(f"Could not save the settings. {error.strerror}")

    def _is_free(self, shortcut):
        test = Hotkey(shortcut, lambda: None)
        test.stop()
        return test.works

    def _pause_hotkey(self, paused):
        if self._hotkey:
            self._hotkey.stop()
        self._hotkey = None if paused else Hotkey(self.settings.hotkey, self._signals.hotkey.emit)
        taken = self._hotkey and not self._hotkey.works
        self._hotkey_note.setText(f"Another app is using {shortcut_name(self.settings.hotkey)}. "
                                  "Pick another shortcut in Settings." if taken else "")
        self._tray_hide.setText(self._hide_label())

    def _list_outputs(self):
        chosen = self.settings.output
        self._output.clear()
        self._output.addItem("Automatic (the output Windows is using)", None)
        for name in output_names():
            self._output.addItem(name.removesuffix(" [Loopback]"), name)
        self._output.setCurrentIndex(max(0, self._output.findData(chosen)))

    def _load(self):
        try:
            self._signals.loaded.emit(SpeechDetector(), Transcriber())
        except Exception as error:
            self._signals.error.emit(f"Could not load the model. {type(error).__name__}: {error}")

    def _on_loaded(self, detector, transcriber):
        self._detector, self._transcriber = detector, transcriber
        self._apply_to_models()
        self._button.setEnabled(True)
        self._tray_start.setEnabled(True)
        self.statusBar().showMessage(
            f"Ready, running on {transcriber.device}. Press Start, then play a video.")

    def _apply_to_models(self):
        if self._detector:
            self._detector.music = self._transcriber.music = self.settings.music
            self._transcriber.speed = self.settings.speed

    def _toggle(self):
        if self._pipeline:
            self._stop()
            self.statusBar().showMessage("Stopped.")
        else:
            self._start()

    def _start(self):
        try:
            self._capture = LoopbackCapture(self._output.currentData())
        except Exception as error:
            self._list_outputs()
            self._on_error(f"Could not capture sound. {error}")
            return
        self._detector.reset()
        self._transcriber.language = self._language.currentData()
        if self._recorder:
            self._recorder.rescue(CAPTIONS_FOLDER)
        self._recorder = Recorder(self.settings.folder, time.monotonic(),
                                  self.settings.save_text, self.settings.save_srt)
        # Phrases go straight to the file, so none is lost if this window is busy or closing.
        self._pipeline = Pipeline(self._capture, self._detector, self._transcriber,
                                  self._signals.text.emit, self._recorder.add,
                                  self._signals.delay.emit, self._signals.error.emit)
        self._pipeline.start()
        self._longest_delay = 0.0
        self._delay.clear()
        self._button.setText("Stop")
        self._tray_start.setText("Stop")
        self._language.setEnabled(False)
        self._output.setEnabled(False)
        self.statusBar().showMessage(
            f"Listening to {self._capture.name.removesuffix(' [Loopback]')}. "
            + (f"Saving to {self._recorder.name}" if self.settings.save_text or self.settings.save_srt
               else "Saving is off."))

    def _stop(self):
        if not self._pipeline:
            return
        self._capture.close()
        self._pipeline.stop()
        self._pipeline.join()
        self._capture = self._pipeline = None
        self._button.setText("Start")
        self._tray_start.setText("Start")
        self._language.setEnabled(True)
        self._output.setEnabled(True)
        self._list_outputs()

    def _check(self):
        """Once a second."""
        if self._capture and not self._capture.is_connected():
            self._on_error("The sound output was disconnected. Press Start to listen again.")
        if self._recorder:
            saved = self._recorder.retry()
            self._saving_problem.setText(
                "" if saved else f"Cannot save yet, trying again. {self._recorder.problem}")

    def _on_text(self, words, is_final):
        self._box.show_text(words, is_final)
        if is_final and words:
            self._transcript.appendPlainText(words)

    def _on_delay(self, seconds):
        self._longest_delay = max(self._longest_delay, seconds)
        self._delay.setText(
            f"Delay behind the sound: {seconds:.1f} s (longest {self._longest_delay:.1f} s)")

    def _on_error(self, message):
        self._stop()
        self._box.clear()
        self.statusBar().showMessage(message)

    def closeEvent(self, event):
        self._stop()
        if self._recorder and not self._recorder.rescue(CAPTIONS_FOLDER):
            print("Captions not saved.", self._recorder.problem, file=sys.stderr)
        self._save_settings()
        self._settings_window.close()
        self._box.hide()
        self._pause_hotkey(True)
        self._tray.hide()
        event.accept()
        QApplication.quit()


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)  # hiding everything must not end the app
    app.setWindowIcon(app_icon())
    running = QLocalSocket()
    running.connectToServer(APP_ID)
    if running.waitForConnected(500):
        return 0  # the app that is already running brings its window to the front
    window = Window()
    server = QLocalServer()
    server.newConnection.connect(window.open)
    server.listen(APP_ID)
    window.show()
    return app.exec()
