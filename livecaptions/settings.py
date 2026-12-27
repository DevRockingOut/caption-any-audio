"""The choices that are remembered between runs, kept in settings.json."""

import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

ROOT = Path(__file__).parents[1]
SETTINGS_FILE = ROOT / "settings.json"
CAPTIONS_FOLDER = ROOT / "captions"

PLACES = ("top", "bottom", "left", "right")
CONTROL_D = (0x0002, ord("D"))  # Windows codes: modifier keys, then the key


def _is_number(value, low, high):
    return type(value) in (int, float) and low <= value <= high


def _is_place(value):
    if isinstance(value, dict):
        return (isinstance(value.get("screen"), str)
                and all(_is_number(value.get(side), 0, 1) for side in ("left", "bottom")))
    return value in PLACES


def _is_hotkey(value):
    return (isinstance(value, (list, tuple)) and len(value) == 2
            and all(type(code) is int and 0 <= code <= 255 for code in value))


def _setting(default, check):
    """A field whose saved value is used only if `check` accepts it."""
    return field(default=default, metadata={"check": check})


def _switch(default):
    return _setting(default, lambda v: type(v) is bool)


@dataclass
class Settings:
    language: str | None = _setting(None, lambda v: v in (None, "en", "fr"))
    output: str | None = _setting(None, lambda v: v is None or isinstance(v, str))
    music: bool = _switch(False)
    correct: bool = _switch(False)
    translate: bool = _switch(False)
    # For both of these. Any model in Ollama except its cloud ones, which would send the captions away.
    translate_model: str = _setting("gemma4:e4b", lambda v: isinstance(v, str) and bool(v)
                                    and not v.endswith("cloud"))
    text_size: int = _setting(22, lambda v: type(v) is int and 16 <= v <= 60)  # points
    darkness: int = _setting(90, lambda v: type(v) is int and 0 <= v <= 100)  # percent
    # One of PLACES, or where the box was dragged to: the name of the screen, and the
    # box's left and bottom edges as shares of that screen.
    position: str | dict = _setting("bottom", _is_place)
    hotkey: tuple = _setting(CONTROL_D, _is_hotkey)
    speed: str = _setting("accurate", lambda v: v in ("accurate", "faster"))
    save_text: bool = _switch(True)
    save_srt: bool = _switch(False)
    folder: str = _setting(str(CAPTIONS_FOLDER), lambda v: isinstance(v, str) and bool(v))

    @classmethod
    def load(cls, path):
        """Read the file. Anything missing or damaged gets its default."""
        try:
            saved = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        if not isinstance(saved, dict):
            saved = {}
        return cls(**{f.name: saved[f.name] for f in fields(cls)
                      if f.name in saved and f.metadata["check"](saved[f.name])})

    def save(self, path):
        """Replace the file in one move, so that a crash cannot leave half of it."""
        unfinished = Path(path).with_suffix(".tmp")
        unfinished.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False),
                              encoding="utf-8")
        os.replace(unfinished, path)
