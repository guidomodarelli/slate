"""Silencio en cada unión y cada corte interno del reel: de la voz de un lado a la del otro (chequeo «Pausas»).

Reel «skill», 03/12/2026 (Guido: «el gancho tiene que ser lo más de corrido posible […] pasa, no sé si medio segundo o
un segundo, y es mucho tiempo»): con los cortes al ras cada unión deja ~0,15–0,20 s, pero 12 de 22 dejaban 0,4–0,9 s
porque el corte arrancaba en un ruido de boca que la transcripción tomaba como palabra. Se mide en el crudo de cada
lado, con la voz de las palabras (anchored_speech: sin ruidos de boca, chasquidos ni respiraciones sueltas; una «s»
cuenta como voz), y se avisa (no es un error: una pausa larga puede ser a propósito) desde MAX_JOIN_SILENCE_SECONDS.
"""
from dataclasses import dataclass

import numpy as np

from results import OK, WARNING, CheckResult
from thresholds import ENERGY_WINDOW_SECONDS, JOIN_SILENCE_SEARCH_SECONDS, MAX_JOIN_SILENCE_SECONDS
from voice_analysis import anchored_speech, voice_windows

SAME_POINT_SECONDS = 0.001
CHECK_NAME = "Pausas"


@dataclass(frozen=True)
class CutSide:
    """Un tramo en el orden del reel: de qué crudo (label para el mensaje, analysis de su voz), dónde empieza y termina
    en el crudo y en qué segundo del reel termina."""
    label: str
    source_key: str
    analysis: object
    start: float
    end: float
    reel_end: float


def _speech(analysis, cache):
    key = id(analysis)
    if key not in cache:
        cache[key] = anchored_speech(analysis, voice_windows(analysis))
    return cache[key]


def silence_after_voice(speech, end, search=JOIN_SILENCE_SEARCH_SECONDS):
    """Segundos entre el fin de la última voz antes de end y end (search si no hay voz en ese tramo)."""
    last = int(np.floor(end / ENERGY_WINDOW_SECONDS))
    first = max(0, last - int(round(search / ENERGY_WINDOW_SECONDS)))
    voiced = np.flatnonzero(np.asarray(speech[first:min(last, len(speech))], bool))
    return search if not len(voiced) else max(0.0, end - (first + voiced[-1] + 1) * ENERGY_WINDOW_SECONDS)


def silence_before_voice(speech, start, search=JOIN_SILENCE_SEARCH_SECONDS):
    """Segundos entre start y el arranque de la primera voz después (search si no hay voz en ese tramo)."""
    first = max(0, int(np.floor(start / ENERGY_WINDOW_SECONDS)))
    last = min(len(speech), first + int(round(search / ENERGY_WINDOW_SECONDS)))
    voiced = np.flatnonzero(np.asarray(speech[first:last], bool))
    return search if not len(voiced) else max(0.0, (first + voiced[0]) * ENERGY_WINDOW_SECONDS - start)


def long_joins(sides):
    """[(segundo del reel, silencio, antes, después, etiqueta del lado de antes, del de después)] de cada unión o corte
    interno con más de MAX_JOIN_SILENCE_SECONDS. Dos tramos seguidos del mismo crudo que se tocan no son un corte."""
    cache, found = {}, []
    for current, following in zip(sides, sides[1:]):
        if current.source_key == following.source_key and abs(current.end - following.start) < SAME_POINT_SECONDS:
            continue
        before = silence_after_voice(_speech(current.analysis, cache), current.end)
        after = silence_before_voice(_speech(following.analysis, cache), following.start)
        if before + after > MAX_JOIN_SILENCE_SECONDS:
            found.append((current.reel_end, before + after, before, after, current.label, following.label))
    return found


def check_join_silences(sides):
    """El chequeo «Pausas»: un aviso por cada unión o corte con más de MAX_JOIN_SILENCE_SECONDS de silencio."""
    joins = max(0, len(sides) - 1)
    found = long_joins(sides)
    if not found:
        return CheckResult(CHECK_NAME, OK, f"{joins} cortes y uniones: ninguno deja más de "
                                           f"{MAX_JOIN_SILENCE_SECONDS:.2f} s de silencio entre la voz de un lado y la "
                                           "del otro")
    lines = [f"en el segundo {second:.2f} del video quedan {total:.2f} s de silencio entre la voz de {before_label} y "
             f"la de {after_label} ({before:.2f} s antes del corte y {after:.2f} s después): achicalo si no es a "
             "propósito (cortá de nuevo con la transcripción nueva o con menos aire)"
             for second, total, before, after, before_label, after_label in found]
    return CheckResult(CHECK_NAME, WARNING, "\n".join(lines))
