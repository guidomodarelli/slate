"""Compare the selected voice against the decoded output, including the first and last phrases.

The digest protects the exact input. This separate check flags likely substitutions,
dropouts or splices after mixing and encoding. It does not identify the speaker.
"""
from pathlib import Path

import numpy as np

from thresholds import ANALYSIS_SAMPLE_RATE
from voice_analysis import load_mono

WINDOW_SECONDS = 0.24
STEP_SECONDS = WINDOW_SECONDS / 2
MAX_PADDING_SECONDS = 0.08
ACTIVE_FRACTION = 0.25
MIN_SIMILARITY = 0.65
MAX_GAIN_CHANGE_DB = 4
MAX_TILT_CHANGE_DB = 2.25
MIN_SIGNAL_POWER = 1e-10


def _projection(reference, heard):
    """Estimate the contribution of speech in the presence of uncorrelated music."""
    energy = float(reference @ reference)
    if energy <= MIN_SIGNAL_POWER:
        return 0.0, 0.0
    shared = float(reference @ heard)
    total = max(float(heard @ heard), MIN_SIGNAL_POWER)
    return shared / energy, shared / np.sqrt(energy * total)


def _compare_samples(reference, heard):
    rate = ANALYSIS_SAMPLE_RATE
    width = round(rate * WINDOW_SECONDS)
    step = round(rate * STEP_SECONDS)
    if abs(len(reference) - len(heard)) > rate * MAX_PADDING_SECONDS:
        raise ValueError("Voz · La duración del máster y la de la pista exportada difieren. Revisá el inicio y el cierre.")
    if len(heard) < len(reference):
        heard = np.pad(heard, (0, len(reference) - len(heard)))
    intensity = [(start, float(np.mean(reference[start:start + width] ** 2)))
                 for start in range(0, len(reference), step)]
    if not intensity or max(power for _, power in intensity) <= MIN_SIGNAL_POWER:
        raise ValueError("Voz · No hay señal en la pista de estudio. Recuperá la prueba aprobada.")
    threshold = max(MIN_SIGNAL_POWER, np.percentile([power for _, power in intensity], 90) * ACTIVE_FRACTION ** 2)
    windows = []
    for start, power in intensity:
        if power < threshold:
            continue
        stop = min(start + width, len(reference))
        voice, mixed = reference[start:stop], heard[start:stop]
        gain, match = _projection(voice, mixed)
        if gain <= 0 or match < MIN_SIMILARITY:
            raise _mismatch(start, "no se distingue la voz elegida")
        # The first difference attenuates bass. Require repeated evidence of a timbre change.
        bright, _ = _projection(np.diff(voice), np.diff(mixed))
        tilt = 20 * np.log10(bright / gain) if bright > 0 else 0
        windows.append((start, 20 * np.log10(gain), tilt))
    typical = np.median([gain for _, gain, _ in windows])
    prior = None
    for start, gain, tilt in windows:
        if abs(gain - typical) > MAX_GAIN_CHANGE_DB:
            raise _mismatch(start, "el nivel se aparta del máster")
        if abs(tilt) > MAX_TILT_CHANGE_DB:
            if prior is not None and prior + step == start:
                raise _mismatch(prior, "cambia el equilibrio de frecuencias")
            prior = start
    return len(windows), float(typical)


def _mismatch(start, reason):
    return ValueError(f"Voz · En {start / ANALYSIS_SAMPLE_RATE:.2f} s {reason}. "
                      "Compará la frase con la voz de estudio y revisá la sincronía, la mezcla y el empalme.")


def measure_mix(video, master):
    """Return active windows and median gain in dB only after the whole piece passes."""
    return _compare_samples(load_mono(Path(master)), load_mono(Path(video)))


def verify_mix(video, master):
    """Measure the delivered file directly. A mix report cannot stand in for this check."""
    windows, _ = measure_mix(video, master)
    return windows
