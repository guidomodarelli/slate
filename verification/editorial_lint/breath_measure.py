"""What is measured in the raw files behind the reel: the breaths a cut kept at full volume.

The reel's own audio carries music and effects, so the voice is measured in each raw file of the cuts list, segment by
segment, with the same voice analysis as the verifier. Only the stretches cut.py does not lower count: from the start
of a segment to its first voice, from its last voice to its end, and the parts of a transcript word without voice,
minus the breaths cut.py's own pause plan lowers (cutting/quiet_pauses.py, the same plan the cut applied)."""
import os
import sys

import numpy as np

from reel_contracts import (MANIFEST_LOWER_BREATHS_KEY, MANIFEST_OPTIONS_KEY, MANIFEST_PIECE_DURATION_KEY,
                            MANIFEST_SEGMENTS_KEY, MANIFEST_SOURCE_KEY, MANIFEST_TRANSCRIPTION_KEY, find_cuts_manifest,
                            manifest_pieces)
from thresholds import BREATH_MIN_TIMBRE_SECONDS, ENERGY_WINDOW_SECONDS, SIBILANT_EXCESS_DB
from voice_analysis import analyze, anchored_speech, load_mono, speech_windows

from .constants import (KEPT_BREATH_UNDER_VOICE_DB, KEPT_BREATH_WARN_SECONDS, KEPT_SOUND_ABOVE_ROOM_DB,
                        STRONG_VOICE_LEVEL_PERCENTILE)


def _window(seconds):
    return int(round(seconds / ENERGY_WINDOW_SECONDS))


def _runs(mask):
    edges = np.flatnonzero(np.diff(np.concatenate([[0], np.asarray(mask, np.int8), [0]])))
    return list(zip(edges[::2].tolist(), edges[1::2].tolist()))


def loud_voice(analysis, voice):
    """The voice mask without the glued sound that opens a run of voice KEPT_BREATH_UNDER_VOICE_DB or more under the
    strong voice: an inhalation anchored_speech joined to the next word because no silence separates them. What
    comes after the loud voice in the same run stays voice: it is the word fading out (the «o» of «tuyo»)."""
    if not voice.any():
        return voice
    level = float(np.percentile(analysis.energy[voice], STRONG_VOICE_LEVEL_PERCENTILE))
    loud = voice & (analysis.energy >= level - KEPT_BREATH_UNDER_VOICE_DB)
    kept = np.array(voice, bool)
    for run_first, run_end in _runs(voice):
        first_loud = np.flatnonzero(loud[run_first:run_end])
        kept[run_first:run_first + (first_loud[0] if first_loud.size else run_end - run_first)] = False
    return kept


CUTTING_FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "cutting")


def lowered_breaths(analysis, words, lower_breaths=True):
    """Per 10 ms window of the raw file: True where cut.py lowers a breath (its own pause plan, plan_pauses, with the
    same words). Those are not kept at full volume, wherever they fall."""
    if not lower_breaths:
        return np.zeros(len(analysis.energy), bool)
    if CUTTING_FOLDER not in sys.path:
        sys.path.insert(0, CUTTING_FOLDER)
    from quiet_pauses import plan_pauses   # cutting/ imports verification/: import it when measuring

    return np.asarray(plan_pauses(analysis, words, lower_breaths=True).breath_weight) > 0


def kept_breaths_in_segment(analysis, voice, words, start, end, lowered=None):
    """[(raw start, raw end), …] of the sound without voice the segment [start, end) keeps where cut.py does not lower
    it, each of at least KEPT_BREATH_WARN_SECONDS. voice is the loud_voice mask of the raw file and lowered, the
    lowered_breaths mask (None: nothing lowered)."""
    first, last = _window(start), min(_window(end), len(voice))
    if last <= first:
        return []
    audible = analysis.energy[first:last] - analysis.floor_db >= KEPT_SOUND_ABOVE_ROOM_DB
    spoken = voice[first:last]
    unlowered = np.zeros(last - first, bool)
    voiced = np.flatnonzero(spoken)
    if voiced.size == 0:
        unlowered[:] = True
    else:
        unlowered[:voiced[0]] = True                  # before the first voice of the segment
        unlowered[voiced[-1] + 1:] = True             # after its last voice
    for word in words:                                # the transcript took it for a word: cut.py guards it
        if word.end > start and word.start < end:
            unlowered[max(0, _window(word.start) - first):max(0, _window(word.end) - first)] = True
    if lowered is not None:
        unlowered &= ~lowered[first:last]
    candidate = audible & ~spoken & unlowered
    minimum = _window(KEPT_BREATH_WARN_SECONDS)
    return [((first + run_first) * ENERGY_WINDOW_SECONDS, (first + run_end) * ENERGY_WINDOW_SECONDS)
            for run_first, run_end in _runs(candidate) if run_end - run_first >= minimum]


def measure_kept_breaths(reel_path):
    """[(video start, video end, raw file name), …] of the breaths kept at full volume, or None if the reel has no
    readable cuts list with its raw files (then it cannot be measured)."""
    from checks import load_cuts_manifest, load_words   # checks imports this package: import it when measuring

    manifest_path = find_cuts_manifest(reel_path)
    if manifest_path is None:
        return None
    try:
        manifest = load_cuts_manifest(manifest_path)
        pieces = manifest_pieces(manifest)
    except (OSError, ValueError):
        return None
    if not pieces:
        return None
    folder = os.path.dirname(os.path.abspath(manifest_path))
    found, offset, cache = [], 0.0, {}
    for piece in pieces:
        source = os.path.normpath(os.path.join(folder, piece[MANIFEST_SOURCE_KEY]))
        try:
            words = load_words(os.path.normpath(os.path.join(folder, piece[MANIFEST_TRANSCRIPTION_KEY])))
            if source not in cache:
                analysis = analyze(load_mono(source))
                speech = speech_windows(analysis, SIBILANT_EXCESS_DB, BREATH_MIN_TIMBRE_SECONDS)
                options = piece.get(MANIFEST_OPTIONS_KEY) or manifest.get(MANIFEST_OPTIONS_KEY) or {}
                cache[source] = (analysis, loud_voice(analysis, anchored_speech(analysis, speech)),
                                 lowered_breaths(analysis, words, bool(options.get(MANIFEST_LOWER_BREATHS_KEY, True))))
        except (OSError, ValueError, RuntimeError):
            return None
        analysis, voice, lowered = cache[source]
        elapsed = offset
        for start, end in piece[MANIFEST_SEGMENTS_KEY]:
            for breath_start, breath_end in kept_breaths_in_segment(analysis, voice, words, start, end, lowered):
                found.append((elapsed + breath_start - start, elapsed + breath_end - start, os.path.basename(source)))
            elapsed += end - start
        offset += float(piece[MANIFEST_PIECE_DURATION_KEY])
    return found
