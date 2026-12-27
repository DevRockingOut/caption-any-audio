"""Saves finished phrases to a .txt file and, if wanted, an .srt subtitle file."""

import textwrap
import threading
from datetime import datetime
from pathlib import Path

SUBTITLE_LENGTH = 84  # characters shown at once, about two lines


def clock(seconds):
    """1:15.5 as 00:01:15"""
    seconds = int(seconds)
    return f"{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02}"


def srt_clock(seconds):
    milliseconds = round(seconds * 1000)
    return f"{clock(milliseconds // 1000)},{milliseconds % 1000:03}"


def subtitles(words, start, end):
    """Split a phrase into short pieces, each shown for its share of the time."""
    pieces = textwrap.wrap(words, SUBTITLE_LENGTH, break_long_words=False, break_on_hyphens=False)
    per_character = (end - start) / sum(map(len, pieces))
    for piece in pieces:
        until = start + len(piece) * per_character
        yield start, until, piece
        start = until


def unused_path(folder, name):
    """`folder`/`name` without a suffix, numbered if either file already exists."""
    path, number = Path(folder) / name, 1
    while any(Path(f"{path}{suffix}").exists() for suffix in (".txt", ".srt")):
        number += 1
        path = Path(folder) / f"{name} ({number})"
    return path


class Recorder:
    """Writes one session. Files are made when there is something to put in them.

    Every phrase is written at once, so a crash loses nothing that was finished.
    If a file cannot be written, its text waits here until retry() gets it out.
    `save_text` and `save_srt` can change at any time.
    """

    def __init__(self, folder, started, save_text=True, save_srt=False):
        """`started` is the time.monotonic() that counts as 00:00:00."""
        self._path = unused_path(folder, datetime.now().strftime("%Y-%m-%d %H-%M"))
        self._started = started
        self._waiting = {".txt": "", ".srt": ""}
        self._subtitle_number = 0
        self._lock = threading.Lock()
        self.save_text, self.save_srt = save_text, save_srt
        self.name = self._path.name
        self.problem = None  # why text is waiting

    def add(self, words, start, end):
        """Save a phrase spoken between two time.monotonic() moments."""
        if not words:
            return
        start = max(0.0, start - self._started)
        end = max(start + 0.5, end - self._started)
        with self._lock:
            if self.save_text:
                self._waiting[".txt"] += f"[{clock(start)}] {words}\n"
            if self.save_srt:
                for start, end, piece in subtitles(words, start, end):
                    self._subtitle_number += 1
                    self._waiting[".srt"] += (f"{self._subtitle_number}\n{srt_clock(start)} --> "
                                              f"{srt_clock(end)}\n{piece}\n\n")
            self._write()

    def add_version(self, mark, words, start):
        """Save a correction or translation of the phrase that began at `start`, after `mark`.

        Subtitles do not get it.
        """
        with self._lock:
            if words and self.save_text:
                start = max(0.0, start - self._started)
                self._waiting[".txt"] += f"[{clock(start)}] {mark} {words}\n"
                self._write()

    def retry(self):
        """Try again to write what is waiting. Returns True if nothing is left."""
        with self._lock:
            self._write()
            return self.problem is None

    def rescue(self, folder):
        """The last chance: put what is still waiting in new files, here or in `folder`."""
        for place in (self._path.parent, folder):
            if self.retry():
                return True
            self._path = unused_path(place, self.name)
        return self.retry()

    def _write(self):
        self.problem = None
        for suffix, text in self._waiting.items():
            if not text:
                continue
            try:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                # The mark that utf-8-sig puts first tells video players how to read accents.
                with open(f"{self._path}{suffix}", "a",
                          encoding="utf-8-sig" if suffix == ".srt" else "utf-8") as file:
                    file.write(text)
                self._waiting[suffix] = ""
            except OSError as error:
                self.problem = f"{self._path.name}{suffix}: {error.strerror or error}"
