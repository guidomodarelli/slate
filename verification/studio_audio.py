"""Prepare isolated dialogue before handing it to any mixing engine."""
from dataclasses import dataclass
import hashlib
import io
from pathlib import Path
import wave

import numpy as np

from reel_contracts import REEL_AUDIO_SAMPLE_RATE, version_destination, video_digest
from studio_lock import check_selection, has_selection
from studio_voice import CHANNELS, decode_audio, prepare_dialogue, validate_master
from voice_origin import (HUMAN, MASTER_DIGEST, PROCESSED_DIGEST, VOICE_RECORD, VoiceSource,
                          narration_record, processed_path, studio_path, voice_sources)


@dataclass(frozen=True)
class Dialogue:
    """The only speech input to the mix. Audio samples are read-only."""
    samples: np.ndarray
    sources: tuple[VoiceSource, ...]
    master_digest: str | None
    processed_digest: str | None = None
    label: str = "locución de estudio"

    @property
    def all_human(self):
        return bool(self.sources) and all(item.origin == HUMAN for item in self.sources)

    def require_ready(self):
        """Keep rehearsal samples outside the mix until the selection has been recorded."""
        if self.samples.flags.writeable or (any(source.origin == HUMAN for source in self.sources)
                and not (self.master_digest or self.processed_digest)):
            raise ValueError("Voz · Esa prueba todavía no está confirmada. Prepará la pista de estudio antes de mezclar.")

    def record(self):
        self.require_ready()
        if not self.sources:
            return {}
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
            stream.writeframes(pcm_bytes(self.samples))


def pcm_bytes(samples):
    """Encode the same signed 16-bit samples for isolated, mixed and joined tracks."""
    pcm = np.clip(np.rint(samples * 32768), -32768, 32767)
    return pcm.astype("<i2").tobytes()


def selected_samples(output, lock):
    """Start every performance edit from the active selection."""
    return decode_audio(studio_path(version_destination(output)), "Voz de estudio", expected_digest=lock.master)


def prepare_voice(media, output, transcript, *, enabled=True):
    """Process raw audio only at first preparation. Never substitute or process a selection twice."""
    witness = processed_path(output)
    output = version_destination(output)
    if not enabled:
        if has_selection(output):
            check_selection(output, media, voice_sources(media, output), transcript, None)
        original = decode_audio(media, "Conservación de la pista original")
        original.setflags(write=False)
        return Dialogue(original, (), None, label=Path(media).name)
    sources = voice_sources(media, output)
    lock = check_selection(output, media, sources, transcript, None, restore=True)
    # Use the source for sync validation. Only the resulting dialogue reaches the mixer.
    reference = decode_audio(media, "Preparación de voz")
    master = selected_samples(output, lock) if lock else None
    if lock and lock.cadence:
        # This WAV and word clock passed an exact replay at selection. Comparing
        # them to unshifted raw samples would reject intentional pauses.
        validate_master(reference, sources, master)
        samples = master
    else:
        samples = prepare_dialogue(reference, sources, REEL_AUDIO_SAMPLE_RATE, master)
    samples.setflags(write=False)
    if lock or not any(source.origin == HUMAN for source in sources):
        return Dialogue(samples, tuple(sources), lock.master if lock else None, label=Path(media).name)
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
    return Dialogue(samples, dialogue.sources, None, digest, label=Path(media).name)
