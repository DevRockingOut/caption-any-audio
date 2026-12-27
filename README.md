# Live captions

Captions anything playing on this computer, in English and French. The sound is
transcribed on the computer and never uploaded.

## Start

1. Double-click `Start captions.bat`. The button says "Getting ready…" until the app can listen,
   which can take up to 20 seconds.
2. Choose English or French if you know which is coming. Automatic can miss the first words.
3. Press **Start captions**, then play a video or join a call.

A small **Listening** window takes the place of the app window, in the corner of the screen.
Its square button opens a larger one with the recent lines and **Stop captions**. Minimizing the
larger window brings the small one back. Minimizing the small one hides it in the taskbar.

**Pause** stops listening for a while. Captions then continue in the same saved file.

The black caption box appears near the bottom of the screen when someone speaks and goes away
in silence. It stays on top of other windows, and clicks pass through it. It appears on the
same screen as the app. The newest words may change; finished phrases are listed in the larger
window. They are also saved to a file.

## Saved captions

Each time you press Start captions, a new text file is made in the `captions` folder, named by
date and time. Every finished phrase is added at once, with the time since you pressed it. The
page icon at the top opens the folder. Calls are saved too, so tell the other people, or turn
saving off under **More settings**.

The app can also save an `.srt` subtitle file. To line it up with a video, press Start captions
and play the video from the beginning at the same moment, and don't pause either of them.

## Settings

The gear at the top opens the text size, the position of the captions, and which sound to listen
to. The picture is your desktop background. Drag the caption in it to place it anywhere. A
sample on the screen shows the real size and place. At the left or right side, captions have up
to four short lines.

**More settings** has the darkness of the box, caption speed, saving and its folder, and the
shortcut. Changes apply at once and are remembered.

To go back to the original settings, quit the app and delete `settings.json`.

## Correcting mistakes

Turn on **Correct mistakes** to have misheard words fixed a moment after each phrase ends. It goes
by the words alone, not the sound, so it can guess wrong. Only small changes to words that look
alike are accepted. The text file keeps what was heard, with the correction on its own line, and
the `.srt` file keeps only what was heard. With **Translate** on too, the corrected phrase is the
one translated. It needs the same model as translation, below.

## Translation

Turn on **Translate** to see each finished phrase in the other language: French becomes English
and English becomes French. The translation appears in yellow above the caption, a moment after
the phrase ends, and is added to the saved text file. The `.srt` file keeps only the original.

This needs [Ollama](https://ollama.com) running with the `gemma4:e4b` model, and stays on the
computer. The first translation can take half a minute while the model loads. To use another
model, quit the app and change `translate_model` in `settings.json`. Ollama's cloud models are
refused, because they would upload the captions.

## Hiding and quitting

**Ctrl + D** hides the box and the window from any app, and brings them back. Captioning
carries on while they are hidden. Other apps cannot use Ctrl + D while this one is running.
You can pick another shortcut under **More settings**.

The **CC** icon near the clock (it may be behind the small arrow) starts, stops, pauses, hides
and quits. Closing the window also quits.

Turn on **Music mode** for singing, auto-tune or voices under loud music. Leave it off for
ordinary speech.

If you switch between speakers and a headset, stop the captions and start them again. If a call
uses a different device from the rest of the computer, pick it under **Listen to** in the settings.

If the app does not open, look in `errors.txt` in this folder.

## For development

- Install: `.venv\Scripts\python -m pip install -r requirements.txt`
- Tests: `.venv\Scripts\python -m unittest discover tests`
- Caption a file at normal speed: see `tests\play_file.py`
- Check the caption box on Windows: `.venv\Scripts\python tests\check_windows.py`
