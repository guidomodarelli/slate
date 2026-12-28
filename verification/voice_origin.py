"""Resolve the origin of each recording independently from the profile or the speaker's appearance."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess

from reel_contracts import (
    MANIFEST_PIECES_KEY,
    MANIFEST_PIECE_DURATION_KEY,
    MANIFEST_SOURCE_KEY,
    find_cuts_manifest,
    project_files,
    video_digest,
)
from thresholds import FFPROBE

HUMAN = "real"
GENERATED = "generada"
SOURCE_FIELD = "voz"
ORIGIN_TAGS = {
    "voice_origin",
    "speech_source",
    "voice_provider",
    "encoded_by",
    "encoder",
}
VOICE_RECORD = "narration"
MASTER_DIGEST = "studio_master_sha256"
STUDIO_LIFT_DB = 1.5
PROCESSED_DIGEST = "processed_voice_sha256"
STUDIO = "estudio"
UNCHANGED = "original"


@dataclass(frozen=True)
class VoiceSource:
    """One time span in the actual cut, bound to the recording that supplied it."""

    digest: str
    origin: str
    duration: float | None


def _declarations(output):
    """Read only source-bound decisions, never an unqualified profile-wide identity."""
    known = {}
    for path in project_files(Path(output).parent):
        for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
            key, _, value = line.partition(":")
            if key.strip().casefold() != SOURCE_FIELD:
                continue
            origin, _, digest = value.strip().casefold().partition("|")
            digest = digest.strip()
            origin = origin.strip()
            if origin not in {HUMAN, GENERATED} or not re.fullmatch(
                "[0-9a-f]{64}", digest
            ):
                raise ValueError(
                    "Voz · En project.txt usá «voz: real | huella SHA-256» o «voz: generada | huella SHA-256»."
                )
            if known.setdefault(digest, origin) != origin:
                raise ValueError(
                    f"Voz · Hay orígenes incompatibles para {digest[:12]} en project.txt."
                )
    return known


def _tagged_origin(path):
    """Use explicit production metadata. Names, timbre and camera model are inconclusive."""
    command = [
        FFPROBE,
        "-v",
        "error",
        "-select_streams",
        "a",
        "-show_entries",
        "format_tags:stream_tags",
        "-of",
        "json",
        str(path),
    ]
    result = subprocess.run(command, capture_output=True)
    if result.returncode:
        raise ValueError(
            f"Voz · ffprobe no pudo leer el origen del audio de {path.name}. Revisá el archivo."
        )
    metadata = json.loads(result.stdout)
    origins = set()
    for entry in [metadata.get("format", {}), *metadata.get("streams", [])]:
        for tag, value in entry.get("tags", {}).items():
            key = tag.casefold()
            if key not in ORIGIN_TAGS:
                continue
            marker = str(value).strip().casefold()
            if re.search(r"\beleven\s*labs\b", marker):
                origins.add(GENERATED)
            if key in {"voice_origin", "speech_source"}:
                if marker in {"human", "recorded", HUMAN}:
                    origins.add(HUMAN)
                if marker in {"synthetic", "tts", GENERATED}:
                    origins.add(GENERATED)
    return origins.pop() if len(origins) == 1 else None


def voice_sources(media, output):
    """Recover the same decision when the original is moved, reused or recut."""
    path = find_cuts_manifest(str(media))
    entries = [{}]
    if path:
        manifest = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        if not isinstance(manifest, dict):
            raise ValueError("Voz · Revisá el formato de la lista de cortes.")
        entries = manifest.get(MANIFEST_PIECES_KEY, [manifest])
    if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
        raise ValueError("Voz · Revisá las fuentes de las piezas en la lista de cortes.")
    known = _declarations(output)
    checked = {}
    sources = []
    for entry in entries:
        file = (
            Path(path).parent / entry[MANIFEST_SOURCE_KEY]
            if path and entry.get(MANIFEST_SOURCE_KEY)
            else Path(media)
        ).resolve()
        if file not in checked:
            digest = video_digest(file)
            origin = known.get(digest) or _tagged_origin(file)
            if not origin:
                raise ValueError(
                    f"Voz · Falta saber si la grabación {digest[:12]} es real o generada. "
                    f"Preguntá una vez y registrá en project.txt «voz: real | {digest}» "
                    "o «voz: generada | la misma huella»."
                )
            checked[file] = digest, origin
        duration = entry.get(MANIFEST_PIECE_DURATION_KEY)
        if len(entries) > 1 and (
            type(duration) not in (int, float) or not 0 < duration < float("inf")
        ):
            raise ValueError(
                "Voz · Revisá la duración de cada pieza antes de separar las locuciones."
            )
        sources.append(VoiceSource(*checked[file], duration))
    if not sources:
        raise ValueError("Voz · Faltan las fuentes de las piezas del montaje.")
    return sources


def narration_record(sources, studio_enabled):
    """Keep the disposition of each source next to the digest of this export."""
    return [
        {
            "source": item.digest,
            "origin": item.origin,
            "duration": item.duration,
            "treatment": STUDIO
            if studio_enabled and item.origin == HUMAN
            else UNCHANGED,
        }
        for item in sources
    ]


def processed_path(video):
    """Isolated comparison track for a new mix. Its presence does not indicate approval."""
    return Path(video).parent / "review" / "avances" / "voice-processed.wav"


def studio_path(video):
    return Path(video).parent / "review" / "avances" / "voice-studio.wav"
