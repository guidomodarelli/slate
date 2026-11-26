"""Efectos de sonido sintetizados (sin descargar nada): whoosh, golpe grave y click, mezclados con tu voz."""
import math
import subprocess
import wave
from dataclasses import dataclass

import numpy as np

from video_io import FFMPEG

SAMPLE_RATE = 48000
CHANNELS = 2
PEAK_LIMIT = 0.97
SOUND_KINDS = ("whoosh", "soft_whoosh", "impact", "click")
DEFAULT_GAIN_DB = {"whoosh": -22.0, "soft_whoosh": -29.0, "impact": -27.0, "click": -20.0}


@dataclass
class SoundEvent:
    time: float
    kind: str
    gain_db: float = None

    def __post_init__(self):
        if self.kind not in SOUND_KINDS:
            raise ValueError(f"SoundEvent: tipo «{self.kind}» desconocido; usá uno de {SOUND_KINDS}")
        if self.gain_db is None:
            self.gain_db = DEFAULT_GAIN_DB[self.kind]


def _one_pole_lowpass(signal, cutoffs_hz):
    """Filtro pasa bajos de un polo con frecuencia de corte que cambia en el tiempo."""
    output = np.empty_like(signal)
    state = 0.0
    coefficients = 1 - np.exp(-2 * math.pi * cutoffs_hz / SAMPLE_RATE)
    for index, (sample, coefficient) in enumerate(zip(signal, coefficients)):
        state += coefficient * (sample - state)
        output[index] = state
    return output


def whoosh(duration=0.55, seed=0):
    """Ruido filtrado que sube y baja de brillo, con paneo de izquierda a derecha."""
    rng = np.random.default_rng(seed)
    count = int(duration * SAMPLE_RATE)
    progress = np.linspace(0, 1, count, dtype=np.float32)
    sweep = np.sin(np.pi * progress) ** 2
    noise = rng.standard_normal(count).astype(np.float32)
    bright = _one_pole_lowpass(noise, 250 + 5200 * sweep)
    dull = _one_pole_lowpass(noise, 120 + 900 * sweep)
    band = (bright - 0.6 * dull) * (sweep ** 1.3)
    band /= max(1e-6, np.abs(band).max())
    pan = np.clip(progress, 0, 1)
    return np.stack([band * np.cos(pan * np.pi / 2), band * np.sin(pan * np.pi / 2)], axis=1) * 1.3


def impact(duration=0.8, seed=1):
    """Golpe grave: seno que cae de 95 a 42 Hz con un chasquido de ruido al principio."""
    rng = np.random.default_rng(seed)
    count = int(duration * SAMPLE_RATE)
    seconds = np.arange(count, dtype=np.float32) / SAMPLE_RATE
    frequency = 42 + 53 * np.exp(-seconds / 0.09)
    phase = 2 * np.pi * np.cumsum(frequency) / SAMPLE_RATE
    body = np.sin(phase) * np.exp(-seconds / 0.22)
    crack = _one_pole_lowpass(rng.standard_normal(count).astype(np.float32), np.full(count, 2500.0)) * np.exp(-seconds / 0.025)
    mixed = np.tanh(1.6 * (body + 0.9 * crack))
    mixed /= max(1e-6, np.abs(mixed).max())
    return np.stack([mixed, mixed], axis=1)


def click(seed=2):
    """Click corto de mouse."""
    rng = np.random.default_rng(seed)
    count = int(0.05 * SAMPLE_RATE)
    seconds = np.arange(count, dtype=np.float32) / SAMPLE_RATE
    tone = np.sin(2 * np.pi * 2900 * seconds) * np.exp(-seconds / 0.006)
    tick = rng.standard_normal(count).astype(np.float32) * np.exp(-seconds / 0.002)
    mixed = tone + 0.5 * tick
    mixed /= max(1e-6, np.abs(mixed).max())
    return np.stack([mixed, mixed], axis=1)


SYNTHESIZERS = {
    "whoosh": lambda seed: whoosh(0.55, seed),
    "soft_whoosh": lambda seed: whoosh(0.38, seed),
    "impact": lambda seed: impact(0.8, seed),
    "click": lambda seed: click(seed),
}


def extract_voice(video_path):
    result = subprocess.run([FFMPEG, "-v", "error", "-i", video_path, "-vn", "-ac", str(CHANNELS), "-ar", str(SAMPLE_RATE),
                             "-f", "s16le", "-"], capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(f"sound.extract_voice: ffmpeg no pudo leer el audio de «{video_path}»: "
                           f"{result.stderr.decode(errors='replace').strip()}")
    return np.frombuffer(result.stdout, np.int16).reshape(-1, CHANNELS).astype(np.float32) / 32768


def build_soundtrack(video_path, events, output_wav):
    """Tu voz + los efectos, sin pasarse de volumen. Escribe un wav y devuelve su ruta."""
    voice = extract_voice(video_path)
    mix = voice.copy()
    for seed, event in enumerate(events):
        effect = SYNTHESIZERS[event.kind](seed) * 10 ** (event.gain_db / 20)
        start = int(event.time * SAMPLE_RATE)
        if start >= len(mix):
            continue
        end = min(len(mix), start + len(effect))
        mix[start:end] += effect[:end - start]
    peak = np.abs(mix).max()
    if peak > PEAK_LIMIT:
        mix *= PEAK_LIMIT / peak
    with wave.open(output_wav, "wb") as wav_file:
        wav_file.setnchannels(CHANNELS)
        wav_file.setsampwidth(2)
        wav_file.setframerate(SAMPLE_RATE)
        wav_file.writeframes((mix * 32767).astype(np.int16).tobytes())
    return output_wav
