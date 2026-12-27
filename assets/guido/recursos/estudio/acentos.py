"""Three original sound accents for reuse. The full video and recording are never opened."""

from math import pi
from pathlib import Path
import wave
import numpy as np

SAMPLE_RATE = 48000


def notification():
    seconds = np.arange(int(SAMPLE_RATE * 0.34)) / SAMPLE_RATE

    def touch(offset, frequency):
        time = np.clip(seconds - offset, 0, 1)
        envelope = (1 - np.exp(-time * 1500)) * np.exp(-time * 26)
        return envelope * (
            np.sin(2 * pi * frequency * time)
            + 0.37 * np.sin(2 * pi * frequency * 2.05 * time)
            + 0.21 * np.sin(2 * pi * 296 * time)
        )

    first = touch(0, 1021)
    second = touch(0.083, 1483) * 0.74
    return np.column_stack((first + 0.84 * second, 0.86 * first + second)).astype(np.float32)


def key_clink():
    seconds = np.arange(round(0.55 * SAMPLE_RATE)) / SAMPLE_RATE
    value = np.zeros_like(seconds)
    for start, level in ((0, 1), (0.088, 0.41), (0.238, 0.27)):
        age = np.clip(seconds - start, 0, 0.55)
        for freq in (1341, 2028, 3199, 4813):
            value += (
                level
                * np.sin(2 * pi * (freq + start * 432) * age)
                * np.exp(-age * 17)
                * (1 - np.exp(-age * 1800))
            )
    return np.column_stack((value, 0.89 * value)).astype(np.float32)


def film_ratchet(seed):
    rng = np.random.default_rng(seed)
    samples = np.zeros((round(0.31 * SAMPLE_RATE), 2), np.float32)
    seconds = np.arange(round(0.046 * SAMPLE_RATE)) / SAMPLE_RATE
    for index, offset in enumerate((0.0, 0.033, 0.075, 0.129, 0.199, 0.262)):
        start = round(offset * SAMPLE_RATE)
        noise = rng.standard_normal(len(seconds))
        ring = np.sin(2 * pi * (1430 - index * 72) * seconds) + 0.38 * np.sin(2 * pi * 3428 * seconds)
        tick = (noise * 0.46 + ring) * np.exp(-seconds * 159) * (1 - np.exp(-seconds * 4700)) * (0.82**index)
        samples[start : start + len(seconds)] += np.column_stack(
            (tick * (1 - index * 0.07), tick * (0.66 + index * 0.07))
        )
    return samples


def write_samples(directory):
    """Normalize each dry sound independently and stop before overwriting any file."""
    directory.mkdir(parents=True, exist_ok=True)
    tracks = {"aviso": notification(), "llave": key_clink(), "carrete": film_ratchet(19)}
    for name, stereo in tracks.items():
        wav = directory / (name + ".wav")
        samples = np.rint(stereo * (28000 / np.max(abs(stereo)))).astype("<i2")
        with wav.open("xb") as output, wave.open(output, "wb") as sound:
            sound.setparams((2, 2, SAMPLE_RATE, 0, "NONE", ""))
            sound.writeframes(samples.tobytes())


if __name__ == "__main__":
    write_samples(Path(__file__).parent / "pruebas/acentos")
