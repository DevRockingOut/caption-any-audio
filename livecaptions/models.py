"""Finds the model files and loads them, on the graphics card if there is one."""

from pathlib import Path

import transcribe_cpp


def _folder():
    """The nearest `models` folder, so that copies of the app inside another one share its files."""
    places = [folder / "models" for folder in Path(__file__).parents[1:]]
    return next((place for place in places if place.is_dir()), places[0])


MODELS = _folder()
LANGUAGES = ("en", "fr")


class ModelProblem(Exception):
    """Says in plain words why a model cannot be used."""


def only_model(folder):
    """The path of the one model file in a folder, whatever its name."""
    files = sorted(folder.glob("*.gguf"))
    if len(files) == 1:
        return files[0]
    if files:
        raise ModelProblem(f"There are {len(files)} models in {folder}. Leave only one there.")
    raise ModelProblem(f"There is no model in {folder}. Put one .gguf file there.")


def load(path):
    """Load a speech-to-text model that knows English and French."""
    try:
        languages = transcribe_cpp.Model(path, metadata_only=True).capabilities.languages
    except transcribe_cpp.TranscribeError as error:
        raise ModelProblem(f"This app cannot run {path.name}. It is damaged or is not a speech-to-text model.") from error
    if not set(LANGUAGES) <= set(languages):
        raise ModelProblem(f"{path.name} does not write both English and French.")
    cards = [d for d in transcribe_cpp.backends() if d.device_type == "gpu"]
    for card in sorted(cards, key=lambda d: "nvidia" not in d.description.lower()):
        try:
            return transcribe_cpp.Model(path, device=card)
        except transcribe_cpp.TranscribeError:
            continue
    try:
        return transcribe_cpp.Model(path, backend="cpu")
    except transcribe_cpp.TranscribeError as error:
        raise ModelProblem(f"Could not load {path.name}. {error}") from error
