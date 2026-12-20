"""Read-only timing advice on the cut before any soundtrack or graphics are rendered."""
from bisect import bisect_right
import json
from pathlib import Path

from join_silences import silence_after_voice, silence_before_voice
from reel_contracts import (KINETIC_SOUND_GAP_SECONDS, PAUSE_DECIDED_BY_KEEP_PAUSE, PAUSE_DECIDED_BY_KEEP_PAUSES,
                            PAUSE_DECIDED_BY_KEY, PAUSE_END_KEY, PAUSE_KIND_ACTION, PAUSE_KIND_EMPHASIS, PAUSE_KIND_KEY,
                            PAUSE_MARK_DECISION_KEY, PAUSE_MARK_KEEP, PAUSE_MARK_KEY, PAUSE_START_KEY,
                            PAUSES_LIST_KEY, PAUSES_SUFFIX, WORDS_SUFFIX, companion_path)
from transcript import CUT_TOLERANCE_SECONDS, CutList, Transcript
from thresholds import ANALYSIS_SAMPLE_RATE, JOIN_SILENCE_SEARCH_SECONDS
from voice_analysis import analyze, anchored_speech, load_mono, voice_windows

PHRASE_MS = (20, 40)
COMMA_MS = (50, 80)
SENTENCE_MS = (80, 120)
CLOSING_MARKS = "»”’'\"›)]}"


def _target(words, cut):
    """Allow transcript rounding at a join, but never take the next word starting on the cut."""
    index = bisect_right(words, cut + CUT_TOLERANCE_SECONDS, key=lambda word: word.end) - 1
    while index >= 0 and words[index].start >= cut:
        index -= 1
    if index < 0 or cut - words[index].end > JOIN_SILENCE_SEARCH_SECONDS:
        return None
    text = words[index].text.strip().rstrip(CLOSING_MARKS).rstrip()
    if not text:
        return None
    if text.endswith((".", "!", "?", "…")):
        return SENTENCE_MS
    return COMMA_MS if text.endswith((",", ";", ":")) else PHRASE_MS


def _intentional_cuts(path):
    """Pause timestamps describe the raw source, whereas joins refer to the assembled cut."""
    sidecar = Path(companion_path(path, PAUSES_SUFFIX))
    if not sidecar.exists():
        return set()
    pauses = json.loads(sidecar.read_text(encoding="utf-8"))[PAUSES_LIST_KEY]
    protected = [(float(pause[PAUSE_START_KEY]), float(pause[PAUSE_END_KEY])) for pause in pauses
                 if pause.get(PAUSE_KIND_KEY) in (PAUSE_KIND_ACTION, PAUSE_KIND_EMPHASIS)
                 or pause.get(PAUSE_DECIDED_BY_KEY) in (PAUSE_DECIDED_BY_KEEP_PAUSE, PAUSE_DECIDED_BY_KEEP_PAUSES)
                 or (pause.get(PAUSE_MARK_KEY) or {}).get(PAUSE_MARK_DECISION_KEY) == PAUSE_MARK_KEEP]
    if not protected:
        return set()
    manifest = CutList.load_for(path)
    return {cut for cut, (_, end), (start, _) in zip(manifest.boundaries, manifest.segments, manifest.segments[1:])
            if any(left <= end <= start <= right for left, right in protected)}



def _join_warnings(path, cuts):
    if not cuts:
        return
    transcript = Path(companion_path(path, WORDS_SUFFIX))
    try:
        words = Transcript.load(transcript).words if transcript.exists() else []
        if any(not isinstance(word.text, str) for word in words):
            raise ValueError("Hay palabras sin texto.")
    except (OSError, ValueError, TypeError, KeyError) as error:
        yield f"No pude leer la puntuación. Usaré el límite de {SENTENCE_MS[1]} ms. {error}"
        words = []
    try:
        intentional = _intentional_cuts(path)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        yield f"No pude comprobar las pausas intencionales. Revisá los avisos con el guion. {error}"
        intentional = set()
    samples = load_mono(path)
    duration = len(samples) / ANALYSIS_SAMPLE_RATE
    analysis = analyze(samples)
    speech = anchored_speech(analysis, voice_windows(analysis))
    if not speech.any():
        yield "No se detectó voz para medir las pausas. Revisá las uniones antes de entregar."
        return
    for cut in cuts:
        if cut in intentional or not 0 < cut < duration:
            continue
        before = silence_after_voice(speech, cut)
        after = silence_before_voice(speech, cut)
        milliseconds = round(1000 * (min(before, cut) + min(after, duration - cut)))
        target = _target(words, cut)
        if milliseconds > (target or SENTENCE_MS)[1]:
            guidance = (f"Objetivo: {target[0]}–{target[1]} ms." if target else
                        f"Sin puntuación verificable, el límite es {SENTENCE_MS[1]} ms.")
            limited = max(before, after) >= JOIN_SILENCE_SEARCH_SECONDS
            yield (f"Unión en {cut:.3f} s: {'al menos ' if limited else ''}{milliseconds} ms de silencio. "
                   f"{guidance} Conservá la pausa si es intencional. Si no, revisá el corte antes de entregar.")


def warn_before_mix(path, cuts, events):
    """Warn about adjacent hits even if the cut is missing or its audio cannot be decoded."""
    ordered = sorted(events, key=lambda event: event.time)
    for first, second in zip(ordered, ordered[1:]):
        gap = round(second.time - first.time, 8)
        if gap < KINETIC_SOUND_GAP_SECONDS:
            print(f"  · aviso: {first.kind} en {first.time:.3f} s y {second.kind} en {second.time:.3f} s "
                  f"están a {gap:.3f} s. Separalos al menos {KINETIC_SOUND_GAP_SECONDS:g} s o elegí uno.", flush=True)
    try:
        for warning in _join_warnings(path, cuts):
            print(f"  · aviso: {warning}", flush=True)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"  · aviso: no pude medir el silencio en las uniones de «{path}». Revisá el audio. {error}", flush=True)
