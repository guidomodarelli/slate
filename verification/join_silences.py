"""Silence at each join and each internal cut of the reel: from the voice on one side to the other's («Pausas» check).

Reel «skill», 03/12/2026 (Guido: «el gancho tiene que ser lo más de corrido posible […] pasa, no sé si medio segundo o
un segundo, y es mucho tiempo»): with tight cuts each join leaves ~0.15–0.20 s, but 12 of 22 left 0.4–0.9 s because
the cut started on a mouth noise the transcription took for a word. It is measured on each side's raw file, with the
words' voice (anchored_speech: without mouth noises, clicks or loose breaths; an «s» counts as voice), and it warns
(it is not an error: a long pause may be intentional) from MAX_JOIN_SILENCE_SECONDS.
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
    """A segment in the reel's order: which raw file (label for the message, analysis of its voice), where it starts
    and ends in the raw file and at which second of the reel it ends."""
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
    """Seconds between the end of the last voice before end and end (search if there is no voice in that span)."""
    last = int(np.floor(end / ENERGY_WINDOW_SECONDS))
    first = max(0, last - int(round(search / ENERGY_WINDOW_SECONDS)))
    voiced = np.flatnonzero(np.asarray(speech[first:min(last, len(speech))], bool))
    return search if not len(voiced) else max(0.0, end - (first + voiced[-1] + 1) * ENERGY_WINDOW_SECONDS)


def silence_before_voice(speech, start, search=JOIN_SILENCE_SEARCH_SECONDS):
    """Seconds between start and the onset of the first voice after it (search if there is no voice in that span)."""
    first = max(0, int(np.floor(start / ENERGY_WINDOW_SECONDS)))
    last = min(len(speech), first + int(round(search / ENERGY_WINDOW_SECONDS)))
    voiced = np.flatnonzero(np.asarray(speech[first:last], bool))
    return search if not len(voiced) else max(0.0, (first + voiced[0]) * ENERGY_WINDOW_SECONDS - start)


def long_joins(sides):
    """[(reel second, silence, before, after, label of the side before, of the side after)] of each join or internal
    cut with more than MAX_JOIN_SILENCE_SECONDS. Two consecutive segments of the same raw file that touch are not a
    cut."""
    cache, found = {}, []
    for current, following in zip(sides, sides[1:]):
        if current.source_key == following.source_key and abs(current.end - following.start) < SAME_POINT_SECONDS:
            continue
        before = silence_after_voice(_speech(current.analysis, cache), current.end)
        after = silence_before_voice(_speech(following.analysis, cache), following.start)
        if before + after > MAX_JOIN_SILENCE_SECONDS:
            found.append((current.reel_end, before + after, before, after, current.label, following.label))
    return found


def check_join_silences(sides, manifest_path=None):
    """The «Pausas» check: a warning for each join or cut with more than MAX_JOIN_SILENCE_SECONDS of silence."""
    from voice_pacing import natural_pacing
    if manifest_path and natural_pacing(manifest_path):
        return _check_natural(sides, manifest_path)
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


def _check_natural(sides, manifest_path):
    """Apply the same listening advice to the raw sources as to the cut."""
    from checks import load_words
    from phrase_continuity import previous_text, intentional_cuts
    from reel_contracts import CUTS_MANIFEST_SUFFIX, WORDS_SUFFIX
    from voice_pacing import join_advice
    from results import INFO
    stem = str(manifest_path).removesuffix(CUTS_MANIFEST_SUFFIX)
    try:
        words = load_words(stem + WORDS_SUFFIX)
        protected = intentional_cuts(stem + ".mp4")
    except (OSError, ValueError, TypeError, KeyError) as error:
        return CheckResult(CHECK_NAME, INFO, f"No pude comparar las uniones con sus palabras y marcas. {error}")
    cache, warnings = {}, []
    for current, following in zip(sides, sides[1:]):
        if current.source_key == following.source_key and abs(current.end - following.start) < SAME_POINT_SECONDS:
            continue
        cut = current.reel_end
        if round(cut, 6) in protected:
            continue
        before = silence_after_voice(_speech(current.analysis, cache), current.end)
        after = silence_before_voice(_speech(following.analysis, cache), following.start)
        text = previous_text(words, cut)
        if not text or max(before, after) >= JOIN_SILENCE_SEARCH_SECONDS:
            warnings.append(f"En {cut:.3f} s falta evidencia de voz o puntuación. Escuchá los dos segmentos.")
            continue
        advice = join_advice(text, cut, before, after)
        if advice:
            warnings.append(advice)
    return CheckResult(CHECK_NAME, WARNING if warnings else OK,
                       "\n".join(warnings) or "Sin desvíos en las uniones medidas de voz a voz.")
