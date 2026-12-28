"""Rehearse delivery using only the selected studio track. Return an unapproved candidate."""
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path

import numpy as np

from . import cutting_paths  # noqa: F401
from .voice_timing import TimingChange, retime_voiceover
from reel_contracts import REEL_AUDIO_SAMPLE_RATE, selected_transcript
from studio_audio import Dialogue, pcm_bytes, selected_samples
from studio_lock import approved_voice, check_selection
from studio_voice import decode_audio
from voice_origin import CADENCE_SUFFIX, voice_sources


MAX_GAIN_DB = 12


@dataclass(frozen=True, kw_only=True)
class Rehearsal(Dialogue):
    """Keep the exact source transcript and operations together with an audition."""
    recipe: dict

    def write(self, path):
        """Write a new audition only. The prepared mix still requires a separate selection."""
        target = Path(path)
        plan = target.with_suffix(CADENCE_SUFFIX)
        if target.suffix.lower() != ".wav" or plan.exists() or plan.is_symlink():
            raise ValueError("Interpretación · Usá un nombre de WAV libre para la prueba y su mapa temporal.")
        payload = json.dumps(self.recipe, ensure_ascii=False, allow_nan=False)
        with target.open("xb") as audio:
            super().write(audio)
        with plan.open("x", encoding="utf-8") as sidecar:
            sidecar.write(payload)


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
    original = transcript.read_bytes()
    changes = tuple(changes)
    samples, words = _perform(selected_samples(video, lock), json.loads(original), changes, room, gain_db, on_camera)
    recipe = dict(source=lock.master, transcript=original.decode("utf-8"), room=room, on_camera=on_camera,
                  changes=[asdict(change) for change in changes], gain_db=gain_db)
    return Rehearsal(samples, tuple(sources), None, recipe=recipe), words, lock.master


def verify_rehearsal(payload, prior, archive, transcript, candidate):
    """Replay using the *previously approved* WAV, never a path or replacement supplied by the plan."""
    try:
        plan = json.loads(payload)
        original = plan["transcript"].encode("utf-8")
        if plan["source"] != prior.master or hashlib.sha256(original).hexdigest() != prior.transcript:
            raise ValueError("Interpretación · El mapa no corresponde a la voz y palabras elegidas para este corte.")
        changes = [TimingChange(**item) for item in plan["changes"]]
        samples, words = _perform(decode_audio(archive, "Ensayo de estudio", expected_digest=prior.master),
                                  json.loads(original), changes, plan["room"], plan["gain_db"], plan["on_camera"])
    except (KeyError, TypeError, AttributeError, json.JSONDecodeError) as error:
        raise ValueError("Interpretación · El mapa temporal está incompleto. Recuperá el ensayo original.") from error
    if words != json.loads(transcript):
        raise ValueError("Interpretación · La transcripción del ensayo no sigue su mapa temporal.")
    if pcm_bytes(samples) != pcm_bytes(candidate):
        raise ValueError("Interpretación · La voz del ensayo difiere de los ajustes sobre el máster elegido.")


def _perform(samples, words, changes, room, gain_db, on_camera):
    """Use exactly the same operations for the audition and the independent replay."""
    rate = REEL_AUDIO_SAMPLE_RATE
    if type(on_camera) is not bool:
        raise ValueError("Interpretación · Indicá si hay labios visibles antes de modificar la voz.")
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
    return samples, words
