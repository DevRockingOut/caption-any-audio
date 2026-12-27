"""Finds the model files and loads them, on the graphics card if there is one."""

from pathlib import Path

import transcribe_cpp


def _folder():
    """The nearest `models` folder, so that copies of the app inside another one share its files."""
    places = [folder / "models" for folder in Path(__file__).parents[1:]]
    return next((place for place in places if place.is_dir()), places[0])


MODELS = _folder()


def load(name):
    path = MODELS / name
    if not path.exists():
        raise FileNotFoundError(f"{name} is not in {MODELS}")
    cards = [d for d in transcribe_cpp.backends() if d.device_type == "gpu"]
    for card in sorted(cards, key=lambda d: "nvidia" not in d.description.lower()):
        try:
            return transcribe_cpp.Model(path, device=card)
        except transcribe_cpp.TranscribeError:
            continue
    return transcribe_cpp.Model(path, backend="cpu")
