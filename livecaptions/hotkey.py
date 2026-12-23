"""A keyboard shortcut that works from whichever app is in front."""

import ctypes
import threading
from ctypes import wintypes

ALT, CONTROL, SHIFT, WINDOWS, NO_REPEAT = 0x0001, 0x0002, 0x0004, 0x0008, 0x4000
WM_QUIT, WM_HOTKEY = 0x0012, 0x0312

MODIFIERS = {CONTROL: "Ctrl", ALT: "Alt", SHIFT: "Shift", WINDOWS: "Win"}
FUNCTION_KEYS = range(0x70, 0x88)
KEYS = ({code: chr(code) for code in (*range(ord("0"), ord("9") + 1), *range(ord("A"), ord("Z") + 1))}
        | {code: f"F{number}" for number, code in enumerate(FUNCTION_KEYS, 1)}
        | {0x60 + digit: f"Num {digit}" for digit in range(10)}
        | {0x13: "Pause", 0x20: "Space", 0x21: "Page Up", 0x22: "Page Down", 0x23: "End",
           0x24: "Home", 0x25: "Left", 0x26: "Up", 0x27: "Right", 0x28: "Down",
           0x2D: "Insert", 0x2E: "Delete"})


def shortcut_name(shortcut):
    """(CONTROL, ord("D")) as "Ctrl + D" """
    modifiers, key = shortcut
    return " + ".join([name for code, name in MODIFIERS.items() if modifiers & code]
                      + [KEYS.get(key, f"key {key}")])


def is_usable(shortcut):
    """Refuse what people type, such as plain letters and Shift + letter."""
    modifiers, key = shortcut
    return key in KEYS and (key in FUNCTION_KEYS or bool(modifiers & (CONTROL | ALT | WINDOWS)))


class Hotkey(threading.Thread):
    """Calls `on_press`, from this thread, each time the shortcut is pressed.

    `works` is False if another app already has the shortcut.
    """

    def __init__(self, shortcut, on_press):
        super().__init__(daemon=True)
        self._shortcut, self._on_press = shortcut, on_press
        self._ready = threading.Event()
        self.works = False
        self.start()
        self._ready.wait()

    def run(self):
        user32 = ctypes.windll.user32
        message = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)  # so that stop() can reach us
        modifiers, key = self._shortcut
        self.works = bool(user32.RegisterHotKey(None, 1, modifiers | NO_REPEAT, key))
        self._ready.set()
        if not self.works:
            return
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == WM_HOTKEY:
                self._on_press()
        user32.UnregisterHotKey(None, 1)

    def stop(self):
        """Give the shortcut back to other apps."""
        if self.is_alive():
            ctypes.windll.user32.PostThreadMessageW(self.native_id, WM_QUIT, 0, 0)
            self.join()
