"""Use the unmixed cut only with a matching rebased manifest, never the soundtrack of the reel."""
from pathlib import Path

import numpy as np

from phrase_continuity import intentional_cuts, join_warnings
from reel_contracts import (CUT_SUFFIX, CUTS_FOLDER, CUTS_MANIFEST_SUFFIX, JOINED_PATH_KEYS, JOINED_PIECES_KEY,
                            MANIFEST_PIECE_DURATION_KEY, MANIFEST_SEGMENTS_KEY, MANIFEST_SOURCE_KEY, PAUSES_SUFFIX,
                            PIECES_FOLDER, SOUND_SUFFIX, WORDS_SUFFIX, companion_path, cut_times_in_video, find_cuts_manifest,
                            manifest_pieces, rebase_cuts_manifest)
from thresholds import ANALYSIS_SAMPLE_RATE
from voice_analysis import load_mono
from reel_contracts import EDITORIAL_SUFFIX
from sound_checks import voice_record
from studio_lock import has_selection, verify_narration
from voice_origin import MASTER_DIGEST, processed_path


def _cut_for(reel, manifest):
    from checks import load_cuts_manifest

    matches = []
    folders = {reel.parent, reel.parent.parent / CUTS_FOLDER, reel.parent / CUTS_FOLDER}
    if reel.parent.parent.name == PIECES_FOLDER:
        folders.add(reel.parent.parent.parent / CUTS_FOLDER)
    for folder in folders:
        for sibling in folder.glob(f"*{CUTS_MANIFEST_SUFFIX}"):
            cut = sibling.with_name(sibling.name[:-len(CUTS_MANIFEST_SUFFIX)] + ".mp4")
            if folder.name != CUTS_FOLDER and not cut.stem.endswith(CUT_SUFFIX):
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


def _same_timing(cut, video):
    """A selected studio master can keep the cut's marks only if its words still align."""
    from checks import load_words

    def times(media):
        return [(word.start, word.end) for word in load_words(companion_path(media, WORDS_SUFFIX))]

    if cut is None or not Path(companion_path(cut, WORDS_SUFFIX)).is_file():
        return False
    original = times(cut)
    return bool(original) and original == times(video)


def _segments(folder, manifest):
    """Mirror the four decimal places used by piece_join when flattening segments."""
    return [((folder / piece[MANIFEST_SOURCE_KEY]).resolve(), round(start, 4), round(end, 4))
            for piece in manifest_pieces(manifest) for start, end in piece[MANIFEST_SEGMENTS_KEY]]


def _protected_indices(path, manifest, active=frozenset()):
    """Map internal boundaries by segment index, preserving rendered offsets and repeated pieces."""
    from checks import load_cuts_manifest

    if path in active:
        raise ValueError("Hay un ciclo en las listas de piezas.")
    expected = _segments(path.parent, manifest)
    protected = set()
    offset = 0
    video_key, list_key = JOINED_PATH_KEYS
    for piece in manifest[JOINED_PIECES_KEY]:
        child = (path.parent / piece[list_key]).resolve()
        original = load_cuts_manifest(child)
        segments = _segments(child.parent, original)
        if not segments or expected[offset:offset + len(segments)] != segments:
            raise ValueError("Los segmentos de la pieza ya no coinciden con el reel.")
        if original.get(JOINED_PIECES_KEY):
            indices = _protected_indices(child, original, active | {path})
        else:
            video = (path.parent / piece[video_key]).resolve()
            source = video if Path(companion_path(video, PAUSES_SUFFIX)).exists() else _cut_for(video, original)
            if piece.get(MASTER_DIGEST) and source != video and not _same_timing(source, video):
                source = video
            kept = intentional_cuts(source or video, original)
            indices = [index for index, time in enumerate(cut_times_in_video(original)) if round(time, 6) in kept]
        protected.update(offset + index for index in indices)
        offset += len(segments)
    if offset != len(expected):
        raise ValueError("La lista de piezas no cubre el reel.")
    return protected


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
        if has_selection(reel) or processed_path(reel).exists():
            editorial = Path(companion_path(reel, EDITORIAL_SUFFIX)).is_file()
            record = voice_record(reel, editorial=editorial)
            reference = verify_narration(reel, record, True)
            if reference:
                samples = load_mono(reference)
                if abs(len(samples) / ANALYSIS_SAMPLE_RATE - duration) > tolerance:
                    return None
                # First-pass processing never moves a word. Only a selected performance
                # may have changed its timing relative to the original cut.
                if record.get(MASTER_DIGEST) and not _same_timing(cut, reel):
                    cut = None
        if samples is None and cut and cut.is_file():
            try:
                samples = load_mono(cut)
            except (OSError, RuntimeError):
                samples = None
        if samples is None or abs(len(samples) / ANALYSIS_SAMPLE_RATE - duration) > tolerance:
            samples = _raw_audio(reel, pieces, tolerance)
        if samples is None or abs(len(samples) / ANALYSIS_SAMPLE_RATE - duration) > tolerance:
            return None
        protected = set()
        if manifest.get(JOINED_PIECES_KEY):
            indices = _protected_indices(Path(path).resolve(), manifest)
            protected = {cuts[index] for index in indices}
        return list(join_warnings(reel, cuts, samples=samples, pause_source=cut, protected=protected))
    except (OSError, RuntimeError, ValueError, TypeError, KeyError):
        return None
