# Live captions

Captions anything playing on this computer, in English and French. The sound is
transcribed on the computer and never uploaded.

While someone speaks, the app reads the phrase again and again, and shows a word once two
readings agree on it. The finished phrase may still differ a little.

## Start

1. Double-click `Start captions.bat`. The button says "Getting ready…" until the app can listen,
   which can take up to 20 seconds.
2. Choose what you are captioning. **Videos and music** is the most accurate, but words appear a
   little later. **Live calls** shows them sooner and copes better when people switch language.
   Another choice can take a few seconds to get ready.
3. Leave the language on Automatic if you may hear both.
4. Press **Start captions**, then play a video or join a call.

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

**More settings** has the darkness of the box, saving and its folder, and the
shortcut. Changes apply at once and are remembered.

To go back to the original settings, quit the app and delete `settings.json`.

## Hiding and quitting

**Ctrl + D** hides the box and the window from any app, and brings them back. Captioning
carries on while they are hidden. Other apps cannot use Ctrl + D while this one is running.
You can pick another shortcut under **More settings**.

The **CC** icon near the clock (it may be behind the small arrow) starts, stops, pauses, hides
and quits. Closing the window also quits.

**Custom** lets you choose these yourself. It begins with what you used last:

- **Engine:** Most accurate, Balanced (quicker) or Light (for weaker computers).
- **Speed:** Faster shows words a little sooner and uses more of the graphics card.
- **Music mode:** for singing, auto-tune or voices under loud music.

If you switch between speakers and a headset, stop the captions and start them again. If a call
uses a different device from the rest of the computer, pick it under **Listen to** in the settings.

If the app does not open, look in `errors.txt` in this folder.

## Changing the models

Each engine uses the one model file in its folder, whatever the file is called:

| Folder | Engine | Comes with |
|---|---|---|
| `models\accurate` | Most accurate | `Qwen3-ASR-1.7B-Q8_0.gguf` |
| `models\balanced` | Balanced | `cohere-transcribe-2.0-Q8_0.gguf` |
| `models\balanced\helper` | Balanced | `cohere-transcribe-2.0-nano-Q8_0.gguf` |
| `models\light` | Light | `cohere-transcribe-2.0-nano-Q8_0.gguf` |

To change one, quit the app, move the old file out, put the new one in, and start the app again.
It must be a `.gguf` speech-to-text model that transcribe.cpp can run and that knows English and
French. The app says so if it cannot use the file.

The helper shows when the main model skipped words because someone changed language. Any engine
can have one, and Balanced works without it if you remove the `helper` folder.
`models\silero-vad-v6.2-F32.gguf` detects speech for every engine and must stay where it is.

## For development

- Each engine uses the model in its own folder, described below.
- Install: `.venv\Scripts\python -m pip install -r requirements.txt`
- Tests: `.venv\Scripts\python -m unittest discover tests`
- Caption a file at normal speed: see `tests\play_file.py`
- Check the caption box on Windows: `.venv\Scripts\python tests\check_windows.py`
