"""Prepare isolated dialogue before handing it to any mixing engine."""
from dataclasses import dataclass
import hashlib
import io
import wave

import numpy as np

from reel_contracts import REEL_AUDIO_SAMPLE_RATE, version_destination, video_digest
from studio_lock import check_selection, has_selection
from studio_voice import CHANNELS, decode_audio, prepare_dialogue
from voice_origin import (HUMAN, MASTER_DIGEST, PROCESSED_DIGEST, VOICE_RECORD, VoiceSource,
                          narration_record, processed_path, studio_path, voice_sources)


@dataclass(frozen=True)
class Dialogue:
    """The only speech input to the mix. Audio samples are read-only."""
    samples: np.ndarray
    sources: tuple[VoiceSource, ...]
    master_digest: str | None
    processed_digest: str | None = None

    @property
    def all_human(self):
        return bool(self.sources) and all(item.origin == HUMAN for item in self.sources)

    def record(self):
        evidence = {VOICE_RECORD: narration_record(self.sources, True)}
        if self.master_digest:
            evidence[MASTER_DIGEST] = self.master_digest
        if self.processed_digest:
            evidence[PROCESSED_DIGEST] = self.processed_digest
        return evidence

    def write(self, path):
        """Supply a temporary copy to an engine that requires WAV input."""
        with wave.open(str(path) if hasattr(path, "__fspath__") else path, "wb") as stream:
            stream.setparams((CHANNELS, 2, REEL_AUDIO_SAMPLE_RATE, 0, "NONE", ""))
            pcm = np.clip(np.rint(self.samples * 32768), -32768, 32767)
            stream.writeframes(pcm.astype("<i2").tobytes())


def selected_samples(output, lock):
    """Start every performance edit from the active selection."""
    return decode_audio(studio_path(version_destination(output)), "Voz de estudio", expected_digest=lock.master)


def prepare_voice(media, output, transcript, *, enabled=True):
    """Process raw audio only at first preparation. Never substitute or process a selection twice."""
    witness = processed_path(output)
    output = version_destination(output)
    if not enabled and not has_selection(output):
        return None
    sources = voice_sources(media, output)
    lock = check_selection(output, media, sources, transcript, None, restore=enabled)
    if not enabled:
        return None
    # Use the source for sync validation. Only the resulting dialogue reaches the mixer.
    reference = decode_audio(media, "Preparación de voz")
    master = selected_samples(output, lock) if lock else None
    samples = prepare_dialogue(reference, sources, REEL_AUDIO_SAMPLE_RATE, master)
    samples.setflags(write=False)
    if lock or not any(source.origin == HUMAN for source in sources):
        return Dialogue(samples, tuple(sources), lock.master if lock else None)
    # Preserve the actual first pass for a separate listening review.
    if witness.is_symlink() or witness.parent.is_symlink() or witness.parent.parent.is_symlink():
        raise ValueError("Voz · La pista de revisión debe quedar dentro de esta versión.")
    witness.parent.mkdir(parents=True, exist_ok=True)
    dialogue = Dialogue(samples, tuple(sources), None)
    with io.BytesIO() as stream:
        dialogue.write(stream)
        content = stream.getvalue()
    digest = hashlib.sha256(content).hexdigest()
    if not witness.exists():
        with witness.open("xb") as stream:
            stream.write(content)
    if not witness.is_file() or witness.is_symlink() or video_digest(witness) != digest:
        raise ValueError("Voz · La pista aislada cambió. Conservá la prueba previa y revisá la preparación de esta versión.")
    return Dialogue(samples, dialogue.sources, None, digest)
