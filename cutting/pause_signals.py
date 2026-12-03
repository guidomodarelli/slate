"""Señales para saber si una pausa entre dos palabras es a propósito: movimiento en el video y prosodia de la voz.

- **Movimiento:** la diferencia media entre cuadros seguidos (el video achicado a gris), durante la pausa, contra la
  de esa misma toma mientras habla. Cebar el mate o agarrar algo mueve mucho más que hablar a cámara. Se mide SIEMPRE
  en el crudo original del que sale la voz (el que corta cut.py), nunca en un video cortado, unido o renderizado: esos
  pueden tener textos, gráficos, otra pantalla encima (una pieza con --picture de join_clips.py), el zoom con
  desenfoque o el pixelado de un corte, y el movimiento de encima no dice nada de la pausa de la persona (Guido,
  03/12/2026).
- **Energía:** el nivel de la banda de la voz (150–1000 Hz) al principio de la palabra que sigue, contra el promedio
  de las palabras de la frase. Una palabra que se remarca después de una pausa arranca más fuerte.
- **Tono:** la frecuencia de la voz por autocorrelación, en semitonos contra la mediana de la frase. Una palabra
  remarcada sube; una frase que cierra baja.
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
    """ffmpeg no pudo leer los cuadros del video para medir el movimiento."""


@dataclass(frozen=True)
class Motion:
    """Diferencia media entre cuadros seguidos (0–255 de gris), con el segundo de cada una (el del segundo cuadro)."""
    times: np.ndarray
    differences: np.ndarray

    def mean_between(self, start, end):
        """La diferencia media entre start y end (None si no cae ningún cuadro)."""
        inside = (self.times >= start) & (self.times <= end)
        return float(self.differences[inside].mean()) if inside.any() else None

    def peak_between(self, start, end):
        """La diferencia más grande entre start y end (None si no cae ningún cuadro): una acción (agarrar el mate)
        dura menos que la pausa, y el promedio la diluye."""
        inside = (self.times >= start) & (self.times <= end)
        return float(self.differences[inside].max()) if inside.any() else None

    def typical_while_speaking(self, spans):
        """La mediana de las diferencias mientras se habla (spans: [(inicio, fin), …]), o None."""
        inside = np.zeros(len(self.times), bool)
        for start, end in spans:
            inside |= (self.times >= start) & (self.times <= end)
        return float(np.median(self.differences[inside])) if inside.any() else None


def measure_motion(video_path, fps=MOTION_SAMPLE_FPS, size=MOTION_FRAME_SIZE):
    """Lee el video a fps cuadros por segundo, achicado a size (ancho, alto) en gris, y mide la diferencia media entre
    cada cuadro y el anterior. MotionError si ffmpeg no puede."""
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
    """La mediana del tono de la voz entre start y end (Hz), por autocorrelación en cuadros de PITCH_FRAME_SECONDS;
    None si no hay ningún cuadro con voz clara (correlación de al menos PITCH_MIN_CORRELATION)."""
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
    """Cuántos semitonos está higher_hz sobre lower_hz (None si falta alguno)."""
    if not higher_hz or not lower_hz:
        return None
    return float(SEMITONES_PER_OCTAVE * np.log2(higher_hz / lower_hz))


@dataclass(frozen=True)
class Prosody:
    """El salto de la palabra que sigue a la pausa contra la frase: energy_jump_db (su principio contra el promedio de
    las palabras de la frase), pitch_jump_semitones (su tono contra la mediana de la frase) y closing_fall_semitones
    (el tono de la palabra de antes contra la mediana de la frase: negativo si baja). None si no se pudo medir."""
    energy_jump_db: float = None
    pitch_jump_semitones: float = None
    closing_fall_semitones: float = None


def measure_prosody(analysis, samples, phrase_words, before, after):
    """La prosodia alrededor de la pausa entre before y after (palabras con start/end), con la frase phrase_words (las
    palabras del tramo hasta before, desde el principio de su oración)."""
    phrase_level = (10 * np.log10(np.mean([10 ** (mean_db(analysis.voice_band, word.start, word.end) / 10)
                                            for word in phrase_words]))) if phrase_words else None
    onset_end = min(after.end, after.start + PROSODY_ONSET_SECONDS)
    onset_level = mean_db(analysis.voice_band, after.start, max(onset_end, after.start + ENERGY_WINDOW_SECONDS))
    phrase_pitch = pitch_hz(samples, phrase_words[0].start, before.end) if phrase_words else None
    return Prosody(None if phrase_level is None else float(onset_level - phrase_level),
                   semitones(pitch_hz(samples, after.start, after.end), phrase_pitch),
                   semitones(pitch_hz(samples, before.start, before.end), phrase_pitch))
