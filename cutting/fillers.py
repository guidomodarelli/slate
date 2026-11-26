"""Muletillas que el modelo no escribe (C2): voz entre dos palabras donde la transcripción no tiene nada.

Parakeet suele omitir los «eh» y los «mmm». Entre el fin de una palabra (donde la voz se apaga) y el inicio de la
siguiente no debería sonar voz; si suena voz sostenida en la banda de la voz (la misma de quiet_pauses y del
verificador), es una muletilla o algo que el modelo no entendió. Solo la banda de la voz: en una habitación
silenciosa los agudos de una respiración llegan a +23 dB y la máscara de habla de la transcripción la tomaba como
muletilla (IMG_4554, 44,39 s). Se listan para decidir en el borrador si se cortan:
para sacarla, el tramo termina en la palabra de antes y el siguiente empieza en la de después.
"""
from dataclasses import dataclass

import cutting_paths  # noqa: F401
from cut_settings import FILLER_EDGE_MARGIN_SECONDS, MIN_FILLER_SECONDS  # noqa: E402
from thresholds import ENERGY_WINDOW_SECONDS  # noqa: E402

SNAP_EPSILON = 1e-9


@dataclass(frozen=True)
class Filler:
    """Voz sin transcribir entre words[before_index] y la palabra siguiente, en segundos del crudo."""
    start: float
    end: float
    before_index: int

    @property
    def duration(self):
        return self.end - self.start


def _runs(mask, first, last):
    """Tramos seguidos de ventanas con voz entre las ventanas first y last (sin incluir last)."""
    runs, run_start = [], None
    for index in range(max(0, first), min(len(mask), last)):
        if mask[index] and run_start is None:
            run_start = index
        elif not mask[index] and run_start is not None:
            runs.append((run_start, index))
            run_start = None
    if run_start is not None:
        runs.append((run_start, min(len(mask), last)))
    return runs


def find_fillers(words, voiced_mask, min_seconds=MIN_FILLER_SECONDS):
    """Voz de al menos min_seconds en el hueco entre dos palabras seguidas (en el orden del crudo)."""
    fillers = []
    for index in range(len(words) - 1):
        gap_start = words[index].end + FILLER_EDGE_MARGIN_SECONDS
        gap_end = words[index + 1].start - FILLER_EDGE_MARGIN_SECONDS
        if gap_end - gap_start < min_seconds:
            continue
        first = int(gap_start / ENERGY_WINDOW_SECONDS + SNAP_EPSILON)
        last = int(gap_end / ENERGY_WINDOW_SECONDS + SNAP_EPSILON)
        for run_first, run_last in _runs(voiced_mask, first, last):
            start, end = run_first * ENERGY_WINDOW_SECONDS, run_last * ENERGY_WINDOW_SECONDS
            if end - start >= min_seconds - SNAP_EPSILON:
                fillers.append(Filler(start, end, index))
    return fillers


def fillers_inside(fillers, placed_segments):
    """Las muletillas que quedan adentro de los tramos que se conservan: (número de tramo, muletilla)."""
    inside = []
    for number, segment in enumerate(placed_segments, start=1):
        for filler in fillers:
            if segment.start <= filler.start and filler.end <= segment.end:
                inside.append((number, filler))
    return inside
