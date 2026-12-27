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

from thresholds import (ANALYSIS_SAMPLE_RATE, BREATH_BAND_HZ, BREATH_MAX_TILT_DB, BREATH_MIN_TIMBRE_SECONDS,
                      BREATH_PAUSE_AFTER_VOICE_SECONDS, BREATH_PAUSE_BEFORE_VOICE_SECONDS, BREATH_SEARCH_SECONDS,
                      CLOSING_DROP_DB, CLOSING_LEVEL_PERCENTILE, CLOSING_MIN_SPEECH_SECONDS, CLOSING_REFERENCE_SECONDS,
                      CLOSING_SECONDS,
                      ENERGY_SMOOTHING_WINDOWS, ENERGY_WINDOW_SECONDS, FFMPEG, MIN_SUSTAINED_VOICE_SECONDS,
                      NOISE_FLOOR_PERCENTILE, SIBILANT_BAND_HZ, SIBILANT_EXCESS_DB, SPECTRUM_FRAME_SAMPLES,
                      STRONG_VOICE_PERCENTILE, STRONG_VOICE_RANGE_DB, VOICE_BAND_HZ, VOICE_EXCESS_DB)

SILENT_DB = -120.0
POWER_EPSILON = 1e-12
BEFORE_THE_WORD = "antes"     # el agudo está antes de la palabra (principio de un tramo)
AFTER_THE_WORD = "despues"    # el agudo está después de la palabra (final de un tramo)


@dataclass
class VoiceAnalysis:
    """Series por ventana de 10 ms (en dB) y el nivel de la habitación de cada una.

    breath_band (1–2,5 kHz) sirve para separar una inhalación de una «s» (speech_windows); None en un análisis armado
    a mano sin esa banda, y entonces no se separan."""
    energy: np.ndarray
    voice_band: np.ndarray
    sibilant_band: np.ndarray
    floor_db: float
    room_voice_db: float
    room_sibilant_db: float
    breath_band: np.ndarray = None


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


def closing_level_warning(energy, words):
    """Compare the level under spoken words, not the music tail or individual consonants.

    Both the dry cut and the mix have a transcript on the same clock. A level change flags
    a listening check, never a diagnosis about which track or performance caused it.
    """
    if not words:
        return None
    end = max(word.end for word in words)
    start = end - CLOSING_SECONDS
    reference_start = start - CLOSING_REFERENCE_SECONDS
    if not np.isfinite(end) or reference_start < 0 or end > (len(energy) + 1) * ENERGY_WINDOW_SECONDS:
        return None
    # Only the last two phrases need a time grid, even for a long source recording.
    first = int(reference_start / ENERGY_WINDOW_SECONDS)
    last = int(end / ENERGY_WINDOW_SECONDS) + 1
    energy = energy[first:last]
    times = (np.arange(len(energy)) + first + .5) * ENERGY_WINDOW_SECONDS
    spoken = np.zeros(len(energy), dtype=bool)
    for word in words:
        if word.end > reference_start and word.start < end:
            left, right = np.searchsorted(times, [word.start, word.end])
            spoken[left:right] = True
    before = energy[spoken & (times >= reference_start) & (times < start)]
    closing = energy[spoken & (times >= start) & (times < end)]
    if min(len(before), len(closing)) * ENERGY_WINDOW_SECONDS < CLOSING_MIN_SPEECH_SECONDS:
        return None
    drop = np.percentile(before, CLOSING_LEVEL_PERCENTILE) - np.percentile(closing, CLOSING_LEVEL_PERCENTILE)
    if drop >= CLOSING_DROP_DB:
        return (f"En el cierre ({start:.2f}–{end:.2f} s) el nivel durante las palabras baja {drop:.1f} dB "
                "respecto del tramo anterior. Compará la voz sola y la mezcla. Si se pierde la frase, ajustá solo la voz.")
    return None


def _band_series(samples, count):
    """Energía de las bandas de voz, de «s» y de respiración por ventana (espectro con ventana de Hann)."""
    hop = int(ANALYSIS_SAMPLE_RATE * ENERGY_WINDOW_SECONDS)
    padded = np.pad(samples, (0, SPECTRUM_FRAME_SAMPLES))
    frames = sliding_window_view(padded, SPECTRUM_FRAME_SAMPLES)[::hop][:count]
    spectrum = np.abs(np.fft.rfft(frames * np.hanning(SPECTRUM_FRAME_SAMPLES), axis=1)) ** 2
    frequencies = np.fft.rfftfreq(SPECTRUM_FRAME_SAMPLES, 1 / ANALYSIS_SAMPLE_RATE)

    def band(low, high):
        return _to_db(spectrum[:, (frequencies >= low) & (frequencies < high)].sum(axis=1))

    return band(*VOICE_BAND_HZ), band(*SIBILANT_BAND_HZ), band(*BREATH_BAND_HZ)


def analyze(samples):
    energy = energy_db(samples)
    voice_band, sibilant_band, breath_band = _band_series(samples, len(energy))
    return VoiceAnalysis(energy, voice_band, sibilant_band,
                         float(np.percentile(energy, NOISE_FLOOR_PERCENTILE)),
                         float(np.percentile(voice_band, NOISE_FLOOR_PERCENTILE)),
                         float(np.percentile(sibilant_band, NOISE_FLOOR_PERCENTILE)),
                         breath_band)


def voice_windows(analysis, sibilant_excess_db=SIBILANT_EXCESS_DB):
    """¿Suena la voz en cada ventana de 10 ms? Mismo criterio que los cortes: la banda de la voz o la de las «s»
    sube por encima del tono de la habitación. No mira el volumen general: una «tu» o una «s» suave tienen poca
    energía total, pero igual suben en su banda; un golpe grave o el zumbido, no.

    sibilant_excess_db: con un valor más alto, una respiración (agudos sin voz) deja de contar como voz."""
    return ((analysis.voice_band - analysis.room_voice_db >= VOICE_EXCESS_DB)
            | (analysis.sibilant_band - analysis.room_sibilant_db >= sibilant_excess_db))


def _runs(mask):
    """Corridas de True de una máscara, como pares (primera ventana, ventana siguiente a la última)."""
    edges = np.flatnonzero(np.diff(np.concatenate([[0], np.asarray(mask, np.int8), [0]])))
    return list(zip(edges[::2].tolist(), edges[1::2].tolist()))


def _power_mean_db(series):
    return float(10 * np.log10(np.mean(10 ** (np.asarray(series, np.float64) / 10)) + POWER_EPSILON))


def _sounds_like_breath(analysis, first, after_last):
    """¿El tramo de solo agudos [first, after_last) suena como una inhalación y no como una «s»?

    Una «s» tiene la energía arriba de 2,5 kHz; una inhalación, entre 1 y 2,5 kHz. Se compara, en el tramo, la banda
    de las «s» con la de la respiración (en promedio de potencia): si la de las «s» no le saca más de
    BREATH_MAX_TILT_DB, es una inhalación. Sin la banda de la respiración, no se sabe."""
    if analysis.breath_band is None:
        return False
    tilt = (_power_mean_db(analysis.sibilant_band[first:after_last])
            - _power_mean_db(analysis.breath_band[first:after_last]))
    return tilt < BREATH_MAX_TILT_DB


def speech_windows(analysis, sibilant_excess_db, min_breath_seconds):
    """¿Se habla en cada ventana de 10 ms? Como voice_windows, pero un tramo de solo agudos (sin vocal) de al menos
    min_breath_seconds que suena como una inhalación (_sounds_like_breath) no cuenta como habla. Con eso se distingue
    también en una habitación muy silenciosa, donde una inhalación sube tanto como una «s» sobre la habitación (X3:
    hasta +33 dB en IMG_4554). Los tramos más cortos se dejan: una «f», una «j» o una «h» aspirada también tienen la
    energía abajo, pero duran menos que una inhalación."""
    vowel = analysis.voice_band - analysis.room_voice_db >= VOICE_EXCESS_DB
    fricative = (analysis.sibilant_band - analysis.room_sibilant_db >= sibilant_excess_db) & ~vowel
    speech = vowel | fricative
    min_windows = _window_index(min_breath_seconds)
    for first, after_last in _runs(fricative):
        if after_last - first >= min_windows and _sounds_like_breath(analysis, first, after_last):
            speech[first:after_last] = False
    return speech


def _window_index(seconds):
    return int(round(seconds / ENERGY_WINDOW_SECONDS))


def strong_voice_windows(analysis):
    """Does the strong voice sound in each window? The voice band within STRONG_VOICE_RANGE_DB of the
    STRONG_VOICE_PERCENTILE percentile of the raw file's voiced windows, sustained for at least
    MIN_SUSTAINED_VOICE_SECONDS. A mouth noise, a click or a breath does not reach it (thresholds.py, «Real voice»)."""
    vowel = analysis.voice_band - analysis.room_voice_db >= VOICE_EXCESS_DB
    if not vowel.any():
        return np.zeros(len(analysis.voice_band), bool)
    level = float(np.percentile(analysis.voice_band[vowel], STRONG_VOICE_PERCENTILE))
    strong = vowel & (analysis.voice_band >= level - STRONG_VOICE_RANGE_DB)
    return _sustained(strong, max(1, _window_index(MIN_SUSTAINED_VOICE_SECONDS)))


def anchored_speech(analysis, speech):
    """speech (a speech mask per window) without what is not a word: each sound with strong voice
    (strong_voice_windows) stays, plus the ones glued to one of those, before with less than
    BREATH_PAUSE_BEFORE_VOICE_SECONDS of silence (a soft initial consonant) or after with up to
    BREATH_PAUSE_AFTER_VOICE_SECONDS (the final «s»), chained. A mouth noise, a click, a breath or an outside noise,
    apart from the voice and without strong voice, goes away: so each word's start and end are those of its voice."""
    speech = np.asarray(speech, bool)
    strong = strong_voice_windows(analysis)
    runs = _runs(speech)
    kept = [bool(strong[first:after_last].any()) for first, after_last in runs]
    max_gap_before = _window_index(BREATH_PAUSE_BEFORE_VOICE_SECONDS)
    max_gap_after = _window_index(BREATH_PAUSE_AFTER_VOICE_SECONDS)
    for index in range(len(runs) - 2, -1, -1):        # glued before the voice, from back to front
        if not kept[index] and kept[index + 1] and runs[index + 1][0] - runs[index][1] < max_gap_before:
            kept[index] = True
    for index in range(1, len(runs)):                 # glued after the voice
        if not kept[index] and kept[index - 1] and runs[index][0] - runs[index - 1][1] <= max_gap_after:
            kept[index] = True
    anchored = np.zeros(len(speech), bool)
    for (first, after_last), keep in zip(runs, kept):
        anchored[first:after_last] = keep
    return anchored


def _sustained(mask, minimum_windows):
    """La máscara sin las corridas más cortas que minimum_windows (un pico suelto no es voz)."""
    kept = np.zeros_like(mask)
    edges = np.flatnonzero(np.diff(np.concatenate([[0], mask.astype(np.int8), [0]])))
    for begin, finish in zip(edges[::2], edges[1::2]):
        if finish - begin >= minimum_windows:
            kept[begin:finish] = True
    return kept


def _longest_run(mask):
    """Largo (en ventanas) de la corrida de True más larga."""
    if not mask.any():
        return 0
    edges = np.flatnonzero(np.diff(np.concatenate([[0], mask.astype(np.int8), [0]])))
    return int((edges[1::2] - edges[::2]).max())


def is_breath(analysis, start_seconds, end_seconds, side):
    """¿Los agudos de ese tramo son una respiración y no una «s» de la palabra?

    side dice dónde está la palabra: AFTER_THE_WORD si el tramo está después de ella (final de un corte) y
    BEFORE_THE_WORD si está antes (principio de un corte). Es respiración si entre el tramo y la voz sostenida de la
    palabra hay un silencio de al menos BREATH_PAUSE_AFTER_VOICE_SECONDS (o BREATH_PAUSE_BEFORE_VOICE_SECONDS): una «s»
    está pegada a la vocal. Si no hay voz cerca (BREATH_SEARCH_SECONDS), no se sabe y no se toma como respiración.
    """
    voice_excess = analysis.voice_band - analysis.room_voice_db
    sibilant_excess = analysis.sibilant_band - analysis.room_sibilant_db
    sustained_voice = _sustained(voice_excess >= VOICE_EXCESS_DB,
                                 max(1, _window_index(MIN_SUSTAINED_VOICE_SECONDS)))
    silent = (voice_excess < VOICE_EXCESS_DB) & (sibilant_excess < SIBILANT_EXCESS_DB)
    search = _window_index(BREATH_SEARCH_SECONDS)
    if side == AFTER_THE_WORD:
        first = _window_index(start_seconds)
        lookback = sustained_voice[max(0, first - search):first]
        if not lookback.any():
            return False
        voice_end = max(0, first - search) + int(np.flatnonzero(lookback)[-1]) + 1
        return _longest_run(silent[voice_end:first]) >= _window_index(BREATH_PAUSE_AFTER_VOICE_SECONDS)
    last = _window_index(end_seconds)
    lookahead = sustained_voice[last:last + search]
    if not lookahead.any():
        return False
    voice_start = last + int(np.flatnonzero(lookahead)[0])
    return _longest_run(silent[last:voice_start]) >= _window_index(BREATH_PAUSE_BEFORE_VOICE_SECONDS)


def is_breath_by_timbre(analysis, start_seconds, end_seconds):
    """¿Los agudos de ese tramo son una inhalación por cómo suenan, aunque esté pegada a la voz (X4)?

    is_breath pide un silencio entre la respiración y la voz porque por el nivel no se distingue de una «s» larga; por
    el timbre sí (_sounds_like_breath). Cuenta si cada tramo de solo agudos que toca [start, end) suena como una
    inhalación y dura al menos BREATH_MIN_TIMBRE_SECONDS: una «j» o una «h» aspirada también tienen la energía abajo,
    pero duran menos. Además tiene que sonar como una inhalación la parte del tramo que cae en [start, end): si la
    inhalación pasa sin silencio a una «s», las dos quedan en el mismo tramo y el promedio dice «inhalación», pero un
    corte adentro de la «s» se la come. Lo usa el verificador en el borde de un corte; el corte, para bajar las
    respiraciones, sigue con is_breath (una inhalación pegada a la voz se deja como está)."""
    if analysis.breath_band is None:
        return False
    margin = _window_index(BREATH_SEARCH_SECONDS)
    first = max(0, _window_index(start_seconds))
    last = max(first + 1, _window_index(end_seconds))
    begin, finish = max(0, first - margin), min(len(analysis.sibilant_band), last + margin)
    vowel = analysis.voice_band[begin:finish] - analysis.room_voice_db >= VOICE_EXCESS_DB
    fricative = (analysis.sibilant_band[begin:finish] - analysis.room_sibilant_db >= SIBILANT_EXCESS_DB) & ~vowel
    touching = [(begin + run_first, begin + run_end) for run_first, run_end in _runs(fricative)
                if begin + run_first < last and begin + run_end > first]
    min_windows = _window_index(BREATH_MIN_TIMBRE_SECONDS)
    return bool(touching) and all(
        run_end - run_first >= min_windows and _sounds_like_breath(analysis, run_first, run_end)
        and _sounds_like_breath(analysis, max(run_first, first), min(run_end, last))
        for run_first, run_end in touching)


def room_margin_db(analysis):
    """Cuántos dB está la voz (la mediana del volumen de las ventanas con voz) sobre el tono de la habitación, o None
    si no hay voz."""
    voiced = analysis.voice_band - analysis.room_voice_db >= VOICE_EXCESS_DB
    if not voiced.any():
        return None
    return float(np.median(analysis.energy[voiced]) - analysis.floor_db)


def mean_db(series, start_seconds, end_seconds):
    """Promedio (en potencia, devuelto en dB) de una serie por ventana entre dos tiempos."""
    first = max(0, int(start_seconds / ENERGY_WINDOW_SECONDS))
    last = min(len(series), max(first + 1, int(np.ceil(end_seconds / ENERGY_WINDOW_SECONDS))))
    if first >= len(series):
        return SILENT_DB
    return float(10 * np.log10(np.mean(10 ** (series[first:last] / 10)) + POWER_EPSILON))
