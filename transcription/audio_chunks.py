"""Parte el audio en tramos para el modelo, siempre en un silencio de verdad.

El modelo transcribe mejor tramos de pocos segundos, pero si un tramo termina adentro de una palabra el modelo no
escucha su final: el fin de la palabra sale antes de tiempo y, encima, mal escrita. Por eso cada borde de tramo va en
el medio del silencio más largo que haya entre MIN_CHUNK_SECONDS y MAX_CHUNK_SECONDS desde el borde anterior. Solo si
en ese rango no hay ningún silencio (alguien que habla de corrido 20 s) se corta en el momento más bajo de volumen, y
se avisa.
"""
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Chunk:
    """Un tramo, en segundos. forced: no había silencio y se cortó en el momento más bajo de volumen."""
    start: float
    end: float
    forced: bool = False


def silent_runs(voiced, min_windows):
    """Rangos [primera, última) de ventanas seguidas sin voz, de al menos min_windows ventanas."""
    runs = []
    index = 0
    total = len(voiced)
    while index < total:
        if voiced[index]:
            index += 1
            continue
        first = index
        while index < total and not voiced[index]:
            index += 1
        if index - first >= min_windows:
            runs.append((first, index))
    return runs


def _best_boundary(voiced, energy, runs, lowest, highest):
    """Ventana donde cortar entre lowest y highest: el medio del silencio más largo (el último si empatan)."""
    candidates = [(last - first, (first + last) // 2) for first, last in runs if lowest <= (first + last) // 2 <= highest]
    if candidates:
        return max(candidates)[1], False
    short_runs = [(last - first, (first + last) // 2) for first, last in silent_runs(voiced[lowest:highest + 1], 1)]
    if short_runs:
        return lowest + max(short_runs)[1], True
    return lowest + int(np.argmin(energy[lowest:highest + 1])), True


def split_into_chunks(voiced, energy, window_seconds, total_seconds, min_chunk_seconds, max_chunk_seconds,
                      min_silence_seconds):
    """Tramos que cubren todo el audio, sin huecos ni solapes, cortados en silencios.

    voiced y energy van por ventana (de window_seconds); total_seconds es la duración real del audio (puede terminar
    a mitad de una ventana)."""
    total_windows = len(voiced)
    min_windows = max(1, int(round(min_chunk_seconds / window_seconds)))
    max_windows = max(min_windows, int(round(max_chunk_seconds / window_seconds)))
    runs = silent_runs(voiced, max(1, int(round(min_silence_seconds / window_seconds))))
    chunks = []
    first = 0
    while total_windows - first > max_windows:
        boundary, forced = _best_boundary(voiced, energy, runs, first + min_windows, first + max_windows)
        chunks.append(Chunk(first * window_seconds, boundary * window_seconds, forced))
        first = boundary
    chunks.append(Chunk(first * window_seconds, total_seconds))
    return chunks
