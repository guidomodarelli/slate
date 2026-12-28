"""Keep the isolated dialogue and source decisions across a join of finished videos."""
import json
from pathlib import Path
import wave

import numpy as np

from reel_contracts import (EDITORIAL_SUFFIX, JOINED_PIECES_KEY, REEL_AUDIO_SAMPLE_RATE, VIDEO_DIGEST, WORDS_SUFFIX,
                            companion_path, video_digest)
from sound_checks import joined_audio, voice_record
from studio_audio import pcm_bytes
from studio_lock import has_selection, verify_narration
from studio_match import MAX_PADDING_SECONDS, verify_mix
from studio_voice import CHANNELS, decode_audio
from voice_origin import (HUMAN, MASTER_DIGEST, PROCESSED_DIGEST, VOICE_RECORD, manifest_sources,
                          narration_record, processed_path)


def _public_evidence(video):
    """Unmanaged external pieces may have an editorial report but no managed voice."""
    report = Path(companion_path(video, EDITORIAL_SUFFIX))
    if not report.exists():
        return joined_audio(video)
    audio = json.loads(report.read_text(encoding="utf-8-sig")).get("audio") or {}
    return voice_record(video, editorial=True) if VOICE_RECORD in audio else None


def _section(piece, record, length):
    """Measure against the original isolated speech. Never extract a stem from a mixed MP4."""
    reference = verify_narration(piece.path, record, True)
    if reference is None:
        # Standalone generated speech has no studio target. Preserve its timeline without
        # counting its words, soundtrack or effects as evidence for human speech.
        return np.zeros((length, CHANNELS), dtype=np.float32)
    verify_mix(piece.path, reference)
    digest = record.get(MASTER_DIGEST) or record[PROCESSED_DIGEST]
    samples = decode_audio(reference, "Unión de locuciones", expected_digest=digest)
    if abs(len(samples) - length) > REEL_AUDIO_SAMPLE_RATE * MAX_PADDING_SECONDS:
        raise ValueError(f"Revisá la duración de la voz de {Path(piece.path).name} antes de unir.")
    if len(samples) < length:
        return np.pad(samples, ((0, length - len(samples)), (0, 0)))
    return samples[:length]


def stage_voice(pieces, records, cuts, targets, staged, words_paths):
    """Return the joined record and stage its WAV in the same transaction as the MP4."""
    if records is None:
        records = [_public_evidence(piece.path) for piece in pieces]
    if not any((record and VOICE_RECORD in record) or processed_path(piece.path).exists()
               or has_selection(piece.path) for piece, record in zip(pieces, records, strict=True)):
        return {}
    sources = manifest_sources(targets["cuts"], cuts, targets["video"])
    result = {VOICE_RECORD: narration_record(sources, True)}
    sections = []
    elapsed = 0
    for piece, record, metadata, words in zip(pieces, records, cuts[JOINED_PIECES_KEY],
                                               words_paths or [None] * len(pieces), strict=True):
        if not record or not record.get(VOICE_RECORD):
            raise ValueError(f"Falta la preparación de voz de {Path(piece.path).name}. Revisá la pieza antes de unir.")
        if words and record.get(MASTER_DIGEST) and video_digest(words) != video_digest(companion_path(piece.path, WORDS_SUFFIX)):
            raise ValueError(f"La transcripción de {Path(piece.path).name} difiere de la voz de estudio elegida.")
        stop = elapsed + piece.frames / piece.fps
        length = round(stop * REEL_AUDIO_SAMPLE_RATE) - round(elapsed * REEL_AUDIO_SAMPLE_RATE)
        sections.append(_section(piece, record, length))
        metadata.update({key: record[key] for key in (VIDEO_DIGEST, MASTER_DIGEST, PROCESSED_DIGEST, VOICE_RECORD)
                         if key in record})
        elapsed = stop
    if not any(source.origin == HUMAN for source in sources):
        return result
    target = processed_path(staged["video"])
    target.parent.mkdir(parents=True, exist_ok=True)
    staged["voice"] = str(target)
    with wave.open(str(target), "wb") as stream:
        stream.setparams((CHANNELS, 2, REEL_AUDIO_SAMPLE_RATE, 0, "NONE", ""))
        for samples in sections:
            stream.writeframesraw(pcm_bytes(samples))
    result[PROCESSED_DIGEST] = video_digest(staged["voice"])
    return result
