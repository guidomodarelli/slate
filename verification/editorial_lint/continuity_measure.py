"""Use the unmixed cut only with a matching rebased manifest, never the soundtrack of the reel."""
from pathlib import Path

import numpy as np

from phrase_continuity import join_warnings
from reel_contracts import (CUTS_MANIFEST_SUFFIX, MANIFEST_PIECE_DURATION_KEY, MANIFEST_SEGMENTS_KEY,
                            MANIFEST_SOURCE_KEY, SOUND_SUFFIX, companion_path, cut_times_in_video, find_cuts_manifest,
                            manifest_pieces, rebase_cuts_manifest)
from thresholds import ANALYSIS_SAMPLE_RATE
from voice_analysis import load_mono


def _cut_for(reel, manifest):
    from checks import load_cuts_manifest

    matches = []
    for folder in {reel.parent, reel.parent.parent / "cuts", reel.parent / "cuts"}:
        for sibling in folder.glob(f"*{CUTS_MANIFEST_SUFFIX}"):
            cut = sibling.with_name(sibling.name[:-len(CUTS_MANIFEST_SUFFIX)] + ".mp4")
            if folder.name != "cuts" and not cut.stem.endswith(("_cut", "_corte")):
                continue
            if cut.resolve() == reel or Path(companion_path(cut, SOUND_SUFFIX)).exists():
                continue
            try:
                candidate = load_cuts_manifest(sibling)
            except (OSError, ValueError):
                continue
            if rebase_cuts_manifest(candidate, str(folder), str(reel.parent)) == manifest:
                matches.append(cut)
    return matches[0] if len(matches) == 1 else None


def _raw_audio(reel, pieces, tolerance):
    segments = []
    for piece in pieces:
        source = (reel.parent / piece[MANIFEST_SOURCE_KEY]).resolve()
        if not source.is_file() or source == reel or Path(companion_path(source, SOUND_SUFFIX)).exists():
            return None
        audio = load_mono(source)
        length = 0
        for start, end in piece[MANIFEST_SEGMENTS_KEY]:
            first, stop = round(start * ANALYSIS_SAMPLE_RATE), round(end * ANALYSIS_SAMPLE_RATE)
            if first < 0 or stop > len(audio) or first >= stop:
                return None
            segments.append(audio[first:stop])
            length += stop - first
        if abs(length / ANALYSIS_SAMPLE_RATE - piece[MANIFEST_PIECE_DURATION_KEY]) > tolerance:
            return None
    return np.concatenate(segments)


def measure_continuity(reel_path, duration, fps):
    """None means the evidence is missing. An empty list is a measured pass."""
    from checks import load_cuts_manifest

    reel = Path(reel_path).resolve()
    path = find_cuts_manifest(reel)
    if not path:
        return None
    try:
        manifest = load_cuts_manifest(path)
        pieces = manifest_pieces(manifest)
        tolerance = 2 / fps
        if not pieces or abs(sum(piece[MANIFEST_PIECE_DURATION_KEY] for piece in pieces) - duration) > tolerance:
            return None
        cuts = [round(time, 6) for time in cut_times_in_video(manifest)]
        if not cuts:
            return []
        cut = _cut_for(reel, manifest)
        samples = None
        if cut and cut.is_file():
            try:
                samples = load_mono(cut)
            except (OSError, RuntimeError):
                samples = None
        if samples is None or abs(len(samples) / ANALYSIS_SAMPLE_RATE - duration) > tolerance:
            samples = _raw_audio(reel, pieces, tolerance)
        if samples is None or abs(len(samples) / ANALYSIS_SAMPLE_RATE - duration) > tolerance:
            return None
        return list(join_warnings(reel, cuts, samples=samples, pause_source=cut))
    except (OSError, RuntimeError, ValueError, TypeError, KeyError):
        return None
