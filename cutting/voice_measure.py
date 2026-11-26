"""Cómo medir una limpieza de la voz: ruido en las pausas, respiraciones, voz, el «salto» del fondo y el timbre.

Todo con las máscaras del crudo original (así cada versión se mide en los mismos lugares) y con niveles ponderados A
(como se oye: un retumbo grave pesa poco aunque tenga mucha energía):
- **pausas:** ventanas sin voz ni respiraciones, lejos de las palabras;
- **al lado de la voz:** el margen que no se toca alrededor de las palabras, donde en el crudo no sonaba nada. Su
  ruido contra el de las pausas es el «salto» del fondo: si las pausas bajan mucho más que lo pegado a la voz, se oye
  el fondo entrar y salir;
- **voz:** voz sostenida;
- **respiraciones:** las que se bajan, en la banda de los agudos, contra los agudos de las pausas (0 dB = al nivel del
  fondo);
- **timbre:** la energía de la voz por octava (63 Hz a 8 kHz), relativa a su total. El filtro de graves que Guido
  rechazó («igual o peor») se mide igual, como referencia de un cambio que se oye.
"""
from dataclasses import dataclass

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

import cutting_paths  # noqa: F401
from quiet_pauses import excess, sustained_voice  # noqa: E402
from thresholds import ANALYSIS_SAMPLE_RATE, ENERGY_WINDOW_SECONDS, SIBILANT_BAND_HZ, SPECTRUM_FRAME_SAMPLES  # noqa: E402

TIMBRE_BANDS_HZ = ((63, 125), (125, 250), (250, 500), (500, 1000), (1000, 2000), (2000, 4000), (4000, 8000))
POWER_EPSILON = 1e-20
FULL_BREATH_WEIGHT = 0.99
QUIET_EXCESS_DB = 3.0          # en el crudo, «no sonaba nada»: ni la voz ni los agudos 3 dB sobre la habitación
A_WEIGHT_OFFSET_DB = 2.0
A_WEIGHT_POLES_HZ = (20.6, 107.7, 737.9, 12194.0)


@dataclass(frozen=True)
class Masks:
    pause: np.ndarray
    near_voice: np.ndarray
    voice: np.ndarray
    breath: np.ndarray


def masks_from_plan(plan, analysis, first_window=0, count=None):
    """Las máscaras de medición, tomadas del plan del crudo original (y recortadas a un tramo, si se pide)."""
    last = first_window + (count if count is not None else len(plan.protected) - first_window)
    voice_excess, sibilant_excess = excess(analysis)
    quiet = (voice_excess < QUIET_EXCESS_DB) & (sibilant_excess < QUIET_EXCESS_DB)
    pause = (~plan.protected) & (plan.breath_weight <= 0)
    near_voice = plan.protected & ~plan.kept & quiet
    masks = (pause, near_voice, sustained_voice(analysis), plan.breath_weight >= FULL_BREATH_WEIGHT)
    return Masks(*(mask[first_window:last] for mask in masks))


def _a_weighting(frequencies):
    f2 = frequencies ** 2
    p1, p2, p3, p4 = (pole ** 2 for pole in A_WEIGHT_POLES_HZ)
    response = (p4 * f2 ** 2) / ((f2 + p1) * np.sqrt((f2 + p2) * (f2 + p3)) * (f2 + p4) + POWER_EPSILON)
    return (response ** 2) * 10 ** (A_WEIGHT_OFFSET_DB / 10)


def _mean_spectrum(samples, mask):
    """Espectro de potencia promedio de los cuadros de 10 ms marcados (None si no hay ninguno)."""
    hop = int(ANALYSIS_SAMPLE_RATE * ENERGY_WINDOW_SECONDS)
    padded = np.pad(samples, (0, SPECTRUM_FRAME_SAMPLES))
    frames = sliding_window_view(padded, SPECTRUM_FRAME_SAMPLES)[::hop][:len(mask)]
    selected = frames[np.asarray(mask[:len(frames)], bool)]
    if not len(selected):
        return None
    return (np.abs(np.fft.rfft(selected * np.hanning(SPECTRUM_FRAME_SAMPLES), axis=1)) ** 2).mean(axis=0)


FREQUENCIES = np.fft.rfftfreq(SPECTRUM_FRAME_SAMPLES, 1 / ANALYSIS_SAMPLE_RATE)
A_WEIGHTS = _a_weighting(FREQUENCIES)


def _a_weighted_db(spectrum):
    return float(10 * np.log10((spectrum * A_WEIGHTS).sum() + POWER_EPSILON)) if spectrum is not None else float("nan")


def _band_db(spectrum, low, high):
    return float(10 * np.log10(spectrum[(FREQUENCIES >= low) & (FREQUENCIES < high)].sum() + POWER_EPSILON))


def _bands(spectrum, relative):
    if spectrum is None:
        return tuple(float("nan") for _ in TIMBRE_BANDS_HZ)
    values = np.array([_band_db(spectrum, low, high) for low, high in TIMBRE_BANDS_HZ])
    if relative:
        values -= 10 * np.log10(sum(10 ** (value / 10) for value in values))
    return tuple(values.tolist())


@dataclass(frozen=True)
class Measurement:
    pause_db: float
    near_voice_db: float
    voice_db: float
    breath_sibilant_db: float
    pause_sibilant_db: float
    voice_bands_db: tuple
    pause_bands_db: tuple

    @property
    def separation_db(self):
        return self.voice_db - self.pause_db

    @property
    def background_jump_db(self):
        """Cuánto más alto suena el fondo pegado a la voz que en las pausas."""
        return self.near_voice_db - self.pause_db

    @property
    def breath_over_pause_db(self):
        """Los agudos de las respiraciones contra los de las pausas (0 = al nivel del fondo)."""
        return self.breath_sibilant_db - self.pause_sibilant_db


def measure(samples, masks):
    """Mide audio mono a la frecuencia de análisis con las máscaras del original."""
    pause, near, voice, breath = (_mean_spectrum(samples, mask) for mask in masks.__dict__.values())
    sibilant = (lambda spectrum: _band_db(spectrum, *SIBILANT_BAND_HZ) if spectrum is not None else float("nan"))
    return Measurement(_a_weighted_db(pause), _a_weighted_db(near), _a_weighted_db(voice), sibilant(breath),
                       sibilant(pause), _bands(voice, relative=True), _bands(pause, relative=False))


def timbre_change(reference, measured):
    """Cuánto cambió cada octava de la voz (dB, relativa a su total) y el cambio más grande en valor absoluto."""
    deltas = tuple(after - before for before, after in zip(reference.voice_bands_db, measured.voice_bands_db))
    return deltas, max(abs(delta) for delta in deltas)


def noise_change(reference, measured):
    """Cuánto bajó el ruido de las pausas en cada octava (dB)."""
    return tuple(after - before for before, after in zip(reference.pause_bands_db, measured.pause_bands_db))
