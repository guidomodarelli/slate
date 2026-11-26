"""Medición de la voz: energía por ventanas de 10 ms y energía en las bandas donde está la voz.

Para saber si en un corte todavía «suena la voz» no alcanza con el volumen: un golpe grave (la mano contra la
remera, el pie del micrófono) o el zumbido de la habitación también suben el volumen. La voz, en cambio, tiene
energía en los medios (150–1000 Hz: vocales y nasales) o en los agudos de las «s» (2,5–7 kHz). Por eso se mide
cuánto sube cada banda por encima del «tono de la habitación» (lo que suena cuando nadie habla).
"""
import subprocess
from dataclasses import dataclass

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from thresholds import (ANALYSIS_SAMPLE_RATE, ENERGY_SMOOTHING_WINDOWS, ENERGY_WINDOW_SECONDS, FFMPEG,
                      NOISE_FLOOR_PERCENTILE, SIBILANT_BAND_HZ, SIBILANT_EXCESS_DB, SPECTRUM_FRAME_SAMPLES,
                      VOICE_BAND_HZ, VOICE_EXCESS_DB)

SILENT_DB = -120.0
POWER_EPSILON = 1e-12


@dataclass
class VoiceAnalysis:
    """Series por ventana de 10 ms (en dB) y el nivel de la habitación de cada una."""
    energy: np.ndarray
    voice_band: np.ndarray
    sibilant_band: np.ndarray
    floor_db: float
    room_voice_db: float
    room_sibilant_db: float


def load_mono(path):
    """Audio del archivo en mono a la frecuencia de análisis, como float entre -1 y 1."""
    result = subprocess.run([FFMPEG, "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(ANALYSIS_SAMPLE_RATE),
                             "-f", "s16le", "-"], capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(f"voice_analysis.load_mono: ffmpeg no pudo leer el audio de «{path}»: "
                           f"{result.stderr.decode(errors='replace').strip()[:300]}")
    return np.frombuffer(result.stdout, np.int16).astype(np.float32) / 32768


def _to_db(power):
    return (10 * np.log10(power + POWER_EPSILON)).astype(np.float32)


def energy_db(samples):
    """Energía en dB por ventana, suavizada para que un pico aislado no cuente como voz."""
    window = int(ANALYSIS_SAMPLE_RATE * ENERGY_WINDOW_SECONDS)
    count = len(samples) // window
    if count == 0:
        return np.full(1, SILENT_DB, np.float32)
    power = (samples[:count * window].reshape(count, window) ** 2).mean(axis=1)
    kernel = np.ones(ENERGY_SMOOTHING_WINDOWS, np.float32) / ENERGY_SMOOTHING_WINDOWS
    return _to_db(np.convolve(power, kernel, mode="same"))


def _band_series(samples, count):
    """Energía de las bandas de voz y de «s» por ventana (espectro con ventana de Hann)."""
    hop = int(ANALYSIS_SAMPLE_RATE * ENERGY_WINDOW_SECONDS)
    padded = np.pad(samples, (0, SPECTRUM_FRAME_SAMPLES))
    frames = sliding_window_view(padded, SPECTRUM_FRAME_SAMPLES)[::hop][:count]
    spectrum = np.abs(np.fft.rfft(frames * np.hanning(SPECTRUM_FRAME_SAMPLES), axis=1)) ** 2
    frequencies = np.fft.rfftfreq(SPECTRUM_FRAME_SAMPLES, 1 / ANALYSIS_SAMPLE_RATE)

    def band(low, high):
        return _to_db(spectrum[:, (frequencies >= low) & (frequencies < high)].sum(axis=1))

    return band(*VOICE_BAND_HZ), band(*SIBILANT_BAND_HZ)


def analyze(samples):
    energy = energy_db(samples)
    voice_band, sibilant_band = _band_series(samples, len(energy))
    return VoiceAnalysis(energy, voice_band, sibilant_band,
                         float(np.percentile(energy, NOISE_FLOOR_PERCENTILE)),
                         float(np.percentile(voice_band, NOISE_FLOOR_PERCENTILE)),
                         float(np.percentile(sibilant_band, NOISE_FLOOR_PERCENTILE)))


def voice_windows(analysis, sibilant_excess_db=SIBILANT_EXCESS_DB):
    """¿Suena la voz en cada ventana de 10 ms? Mismo criterio que los cortes: la banda de la voz o la de las «s»
    sube por encima del tono de la habitación. No mira el volumen general: una «tu» o una «s» suave tienen poca
    energía total, pero igual suben en su banda; un golpe grave o el zumbido, no.

    sibilant_excess_db: con un valor más alto, una respiración (agudos sin voz) deja de contar como voz."""
    return ((analysis.voice_band - analysis.room_voice_db >= VOICE_EXCESS_DB)
            | (analysis.sibilant_band - analysis.room_sibilant_db >= sibilant_excess_db))


def mean_db(series, start_seconds, end_seconds):
    """Promedio (en potencia, devuelto en dB) de una serie por ventana entre dos tiempos."""
    first = max(0, int(start_seconds / ENERGY_WINDOW_SECONDS))
    last = min(len(series), max(first + 1, int(np.ceil(end_seconds / ENERGY_WINDOW_SECONDS))))
    if first >= len(series):
        return SILENT_DB
    return float(10 * np.log10(np.mean(10 ** (series[first:last] / 10)) + POWER_EPSILON))
