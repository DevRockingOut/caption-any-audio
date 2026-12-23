# Live captions

Captions anything playing on this computer, in English and French. The sound is
transcribed on the computer and never uploaded.

## Start

1. Double-click `Start captions.bat` and wait for "Ready" at the bottom of the window.
2. Choose English or French if you know which is coming. Automatic can miss the first words.
3. Press **Start**, then play a video or join a call. You can minimize the window.

The black caption box appears near the bottom of the screen when someone speaks and goes away
in silence. It stays on top of other windows, and clicks pass through it. It appears on the
same screen as the app window. The newest words may change; finished phrases are listed in the
window. They are also saved to a file.

## Saved captions

Each time you press Start, a new text file is made in the `captions` folder, named by date and
time. Every finished phrase is added at once, with the time since you pressed Start. The
**Saved captions** button opens the folder. Calls are saved too, so tell the other people, or
turn saving off in Settings.

Settings can also save an `.srt` subtitle file. To line it up with a video, press Start and play
the video from the beginning at the same moment, and don't pause it.

## Settings

Text size, darkness and position of the caption box, saving and its folder, caption speed, and
the shortcut. Changes apply at once and are remembered. To place the box anywhere, press
**Drag it into place**, drag the sample with the mouse, and press **Done dragging**.

To go back to the original settings, quit the app and delete `settings.json`.

## Hiding and quitting

**Ctrl + D** hides the box and the window from any app, and brings them back. Captioning
carries on while they are hidden. Other apps cannot use Ctrl + D while this one is running.
You can pick another shortcut in Settings.

The **CC** icon near the clock (it may be behind the small arrow) starts, stops, hides and quits.
Closing the window also quits.

Tick **Songs and loud music** for singing, auto-tune or voices under loud music. Leave it off for
ordinary speech.

If you switch between speakers and a headset, press Stop, then Start. If a call uses a
different device from the rest of the computer, pick it under **Listen to**.

If the app does not open, look in `errors.txt` in this folder.

## For development

- Install: `.venv\Scripts\python -m pip install -r requirements.txt`
- Tests: `.venv\Scripts\python -m unittest discover tests`
- Caption a file at normal speed: see `tests\play_file.py`
- Check the caption box on Windows: `.venv\Scripts\python tests\check_windows.py`
