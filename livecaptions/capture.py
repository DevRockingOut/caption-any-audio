"""Capture what the speakers or headphones are playing (WASAPI loopback)."""

import queue
import time

import numpy as np
import pyaudiowpatch as pyaudio


def output_names():
    """Names of the outputs that can be listened to."""
    with pyaudio.PyAudio() as audio:
        return [device["name"] for device in audio.get_loopback_device_info_generator()]


class LoopbackCapture:
    """Puts (arrival time, mono float32 samples) into `blocks` while running.

    Windows sends nothing at all while the computer is silent, so readers
    must not assume that blocks keep coming.
    """

    def __init__(self, output_name=None):
        """Listen to the named output, or to the Windows default if None."""
        self.blocks = queue.SimpleQueue()
        self._stream = None
        self._audio = pyaudio.PyAudio()
        try:
            device = self._find(output_name)
            self.name = device["name"]
            self.sample_rate = int(device["defaultSampleRate"])
            self._channels = device["maxInputChannels"]
            self._stream = self._audio.open(
                format=pyaudio.paFloat32,
                channels=self._channels,
                rate=self.sample_rate,
                input=True,
                input_device_index=device["index"],
                frames_per_buffer=self.sample_rate // 20,
                stream_callback=self._on_audio,
            )
        except Exception:
            self.close()
            raise

    def _find(self, output_name):
        if output_name is None:
            return self._audio.get_default_wasapi_loopback()
        for device in self._audio.get_loopback_device_info_generator():
            if device["name"] == output_name:
                return device
        raise OSError(f"{output_name} is not connected")

    def _on_audio(self, data, frame_count, time_info, status):
        samples = np.frombuffer(data, dtype=np.float32).reshape(-1, self._channels)
        self.blocks.put((time.monotonic(), samples.mean(axis=1)))
        return None, pyaudio.paContinue

    def is_connected(self):
        """False once the device has been unplugged or switched off."""
        return self._stream.is_active()

    def close(self):
        if self._stream is not None:
            self._stream.close()
            self._stream = None
        self._audio.terminate()
