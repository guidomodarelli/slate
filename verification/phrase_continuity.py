"""Shared sentence-level join timing on unmixed audio, before rendering and during final verification."""
from bisect import bisect_right
import json
from pathlib import Path

from join_silences import silence_after_voice, silence_before_voice
from reel_contracts import (MANIFEST_SEGMENTS_KEY, PAUSE_MARK_SHORTEN, PAUSE_DECIDED_BY_KEEP_PAUSE,
                            PAUSE_DECIDED_BY_KEEP_PAUSES, cut_times_in_video, find_cuts_manifest, manifest_pieces,
                            PAUSE_DECIDED_BY_KEY, PAUSE_END_KEY, PAUSE_KIND_ACTION, PAUSE_KIND_EMPHASIS, PAUSE_KIND_KEY,
                            PAUSE_MARK_DECISION_KEY, PAUSE_MARK_KEEP, PAUSE_MARK_KEY, PAUSE_START_KEY,
                            PAUSES_LIST_KEY, PAUSES_SUFFIX, WORDS_SUFFIX, companion_path)

from thresholds import ANALYSIS_SAMPLE_RATE, JOIN_SILENCE_SEARCH_SECONDS
from voice_pacing import CLOSING_MARKS, natural_pacing, join_advice
from voice_analysis import analyze, anchored_speech, load_mono, voice_windows

CUT_TOLERANCE_SECONDS = .05
PHRASE_MS = (20, 40)
COMMA_MS = (50, 80)
SENTENCE_MS = (80, 120)


def previous_text(words, cut):
    """Allow transcript rounding at a join, but never take the next word starting on the cut."""
    index = bisect_right(words, cut + CUT_TOLERANCE_SECONDS, key=lambda word: word.end) - 1
    while index >= 0 and words[index].start >= cut:
        index -= 1
    if index < 0 or cut - words[index].end > JOIN_SILENCE_SEARCH_SECONDS:
        return None
    text = words[index].text.strip().rstrip(CLOSING_MARKS).rstrip()
    if not text:
        return None
    return text


def _target(words, cut):
    text = previous_text(words, cut)
    if not text:
        return None
    if text.endswith((".", "!", "?", "…")):
        return SENTENCE_MS
    return COMMA_MS if text.endswith((",", ";", ":")) else PHRASE_MS


def _keep(pause):
    decision = (pause.get(PAUSE_MARK_KEY) or {}).get(PAUSE_MARK_DECISION_KEY)
    if decision == PAUSE_MARK_SHORTEN:
        return False
    return (decision == PAUSE_MARK_KEEP
            or pause.get(PAUSE_DECIDED_BY_KEY) in (PAUSE_DECIDED_BY_KEEP_PAUSE, PAUSE_DECIDED_BY_KEEP_PAUSES)
            or pause.get(PAUSE_KIND_KEY) in (PAUSE_KIND_ACTION, PAUSE_KIND_EMPHASIS))


def intentional_cuts(path, manifest=None):
    """Pause timestamps describe the raw source, whereas joins refer to the assembled cut."""
    sidecar = Path(companion_path(path, PAUSES_SUFFIX))
    if not sidecar.exists():
        return set()
    pauses = json.loads(sidecar.read_text(encoding="utf-8"))[PAUSES_LIST_KEY]
    protected = [(float(pause[PAUSE_START_KEY]), float(pause[PAUSE_END_KEY])) for pause in pauses
                 if _keep(pause)]
    if not protected:
        return set()
    if manifest is None:
        manifest = json.loads(Path(find_cuts_manifest(path)).read_text(encoding="utf-8"))
    pieces = manifest_pieces(manifest)
    if len(pieces) != 1:
        raise ValueError("No se puede atribuir la pausa a una única fuente.")
    segments = pieces[0][MANIFEST_SEGMENTS_KEY]
    return {round(cut, 6) for cut, (_, end), (start, _) in zip(cut_times_in_video(manifest), segments, segments[1:])
            if any(left <= end <= start <= right for left, right in protected)}


def join_warnings(path, cuts, *, samples=None, pause_source=None, protected=()):
    """Return (cut time, warning), using None for a limitation of the evidence."""
    if not cuts:
        return
    from checks import load_words
    natural = natural_pacing(path)
    transcript = Path(companion_path(path, WORDS_SUFFIX))
    try:
        words = load_words(transcript) if transcript.exists() else []
        if any(word.end < word.start for word in words) or any(
                first.end > second.end for first, second in zip(words, words[1:])):
            raise ValueError("Los tiempos de las palabras están desordenados.")
    except (OSError, ValueError, TypeError, KeyError) as error:
        guidance = "Revisá el corte con el crudo." if natural else f"Usaré el límite de {SENTENCE_MS[1]} ms."
        yield None, f"No pude leer la puntuación. {guidance} {error}"
        words = []
    try:
        pause_path = pause_source or path
        if not Path(companion_path(pause_path, PAUSES_SUFFIX)).exists():
            pause_path = path
        intentional = intentional_cuts(pause_path)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        yield None, f"No pude comprobar las pausas intencionales. Revisá los avisos con el guion. {error}"
        intentional = set()
    intentional.update(protected)
    if samples is None:
        samples = load_mono(path)
    duration = len(samples) / ANALYSIS_SAMPLE_RATE
    analysis = analyze(samples)
    speech = anchored_speech(analysis, voice_windows(analysis))
    if not speech.any():
        yield None, "No se detectó voz para medir las pausas. Revisá las uniones antes de entregar."
        return
    for cut in cuts:
        if cut in intentional or not 0 < cut < duration:
            continue
        before = silence_after_voice(speech, cut)
        after = silence_before_voice(speech, cut)
        milliseconds = round(1000 * (min(before, cut) + min(after, duration - cut)))
        if natural:
            text = previous_text(words, cut)
            if not text or max(before, after) >= JOIN_SILENCE_SEARCH_SECONDS:
                yield None, f"Unión en {cut:.3f} s sin dos bordes de voz y puntuación verificables. Escuchá el crudo."
            else:
                advice = join_advice(text, cut, before, after)
                if advice:
                    yield cut, advice
            continue
        target = _target(words, cut)
        if milliseconds > (target or SENTENCE_MS)[1]:
            guidance = (f"Objetivo: {target[0]}–{target[1]} ms." if target else
                        f"Sin puntuación verificable, el límite es {SENTENCE_MS[1]} ms.")
            limited = max(before, after) >= JOIN_SILENCE_SEARCH_SECONDS
            yield cut, (f"Unión en {cut:.3f} s: {'al menos ' if limited else ''}{milliseconds} ms de silencio. "
                        f"{guidance} Conservá la pausa si es intencional. Si no, revisá el corte antes de entregar.")
