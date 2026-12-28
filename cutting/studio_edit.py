"""Rehearse delivery using only the selected studio track. Return an unapproved candidate."""
import json
from pathlib import Path

import numpy as np

from . import cutting_paths  # noqa: F401
from .voice_timing import retime_voiceover
from reel_contracts import REEL_AUDIO_SAMPLE_RATE, selected_transcript
from studio_audio import Dialogue, selected_samples
from studio_lock import approved_voice, check_selection
from voice_origin import voice_sources


MAX_GAIN_DB = 12


def rehearse(video, *, changes=(), room=None, gain_db=(), on_camera):
    """Fill pauses with room tone from the same take and keep pitch intact.

    The caller cannot pass replacement audio or overwrite a version. Return the source
    digest for comparison only. The new candidate still needs its own listening pass.
    """
    video = Path(video)
    transcript = Path(selected_transcript(str(video)))
    sources = voice_sources(video, video)
    lock = approved_voice(video, video, sources)
    if not lock:
        raise ValueError("Interpretación · Falta la voz de estudio elegida para esta versión.")
    check_selection(video, video, sources, transcript, lock.master)
    words = json.loads(transcript.read_text(encoding="utf-8-sig"))
    rate = REEL_AUDIO_SAMPLE_RATE
    samples = selected_samples(video, lock)
    if changes:
        if on_camera is not False:
            raise ValueError("Interpretación · Conservá la sincronía con los labios. Ajustá solo la intensidad.")
        if (not isinstance(room, (tuple, list)) or len(room) != 2 or not all(type(value) in (float, int) for value in room)
                or not 0 <= room[0] < room[1] <= len(samples) / rate):
            raise ValueError("Interpretación · Indicá un tramo de ambiente sin voz del propio máster.")
        room_samples = samples[round(room[0] * rate):round(room[1] * rate)]
        samples, words = retime_voiceover(samples, rate, words, changes, room_samples)
    if gain_db:
        envelope_points = np.asarray(gain_db, dtype=float)
        if envelope_points.ndim != 2 or envelope_points.shape[1] != 2:
            raise ValueError("Interpretación · Cada punto debe incluir su segundo y la ganancia en dB.")
        positions, levels = envelope_points.T
        if (not np.isfinite(levels).all() or not np.isfinite(positions).all()
                or np.any(np.diff(positions) <= 0) or positions[0] < 0 or positions[-1] > len(samples) / rate
                or np.max(np.abs(levels)) > MAX_GAIN_DB):
            raise ValueError("Interpretación · Revisá el orden, los segundos y la ganancia de la curva en dB.")
        envelope = np.interp(np.arange(len(samples)) / rate, positions, levels)
        samples *= np.power(10, envelope[:, None] / 20)
        if np.max(np.abs(samples)) >= 1:
            raise ValueError("Interpretación · El énfasis satura la voz. Bajá la ganancia de la frase.")
    samples.setflags(write=False)
    return Dialogue(samples, tuple(sources), None), words, lock.master
