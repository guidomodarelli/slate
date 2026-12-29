"""Las pausas del crudo: qué no se toca, qué respiraciones hay y cuánto baja el fondo (S3 y S1).

- **Lo que no se toca:** cada palabra (con un margen a cada lado), toda la voz sostenida aunque no esté transcripta
  (una muletilla) y los agudos pegados a la voz (una «s» que se apaga). Si la transcripción pone el principio de una
  palabra sobre una inhalación separada de la voz (X3: pasa en una habitación silenciosa), manda dónde arranca la voz.
- **Respiraciones:** agudos sin voz, separados de la voz por un silencio. Es el criterio del verificador (Q1,
  `voice_analysis.is_breath` y sus constantes): a cada lado donde hay voz cerca, tiene que haber silencio en el medio;
  si no, puede ser una «s» y no se toca. Una inhalación pegada a la voz se deja.
- **Cuánto se bajan:** el plan dice dónde y con qué peso (0 a 1, con fundidos); cuánto en cada frecuencia lo decide
  `pause_audio.py` con el espectro de la habitación: la respiración queda al nivel del ruido de fondo, nunca en
  silencio digital. El fondo de las pausas baja background_db (0 = no se toca), también con fundidos.

Todo en la grilla de 10 ms del análisis de voz, en segundos del crudo.
"""
from dataclasses import dataclass

import numpy as np

import cutting_paths  # noqa: F401
from cut_settings import BREATH_MIN_SECONDS, PAUSE_FADE_SECONDS, WORD_GUARD_SECONDS  # noqa: E402
from thresholds import (BREATH_SEARCH_SECONDS, ENERGY_WINDOW_SECONDS, MIN_SUSTAINED_VOICE_SECONDS,  # noqa: E402
                        SIBILANT_EXCESS_DB, VOICE_EXCESS_DB)
from voice_analysis import AFTER_THE_WORD, BEFORE_THE_WORD, is_breath  # noqa: E402

SNAP_EPSILON = 1e-9


@dataclass(frozen=True)
class Breath:
    """Una respiración en una pausa (segundos del crudo) y cuánto suenan sus agudos sobre la habitación (dB)."""
    start: float
    end: float
    excess_db: float

    @property
    def duration(self):
        return self.end - self.start


@dataclass(frozen=True)
class PausePlan:
    """Por ventana de 10 ms: lo que no se toca (kept, y protected con el margen), cuánto baja todo (dB, ≤ 0), cuánto
    de cada respiración se baja (0 a 1) y dónde hay respiraciones (breath_mask, se bajen o no)."""
    kept: np.ndarray
    protected: np.ndarray
    broadband_db: np.ndarray
    breath_weight: np.ndarray
    breaths: list
    background_db: float
    breath_mask: np.ndarray

    @property
    def changes_anything(self):
        return bool(self.breaths) or self.background_db > 0

    def quiet_windows(self):
        """Las pausas sin voz ni respiraciones (con su fundido), aunque las respiraciones no se bajen: ahí se aprende el
        ruido de la habitación y se mide el fondo."""
        fade = max(1, int(round(PAUSE_FADE_SECONDS / ENERGY_WINDOW_SECONDS)))
        return (~self.protected) & ~_dilate(self.breath_mask, fade)


def _window(seconds):
    return int(np.floor(seconds / ENERGY_WINDOW_SECONDS + SNAP_EPSILON))


def _runs(mask):
    """(primera, última+1) de cada corrida de True."""
    edges = np.flatnonzero(np.diff(np.concatenate([[0], np.asarray(mask, np.int8), [0]])))
    return list(zip(edges[::2].tolist(), edges[1::2].tolist()))


def _dilate(mask, windows):
    if windows <= 0 or not mask.any():
        return mask.copy()
    return np.convolve(mask.astype(np.int8), np.ones(2 * windows + 1, np.int8), mode="same") > 0


def excess(analysis):
    """(voz, agudos) en dB sobre la habitación, por ventana."""
    return analysis.voice_band - analysis.room_voice_db, analysis.sibilant_band - analysis.room_sibilant_db


def sustained_voice(analysis):
    """Voz que dura al menos MIN_SUSTAINED_VOICE_SECONDS: la misma que usa is_breath (un chasquido no es voz)."""
    voice_excess, _ = excess(analysis)
    minimum = max(1, int(round(MIN_SUSTAINED_VOICE_SECONDS / ENERGY_WINDOW_SECONDS)))
    kept = np.zeros(len(voice_excess), bool)
    for first, last in _runs(voice_excess >= VOICE_EXCESS_DB):
        if last - first >= minimum:
            kept[first:last] = True
    return kept


def find_hiss_runs(analysis, min_seconds=BREATH_MIN_SECONDS):
    """Corridas de agudos sin voz (respiraciones o «s»), de al menos min_seconds."""
    voice_excess, sibilant_excess = excess(analysis)
    hiss = (sibilant_excess >= SIBILANT_EXCESS_DB) & (voice_excess < VOICE_EXCESS_DB)
    minimum = max(1, int(round(min_seconds / ENERGY_WINDOW_SECONDS)))
    return [(first, last) for first, last in _runs(hiss) if last - first >= minimum]


def _voice_near(voiced, first, last, side):
    """¿Hay voz sostenida a menos de BREATH_SEARCH_SECONDS de ese lado de la corrida?"""
    search = _window(BREATH_SEARCH_SECONDS)
    nearby = voiced[max(0, first - search):first] if side == AFTER_THE_WORD else voiced[last:last + search]
    return bool(nearby.any())


def is_separated_breath(analysis, voiced, first, last):
    """Q1: a cada lado donde hay voz cerca, los agudos tienen que estar separados de ella por un silencio."""
    start, end = first * ENERGY_WINDOW_SECONDS, last * ENERGY_WINDOW_SECONDS
    return all(is_breath(analysis, start, end, side) for side in (AFTER_THE_WORD, BEFORE_THE_WORD)
               if _voice_near(voiced, first, last, side))


def _word_spans(words, voiced, breath_runs):
    """(inicio, fin) de cada palabra en ventanas. Si una respiración separada de la voz ocupa el principio de la
    palabra (X3), la palabra empieza donde termina esa respiración."""
    spans = []
    for word in words:
        first, last = _window(word.start), max(_window(word.start) + 1, _window(word.end))
        for run_first, run_last in breath_runs:
            if run_first <= first + 1 < run_last and not voiced[first:run_last].any():
                first = run_last
        spans.append((first, max(first + 1, last)))
    return spans


def _distance_to(mask):
    """Distancia (en ventanas) de cada ventana a la ventana True más cercana."""
    count = len(mask)
    indexes = np.flatnonzero(mask)
    if not indexes.size:
        return np.full(count, float(count))
    positions = np.arange(count)
    right = np.searchsorted(indexes, positions)
    left_distance = np.where(right > 0, positions - indexes[np.maximum(right - 1, 0)], count)
    right_distance = np.where(right < indexes.size, indexes[np.minimum(right, indexes.size - 1)] - positions, count)
    return np.minimum(left_distance, right_distance).astype(float)


def ramp(values, protected, fade_seconds=PAUSE_FADE_SECONDS):
    """values (0 en lo protegido) con fundidos: nada cambia de golpe y, al lado de lo protegido, se vuelve a 0 de a
    poco. El fundido siempre cae en la pausa, nunca sobre la palabra."""
    fade = max(1, int(round(fade_seconds / ENERGY_WINDOW_SECONDS)))
    smoothed = np.convolve(values, np.ones(fade) / fade, mode="same")
    limit = np.clip(_distance_to(protected) / fade, 0.0, 1.0)
    return np.where(protected, 0.0, smoothed * limit)


def plan_pauses(analysis, words, background_db=0.0, lower_breaths=True, guard_seconds=WORD_GUARD_SECONDS, *,
                protected_spans=()):
    """Qué se protege y cuánto se baja cada ventana del crudo. background_db ≥ 0: cuánto baja el fondo de las pausas."""
    count = len(analysis.energy)
    _, sibilant_excess = excess(analysis)
    voiced = sustained_voice(analysis)
    hiss_runs = find_hiss_runs(analysis)
    breath_runs = [run for run in hiss_runs if is_separated_breath(analysis, voiced, *run)]
    keep = voiced.copy()
    for first, last in hiss_runs:
        if (first, last) not in breath_runs:
            keep[first:last] = True                     # una «s» pegada a la voz
    for first, last in _word_spans(words, voiced, breath_runs):
        keep[max(0, first):min(count, last)] = True
    protected = _dilate(keep, int(round(guard_seconds / ENERGY_WINDOW_SECONDS)))
    for start, end in protected_spans:
        protected[round(start / ENERGY_WINDOW_SECONDS):round(end / ENERGY_WINDOW_SECONDS)] = True
    weight = np.zeros(count)
    breath_mask = np.zeros(count, bool)
    breaths = []
    for first, last in breath_runs:
        free = np.flatnonzero(~protected[first:last])
        if not free.size:
            continue
        first, last = first + int(free[0]), first + int(free[-1]) + 1
        breath_mask[first:last] = True
        if not lower_breaths:
            continue
        weight[first:last] = 1.0
        level = float(10 * np.log10(np.mean(10 ** (sibilant_excess[first:last] / 10))))
        breaths.append(Breath(first * ENERGY_WINDOW_SECONDS, last * ENERGY_WINDOW_SECONDS, level))
    broadband = np.where(protected, 0.0, -float(background_db))
    return PausePlan(keep, protected, ramp(broadband, protected), ramp(weight, protected), breaths, float(background_db),
                     breath_mask)


def breaths_inside(plan, segments):
    """Las respiraciones que caen adentro de los tramos del corte: (número de tramo, respiración)."""
    return [(number, breath) for number, (start, end) in enumerate(segments, start=1) for breath in plan.breaths
            if start <= breath.start and breath.end <= end]
