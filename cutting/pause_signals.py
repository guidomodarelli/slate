"""Signals to tell whether a pause between two words is intentional: motion in the video and prosody of the voice.

- **Motion:** the mean difference between consecutive frames (the video scaled down to gray) during the pause, against
  that of the same take while speaking. Preparing the mate or grabbing something moves much more than talking to
  camera. It is ALWAYS measured on the original raw file the voice comes from (the one cut.py cuts), never on a cut,
  joined or rendered video: those may have text, graphics, another screen on top (a piece with --picture of
  join_clips.py), the zoom with defocus or the pixelation of a cut, and the motion on top says nothing about the
  person's pause (Guido, 03/12/2026).
- **Energy:** the level of the voice band (150–1000 Hz) at the start of the next word, against the average of the
  phrase's words. A word stressed after a pause starts louder.
- **Pitch:** the voice's frequency by autocorrelation, in semitones against the phrase's median. A stressed word goes
  up; a closing phrase goes down.
"""
import subprocess
from dataclasses import dataclass

import numpy as np

import cutting_paths  # noqa: F401
from cut_settings import (MOTION_FRAME_SIZE, MOTION_SAMPLE_FPS, PITCH_FRAME_SECONDS, PITCH_MAX_HZ, PITCH_MIN_HZ,
                          PITCH_MIN_CORRELATION, PROSODY_ONSET_SECONDS)
from thresholds import ANALYSIS_SAMPLE_RATE, ENERGY_WINDOW_SECONDS, FFMPEG  # noqa: E402
from voice_analysis import mean_db  # noqa: E402

SEMITONES_PER_OCTAVE = 12.0


class MotionError(RuntimeError):
    """ffmpeg could not read the video's frames to measure the motion."""


@dataclass(frozen=True)
class Motion:
    """Mean difference between consecutive frames (0–255 gray), with the second of each one (the second frame's)."""
    times: np.ndarray
    differences: np.ndarray

    def mean_between(self, start, end):
        """The mean difference between start and end (None if no frame falls in it)."""
        inside = (self.times >= start) & (self.times <= end)
        return float(self.differences[inside].mean()) if inside.any() else None

    def peak_between(self, start, end):
        """The largest difference between start and end (None if no frame falls in it): an action (grabbing the
        mate) lasts less than the pause, and the average would dilute it."""
        inside = (self.times >= start) & (self.times <= end)
        return float(self.differences[inside].max()) if inside.any() else None

    def typical_while_speaking(self, spans):
        """The median of the differences while speaking (spans: [(start, end), …]), or None."""
        inside = np.zeros(len(self.times), bool)
        for start, end in spans:
            inside |= (self.times >= start) & (self.times <= end)
        return float(np.median(self.differences[inside])) if inside.any() else None


def measure_motion(video_path, fps=MOTION_SAMPLE_FPS, size=MOTION_FRAME_SIZE):
    """Reads the video at fps frames per second, scaled down to size (width, height) in gray, and measures the mean
    difference between each frame and the previous one. MotionError if ffmpeg cannot."""
    width, height = size
    result = subprocess.run([FFMPEG, "-v", "error", "-i", video_path, "-an", "-vf",
                             f"fps={fps},scale={width}:{height},format=gray", "-f", "rawvideo", "-"],
                            capture_output=True)
    if result.returncode != 0:
        raise MotionError(f"pause_signals.measure_motion: ffmpeg no pudo leer los cuadros de «{video_path}»: "
                          f"{result.stderr.decode(errors='replace').strip()[:300]}")
    frames = np.frombuffer(result.stdout, np.uint8)
    count = len(frames) // (width * height)
    if count < 2:
        return Motion(np.zeros(0), np.zeros(0))
    frames = frames[:count * width * height].reshape(count, height, width).astype(np.float32)
    differences = np.abs(np.diff(frames, axis=0)).mean(axis=(1, 2))
    return Motion(np.arange(1, count) / fps, differences)


def pitch_hz(samples, start, end):
    """The median pitch of the voice between start and end (Hz), by autocorrelation in PITCH_FRAME_SECONDS frames;
    None if no frame has a clear voice (correlation of at least PITCH_MIN_CORRELATION)."""
    frame = int(PITCH_FRAME_SECONDS * ANALYSIS_SAMPLE_RATE)
    shortest, longest = int(ANALYSIS_SAMPLE_RATE / PITCH_MAX_HZ), int(ANALYSIS_SAMPLE_RATE / PITCH_MIN_HZ)
    first, last = max(0, int(start * ANALYSIS_SAMPLE_RATE)), min(len(samples), int(end * ANALYSIS_SAMPLE_RATE))
    estimates = []
    for offset in range(first, last - frame + 1, frame // 2):
        chunk = samples[offset:offset + frame].astype(np.float64)
        chunk = chunk - chunk.mean()
        energy = float((chunk * chunk).sum())
        if energy <= 0:
            continue
        correlation = np.correlate(chunk, chunk, mode="full")[frame - 1:]
        lags = correlation[shortest:longest + 1] / energy
        if not len(lags):
            continue
        best = int(np.argmax(lags))
        if lags[best] >= PITCH_MIN_CORRELATION:
            estimates.append(ANALYSIS_SAMPLE_RATE / (shortest + best))
    return float(np.median(estimates)) if estimates else None


def semitones(higher_hz, lower_hz):
    """How many semitones higher_hz is above lower_hz (None if either is missing)."""
    if not higher_hz or not lower_hz:
        return None
    return float(SEMITONES_PER_OCTAVE * np.log2(higher_hz / lower_hz))


@dataclass(frozen=True)
class Prosody:
    """The jump of the word after the pause against the phrase: energy_jump_db (its start against the average of the
    phrase's words), pitch_jump_semitones (its pitch against the phrase's median) and closing_fall_semitones (the
    previous word's pitch against the phrase's median: negative if it falls). None if it could not be measured."""
    energy_jump_db: float = None
    pitch_jump_semitones: float = None
    closing_fall_semitones: float = None


def measure_prosody(analysis, samples, phrase_words, before, after):
    """The prosody around the pause between before and after (words with start/end), with the phrase phrase_words
    (the segment's words up to before, from the start of its sentence)."""
    phrase_level = (10 * np.log10(np.mean([10 ** (mean_db(analysis.voice_band, word.start, word.end) / 10)
                                            for word in phrase_words]))) if phrase_words else None
    onset_end = min(after.end, after.start + PROSODY_ONSET_SECONDS)
    onset_level = mean_db(analysis.voice_band, after.start, max(onset_end, after.start + ENERGY_WINDOW_SECONDS))
    phrase_pitch = pitch_hz(samples, phrase_words[0].start, before.end) if phrase_words else None
    return Prosody(None if phrase_level is None else float(onset_level - phrase_level),
                   semitones(pitch_hz(samples, after.start, after.end), phrase_pitch),
                   semitones(pitch_hz(samples, before.start, before.end), phrase_pitch))
