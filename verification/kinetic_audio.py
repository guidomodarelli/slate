"""Shared timing advice. A deliberate run of quiet clicks never hides another nearby effect."""
from collections import defaultdict
from dataclasses import dataclass

from reel_contracts import (KINETIC_SOUND_GAP_SECONDS, SOUND_EFFECT_GESTURE_KEY, SOUND_EFFECT_KIND_KEY,
                            SOUND_EFFECT_LEVEL_KEY, SOUND_EFFECT_TIME_KEY, SOUND_LEVEL_SUBTLE)

# Two or three discrete taps can articulate a single action or a short spoken list.
TAP_KINDS = ("click", "tick", "pop")
MIN_TAP_GAP_SECONDS = .12
MAX_TAP_COUNT = 3
# Observed first six effects in a 48 s reel: 1.52–1.65 s between unrelated accents.
# Flag the mechanical pattern for a listen, never infer rhythm or musical intent from it.
REGULAR_GAPS = 5
GAP_SPREAD_SECONDS = .15


@dataclass(frozen=True)
class RecordedCue:
    time: float
    kind: str
    level: str
    gesture: str | None

    @classmethod
    def from_record(cls, effect):
        return cls(float(effect[SOUND_EFFECT_TIME_KEY]), effect.get(SOUND_EFFECT_KIND_KEY),
                   effect.get(SOUND_EFFECT_LEVEL_KEY), effect.get(SOUND_EFFECT_GESTURE_KEY))


def _tap_groups(ordered):
    groups = defaultdict(list)
    for index, cue in enumerate(ordered):
        if isinstance(cue.gesture, str) and cue.gesture.strip():
            groups[cue.gesture].append(index)
    for name, indexes in groups.items():
        if not 2 <= len(indexes) <= MAX_TAP_COUNT or indexes[-1] - indexes[0] != len(indexes)-1:
            continue
        taps = [ordered[index] for index in indexes]
        if (all(cue.kind in TAP_KINDS and cue.level == SOUND_LEVEL_SUBTLE for cue in taps)
                and taps[-1].time - taps[0].time < KINETIC_SOUND_GAP_SECONDS
                and all(round(right.time - left.time, 8) >= MIN_TAP_GAP_SECONDS
                        for left, right in zip(taps, taps[1:]))):
            yield name


def ungrouped_bursts(cues, window):
    """Only exempt a window made up of the same verified gesture. A fourth sound remains audible."""
    ordered = sorted(cues, key=lambda cue: cue.time)
    groups = set(_tap_groups(ordered))
    for first, middle, third in zip(ordered, ordered[1:], ordered[2:]):
        if third.time - first.time <= window and not (
                isinstance(first.gesture, str) and first.gesture in groups
                and first.gesture == middle.gesture == third.gesture):
            yield first.time, third.time


def _regular_runs(times):
    gaps = [right - left for left, right in zip(times, times[1:])]
    start = end = None
    for index in range(len(gaps) - REGULAR_GAPS + 1):
        window = gaps[index:index+REGULAR_GAPS]
        if round(max(window)-min(window), 8) <= GAP_SPREAD_SECONDS:
            if start is None:
                start = times[index]
            end = times[index+REGULAR_GAPS]
        elif start is not None:
            yield start, end
            start = None
    if start is not None:
        yield start, end


def timing_warnings(cues):
    """Inspect all pairs in range, then judge spacing between actions independently of the taps."""
    ordered = sorted(cues, key=lambda cue: cue.time)
    groups = set(_tap_groups(ordered))
    beats = []
    for index, first in enumerate(ordered):
        grouped = isinstance(first.gesture, str) and first.gesture in groups
        if not grouped or index == 0 or ordered[index-1].gesture != first.gesture:
            beats.append(first.time)
        for following in range(index+1, len(ordered)):
            second = ordered[following]
            gap = round(second.time-first.time, 8)
            if gap >= KINETIC_SOUND_GAP_SECONDS:
                break
            if grouped and second.gesture == first.gesture:
                continue
            yield (f"Efectos muy juntos en {first.time:.2f} y {second.time:.2f} s "
                   f"({first.kind} y {second.kind}, a {gap:.3f} s). Revisá si alcanza con el acento principal.")
    for start, end in _regular_runs(beats):
        yield (f"Efectos a intervalos casi iguales de {start:.2f} a {end:.2f} s. Escuchá si se anticipan los golpes. "
               "Seguí los cambios del relato o justificá el pulso intencional.")
