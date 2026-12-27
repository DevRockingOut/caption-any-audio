"""The app window and the tray icon. The captions themselves appear in the caption box.

While the app listens, a small window takes the place of the app window until it is enlarged.
"""

import ctypes
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont, QIcon, QPainter, QPixmap
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QStackedWidget, QSystemTrayIcon

from . import theme
from .capture import LoopbackCapture, output_names
from .captionbox import CaptionBox
from .hotkey import Hotkey, shortcut_name
from .pipeline import Pipeline
from .recorder import Recorder
from .settings import CAPTIONS_FOLDER, SETTINGS_FILE, Settings
from .settingspages import MorePage, SettingsPage
from .speech import SpeechDetector, Transcriber
from .translate import Translator
from .views import HomePage, ListeningPage, MiniWindow
from .wallpaper import Wallpaper
from .widgets import Choice, Switch, round_corners, set_up_controls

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
    load_failed = Signal(str)
    text = Signal(str, bool)
    delay = Signal(float)
    error = Signal(str)
    improved = Signal(str, str, str, bool)
    translate_problem = Signal(str)
    hotkey = Signal()


class Window(QStackedWidget):
    WIDTH, LEAST_HEIGHT = 566, 532

    def __init__(self, settings_file=SETTINGS_FILE):
        super().__init__(None)
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowMinimizeButtonHint
                            | Qt.WindowSystemMenuHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating)  # open() activates it
        self.setWindowTitle("Live captions")
        self._settings_file = settings_file
        self.settings = Settings.load(settings_file)
        self._detector = self._transcriber = None
        self._loading = False
        self._starting = False  # Start was pressed and the app is not listening yet
        # A session lasts from Start to Stop. It has a pipeline except while it is paused.
        self._in_session = False
        self._capture = self._pipeline = self._recorder = None
        self._delay = self._longest_delay = 0.0
        self._message = self._hotkey_problem = self._saving_problem = ""
        self._translate_problem = ""
        self._quitting = False

        self._signals = Signals()
        self._signals.loaded.connect(self._on_loaded)
        self._signals.load_failed.connect(self._on_load_failed)
        self._signals.text.connect(self._on_text)
        self._signals.delay.connect(self._on_delay)
        self._signals.error.connect(self._on_error)
        self._signals.hotkey.connect(self._toggle_hidden)
        self._signals.improved.connect(self._on_improved)
        self._signals.translate_problem.connect(self._on_translate_problem)
        self._translator = Translator(self.settings.translate_model,
                                      self._signals.translate_problem.emit)
        self._translator.start()

        self._box = CaptionBox(self, self.settings)
        self._mini = MiniWindow(self.enlarge, self._toggle_pause, self.quit)
        self._current = self  # this window or the small one
        self._hidden = False
        self._hotkey = None
        self._add_pages()
        self._add_tray_icon()
        self._pause_hotkey(False)

        self._regular_check = QTimer(self, interval=1000)
        self._regular_check.timeout.connect(self._check)
        self._regular_check.start()
        self._save_settings_soon = QTimer(self, singleShot=True, interval=500)
        self._save_settings_soon.timeout.connect(self._save_settings)

        self._list_outputs()
        self._load_models()

    def _add_pages(self):
        self._language = Choice("Language", plain=True)
        for name, code in LANGUAGES.items():
            self._language.addItem(name, code)
        self._language.setCurrentIndex(self._language.findData(self.settings.language))
        self._language.activated.connect(self._save_choices)
        self._output = Choice("Listen to")
        self._output.activated.connect(self._save_choices)
        self._music = Switch("Music mode", self.settings.music)
        self._music.toggled.connect(self._save_choices)
        self._correct = Switch("Correct mistakes", self.settings.correct)
        self._translate = Switch("Translate", self.settings.translate)
        for switch in (self._correct, self._translate):
            switch.toggled.connect(self._on_translator_switched)

        self._wallpaper = Wallpaper()
        self._home = HomePage(self.settings, self._box, self._wallpaper, self._language, self._music,
                              self._correct, self._translate, self._begin, self._open_folder,
                              self._open_settings, self._minimize, self.quit)
        self._listening = ListeningPage(self._end, self._minimize, self.quit)
        self._settings_page = SettingsPage(
            self.settings, self._box, self._wallpaper, self._output,
            lambda: self._go(self._more_page), self._leave_settings, self._minimize, self.quit)
        self._more_page = MorePage(
            self.settings, self._is_free, self._pause_hotkey,
            lambda: self._go(self._settings_page), self._minimize, self.quit)
        for page in (self._home, self._listening, self._settings_page, self._more_page):
            self.addWidget(page)
        for page in (self._settings_page, self._more_page):
            page.changed.connect(self._on_settings_changed)
        set_up_controls(self)
        self._home.setFocus()

    def _add_tray_icon(self):
        menu = QMenu(self)
        self._tray_start = menu.addAction("Start captions", self._toggle)
        self._tray_pause = menu.addAction("Pause", self._toggle_pause)
        self._tray_hide = menu.addAction(self._hide_label(), self._toggle_hidden)
        menu.addAction("Open window", self.open)
        menu.addAction("Settings", self._open_settings)
        menu.addAction("Open captions folder", self._open_folder)
        menu.addSeparator()
        menu.addAction("Quit", self.quit)
        self._tray = QSystemTrayIcon(self.windowIcon(), self, toolTip="Live captions")
        self._tray.setContextMenu(menu)
        self._tray.activated.connect(
            lambda reason: reason == QSystemTrayIcon.Trigger and self.open())
        self._tray.show()

    # What is on the screen

    def _hide_label(self):
        return ("Show" if self._hidden else "Hide") + " everything" + (
            "\t" + shortcut_name(self.settings.hotkey) if self._hotkey and self._hotkey.works else "")

    def _toggle_hidden(self):
        """Hide or show the windows and the caption box. Captioning carries on."""
        self._hidden = not self._hidden
        if self._hidden:
            if self.currentWidget() in (self._settings_page, self._more_page):
                self._leave_settings()
            # Not setVisible: this one keeps the window minimized if it was, and does not take
            # the keyboard away from the app in front.
            self._show_natively(self._current, SW_HIDE)
        else:
            self._present()
            self._show_natively(self._current, SW_SHOWNA)
        self._box.conceal(self._hidden)
        self._tray_hide.setText(self._hide_label())

    @staticmethod
    def _show_natively(window, command):
        ctypes.windll.user32.ShowWindow(wintypes.HWND(int(window.winId())), command)

    def _switch_to(self, window):
        """Show this window or the small one instead of the other."""
        if window is not self._current:
            window.setWindowState(window.windowState() & ~Qt.WindowMinimized)
        self._current = window
        self._box.follow(window)
        if not self._hidden:  # else _toggle_hidden does it later
            self._present()

    def _present(self):
        self._fit()  # it may be on another screen now
        other = self if self._current is self._mini else self._mini
        if self._current is self._mini:
            self._mini.place(self.screen())
        self._current.show()
        other.hide()
        self._show_sample()

    def _go(self, page):
        self.setCurrentWidget(page)
        self._fit()
        page.setFocus()
        self._show_sample()

    def _fit(self):
        """Be as tall as the page needs."""
        for page in (self._home, self._settings_page):
            page.preview.fit(self.screen())
        layout = self.currentWidget().layout()
        layout.activate()
        self.setFixedSize(self.WIDTH, max(self.LEAST_HEIGHT, layout.totalSizeHint().height()))

    def _show_sample(self):
        """The caption box shows a sample while the settings can be seen."""
        self._box.set_preview(self.currentWidget() in (self._settings_page, self._more_page)
                              and self.isVisible() and not self.isMinimized())

    def open(self):
        """Bring the current window to the front."""
        if self._hidden:
            self._toggle_hidden()
        self._present()
        window = self._current
        window.setWindowState(window.windowState() & ~Qt.WindowMinimized)
        window.raise_()
        window.activateWindow()

    def enlarge(self):
        """From the small window to the recent lines."""
        self._go(self._listening)
        self._switch_to(self)
        self.open()

    def _minimize(self):
        if self._in_session:
            self._go(self._listening)
            self._switch_to(self._mini)
        else:
            self.showMinimized()

    def _open_settings(self):
        self._go(self._settings_page)
        self._switch_to(self)
        self.open()

    def _leave_settings(self):
        self._go(self._listening if self._in_session else self._home)

    def _show_state(self):
        """Bring every page up to date with what the app is doing."""
        running = self._pipeline is not None
        notes = [self._message, self._hotkey_problem, self._saving_problem,
                 self._translate_problem]
        self._home.show_note(" ".join(filter(None, notes)))
        self._listening.show_state(running, " ".join(
            filter(None, (self._saving_problem, self._translate_problem))))
        details = ""
        if self._capture:
            details = f"Listening to {self._capture.name.removesuffix(' [Loopback]')}. " + (
                f"Saving to {self._recorder.name}"
                if self.settings.save_text or self.settings.save_srt else "Saving is off.")
        details = " ".join(filter(None, (details, self._translate_problem)))
        self._mini.show_state(running, self._saving_problem, details)
        getting_ready = self._loading or self._starting
        self._home.start.set_busy("Getting ready…" if getting_ready else "")
        self._output.setEnabled(not self._in_session)
        self._tray_start.setText("Stop captions" if self._in_session else "Start captions")
        self._tray_start.setEnabled(not getting_ready)
        self._tray_pause.setText("Pause" if running or not self._in_session else "Resume")
        self._tray_pause.setEnabled(self._in_session)
        self._show_status()
        self._fit()

    def _show_status(self):
        words = "Loading the speech model" if self._loading else "The speech model is not loaded"
        if self._transcriber:
            words = f"Running on {self._transcriber.device}"
            if self._pipeline and self._delay:
                words += (f". Captions are {self._delay:.1f} s behind the sound"
                          f" (longest {self._longest_delay:.1f} s)")
        self._settings_page.status.setText(words)

    def _show_message(self, words):
        self._message = words
        self._show_state()

    def _open_folder(self):
        folder = Path(self.settings.folder)
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            self._show_message(f"Could not open {folder}. {error.strerror}")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _save_choices(self):
        """Remember what is chosen in this window."""
        self.settings.language = self._language.currentData()
        self.settings.output = self._output.currentData()
        self.settings.music = self._music.isChecked()
        self.settings.correct = self._correct.isChecked()
        self.settings.translate = self._translate.isChecked()
        self._on_settings_changed()

    def _on_translator_switched(self, on):
        self._save_choices()
        if on:
            self._translator.warm_up()
        else:
            self._on_translate_problem(self._translate_problem)  # it may not matter any more

    def _on_settings_changed(self):
        self._box.apply_settings()
        self._tray_hide.setText(self._hide_label())
        self._home.preview.update()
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
            self._show_message(f"Could not save the settings. {error.strerror}")

    def _is_free(self, shortcut):
        test = Hotkey(shortcut, lambda: None)
        test.stop()
        return test.works

    def _pause_hotkey(self, paused):
        if self._hotkey:
            self._hotkey.stop()
        self._hotkey = None if paused else Hotkey(self.settings.hotkey, self._signals.hotkey.emit)
        taken = self._hotkey and not self._hotkey.works
        self._hotkey_problem = (f"Another app is using {shortcut_name(self.settings.hotkey)}. "
                                "Pick another shortcut in Settings." if taken else "")
        self._tray_hide.setText(self._hide_label())
        self._show_state()

    def _list_outputs(self):
        chosen = self.settings.output
        self._output.clear()
        self._output.addItem("Automatic (the output Windows is using)", None)
        for name in output_names():
            self._output.addItem(name.removesuffix(" [Loopback]"), name)
        self._output.setCurrentIndex(max(0, self._output.findData(chosen)))

    # Listening

    def _load_models(self):
        """This can take up to 20 seconds, so it begins as soon as the app opens."""
        self._loading = True
        self._show_state()
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self):
        try:
            self._signals.loaded.emit(SpeechDetector(), Transcriber())
        except Exception as error:
            self._signals.load_failed.emit(
                f"Could not load the speech model. {type(error).__name__}: {error}")

    def _on_loaded(self, detector, transcriber):
        self._loading = False
        self._detector, self._transcriber = detector, transcriber
        self._apply_to_models()
        self._show_state()
        if self._starting:
            self._start()

    def _on_load_failed(self, message):
        self._loading = self._starting = False
        self._show_message(message)

    def _apply_to_models(self):
        if self._detector:
            self._detector.music = self._transcriber.music = self.settings.music
            self._transcriber.speed = self.settings.speed

    def _toggle(self):
        if self._in_session:
            self._end()
        else:
            self._begin()

    def _begin(self):
        """Start listening. If the models could not be loaded, try that again first."""
        if self._loading or self._starting or self._in_session:
            return
        self._starting = True
        self._show_message("")
        if self._transcriber:
            QTimer.singleShot(50, self._start)  # once the button has changed
        else:
            self._load_models()

    def _start(self):
        self._starting = False
        if self._recorder:
            self._recorder.rescue(CAPTIONS_FOLDER)
        self._recorder = Recorder(self.settings.folder, time.monotonic(),
                                  self.settings.save_text, self.settings.save_srt)
        self._delay = self._longest_delay = 0.0
        if self.settings.correct or self.settings.translate:
            self._translator.warm_up()
        if self._listen():
            self._in_session = True
            self._listening.dim()  # what is there is from the last session
            self._go(self._listening)
            self._switch_to(self._mini)
            self._show_state()

    def _listen(self):
        """Start hearing and captioning. Returns False if there is no sound to capture."""
        try:
            self._capture = LoopbackCapture(self._output.currentData())
        except Exception as error:
            self._on_error(f"Could not capture sound. {error}")
            return False
        self._detector.reset()
        self._transcriber.language = self._language.currentData()
        # Phrases go straight to the file, so none is lost if this window is busy or closing.
        self._pipeline = Pipeline(self._capture, self._detector, self._transcriber,
                                  self._signals.text.emit, self._on_phrase,
                                  self._signals.delay.emit, self._signals.error.emit)
        self._pipeline.start()
        return True

    def _stop_listening(self):
        """Finish the current phrase and stop hearing."""
        if self._pipeline:
            self._capture.close()
            self._pipeline.stop()
            self._pipeline.join()
            self._capture = self._pipeline = None

    def _toggle_pause(self):
        """The session goes on in the same file, and its clock keeps running meanwhile."""
        if self._pipeline:
            self._stop_listening()
        elif self._in_session:
            self._listen()
        self._show_state()

    def _end(self, message=""):
        """End the session, if there is one, and go back to the main page."""
        self._stop_listening()
        was_in_session, self._in_session = self._in_session, False
        self._list_outputs()
        if was_in_session:
            if self.currentWidget() is self._listening:
                self._go(self._home)
            self._switch_to(self)
        self._show_message(message)

    def _check(self):
        """Once a second."""
        if (self.currentWidget() in (self._home, self._settings_page) and self.isVisible()
                and not self._hidden and not self.isMinimized()):
            self._wallpaper.check()
        if self._capture and not self._capture.is_connected():
            self._on_error("The sound output was disconnected. Start captions to listen again.")
        if self._recorder:
            saved = self._recorder.retry()
            problem = "" if saved else f"Cannot save yet, trying again. {self._recorder.problem}"
            if problem != self._saving_problem:
                self._saving_problem = problem
                self._show_state()

    def _on_text(self, words, is_final):
        self._box.show_text(words, is_final)
        if is_final and words:
            self._listening.add(words)

    def _on_phrase(self, words, start, end):
        """Called from the pipeline's thread."""
        recorder = self._recorder  # a late answer still belongs in this session's file
        recorder.add(words, start, end)
        fix, other_language = self.settings.correct, self.settings.translate
        if not words or not (fix or other_language):
            return

        def done(correction, translation, is_newest):
            recorder.add_version("Corrected:", correction, start)
            recorder.add_version("→", translation, start)
            self._signals.improved.emit(words, correction, translation, is_newest)
        self._translator.add(words, self._transcriber.language, fix, other_language, done)

    def _on_improved(self, original, correction, translation, is_newest):
        if correction or translation:
            self._listening.update_phrase(original, correction, translation)
        if correction:
            self._box.correct(original, correction)
        if is_newest and self._in_session:
            self._box.show_translation(translation)

    def _on_translate_problem(self, message):
        if not (self.settings.correct or self.settings.translate):
            message = ""
        if message != self._translate_problem:
            self._translate_problem = message
            self._show_state()

    def _on_delay(self, seconds):
        self._delay = seconds
        self._longest_delay = max(self._longest_delay, seconds)
        self._show_status()

    def _on_error(self, message):
        self._end(message)
        self._box.clear()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and self.currentWidget() is self._more_page:
            self._go(self._settings_page)
        elif event.key() == Qt.Key_Escape and self.currentWidget() is self._settings_page:
            self._leave_settings()
        else:
            super().keyPressEvent(event)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange:
            self._show_sample()

    def showEvent(self, event):
        super().showEvent(event)
        round_corners(self)

    def closeEvent(self, event):
        event.accept()
        self.quit()

    def quit(self):
        if self._quitting:
            return
        self._quitting = True
        self._stop_listening()
        if self._recorder and not self._recorder.rescue(CAPTIONS_FOLDER):
            print("Captions not saved.", self._recorder.problem, file=sys.stderr)
        self._save_settings()
        self._box.set_preview(False)
        self._box.hide()
        self._pause_hotkey(True)
        self._tray.hide()
        self._mini.hide()
        self.hide()
        QApplication.quit()


def main():
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)  # hiding everything must not end the app
    app.setWindowIcon(app_icon())
    app.setStyle("Fusion")  # the style sheet expects it
    app.setStyleSheet(theme.STYLE)
    running = QLocalSocket()
    running.connectToServer(APP_ID)
    if running.waitForConnected(500):
        return 0  # the app that is already running brings its window to the front
    window = Window()
    server = QLocalServer()
    server.newConnection.connect(window.open)
    server.listen(APP_ID)
    window.open()
    return app.exec()
