"""Bind a listening decision to a cut. Neither the mix nor its report can grant approval."""
from dataclasses import dataclass, replace
import hashlib
import json
from pathlib import Path
import re
import shutil

from reel_contracts import (CUTS_FOLDER, VERSION_FOLDER_PATTERN, MANIFEST_PIECES_KEY, MANIFEST_SEGMENTS_KEY,
                            find_cuts_manifest, project_files, selected_transcript, version_destination, video_digest)
from studio_voice import decode_audio, prepare_dialogue, validate_master
from reel_contracts import REEL_AUDIO_SAMPLE_RATE
from voice_origin import (CADENCE_SUFFIX, HUMAN, MASTER_DIGEST, PROCESSED_DIGEST, STUDIO, VOICE_RECORD,
                          narration_record, piece_scope, processed_path, studio_path, voice_sources)

LOCK = "voz-estudio"
DIGEST = re.compile("[a-f0-9]{64}")


@dataclass(frozen=True)
class StudioLock:
    """Independent selection shared across versions of the same edit."""
    timeline: str
    master: str
    transcript: str
    cadence: str | None = None

    def identity(self):
        """Bind the replay receipt to one cut, approved waveform and transcript."""
        return {"timeline": self.timeline, "master": self.master, "transcript": self.transcript}


def cut_key(media, sources):
    """Identify ordered sections and all sources independently of folder names."""
    path = find_cuts_manifest(str(media))
    manifest = json.loads(Path(path).read_text(encoding="utf-8-sig")) if path else {}
    pieces = manifest.get(MANIFEST_PIECES_KEY, [manifest])
    rows = [(item.digest, item.duration, piece.get(MANIFEST_SEGMENTS_KEY, []))
            for item, piece in zip(sources, pieces, strict=True)]
    return hashlib.sha256(json.dumps(rows, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def has_selection(output):
    """Find a selection even if the edit omits the story or disables voice processing."""
    output = version_destination(output)
    if studio_path(output).exists() or studio_path(output).is_symlink():
        return True
    return any(line.partition(":")[0].strip().casefold() == LOCK
               for project in project_files(output.parent)
               for line in Path(project).read_text(encoding="utf-8-sig").splitlines())


def approved_voice(output, media, sources):
    """Local decisions take precedence over the project default for the same cut."""
    output = version_destination(output)
    key = cut_key(media, sources)
    match = VERSION_FOLDER_PATTERN.fullmatch(Path(output).parent.name)
    version = int(match.group(1)) if match else 0
    scope = piece_scope(output)
    for project in project_files(Path(output).parent):
        records = {}
        for line in Path(project).read_text(encoding="utf-8-sig").splitlines():
            field, _, value = line.partition(":")
            if field.strip().casefold() != LOCK:
                continue
            fields = [token.strip() for token in value.split("|")]
            tag, _, owner = fields[0].partition("/")
            if (len(fields) not in (4, 5) or not re.fullmatch("v[0-9]+", tag) or ("/" in fields[0] and not owner)
                    or not all(DIGEST.fullmatch(token) for token in fields[1:])):
                raise ValueError(f"Voz · Revisá la reserva de estudio en {Path(project).name}.")
            if owner != scope:
                continue
            number = int(tag[1:])
            if number == version and fields[1] != key:
                raise ValueError("Voz · Cambió el corte de la versión elegida. Verificá sus fuentes y su orden.")
            if fields[1] == key and number <= version:
                selected = StudioLock(*fields[1:])
                if records.setdefault(number, selected) != selected:
                    raise ValueError("Voz · Hay más de un máster de estudio elegido para el mismo corte.")
        if records:
            return records[max(records)]
    return None


def _archive(output, lock):
    folder = version_destination(output).parent
    root = folder.parent if VERSION_FOLDER_PATTERN.fullmatch(folder.name) else folder
    if piece_scope(output):
        root = root.parent
    return root / CUTS_FOLDER / f"studio-{lock.master}.wav"


def _verify_candidate(output, media, sources, transcript, chosen, candidate):
    """For an edited performance, demand an exact replay against an earlier independent decision."""
    reference = decode_audio(media, "Referencia de voz")
    plan = chosen.with_suffix(CADENCE_SUFFIX)
    if plan.is_symlink():
        raise ValueError("Voz · El mapa temporal debe acompañar a la escucha sin enlaces.")
    if not plan.exists():
        prepare_dialogue(reference, sources, REEL_AUDIO_SAMPLE_RATE, candidate)
        return None
    from cutting.studio_edit import verify_rehearsal

    validate_master(reference, sources, candidate)
    prior = approved_voice(output, media, sources)
    if prior is None:
        raise ValueError("Voz · Falta la elección de estudio que dio origen al ensayo.")
    payload = plan.read_bytes()
    verify_rehearsal(payload, prior, _archive(output, prior), transcript, candidate)
    return payload


def _map_path(archive, lock):
    return archive.with_name(f"studio-{lock.cadence}{CADENCE_SUFFIX}")


def _check_map(archive, lock):
    """The decision seals both the played audio and the edit that moved the words."""
    if not lock.cadence:
        return
    plan = _map_path(archive, lock)
    content = plan.read_bytes() if plan.is_file() and not plan.is_symlink() else None
    if not content or hashlib.sha256(content).hexdigest() != lock.cadence:
        raise ValueError("Voz · Cambió o falta el mapa temporal de la locución elegida. Recuperalo en cuts.")
    receipt = json.loads(content)
    if not isinstance(receipt, dict) or receipt.get("selection") != lock.identity():
        raise ValueError("Voz · El mapa temporal pertenece a otra elección. Revisá la voz y la transcripción.")


def remember_selection(output, media, sources, transcript, chosen, expected_digest):
    """Reserve a listening decision. Never call from rendering or verification.

    The caller supplies the digest captured when presenting the WAV, before selection.
    Store the returned line in the project to cover this and subsequent versions.
    """
    output = version_destination(output)
    chosen = Path(chosen)
    if not sources or any(source.origin != HUMAN for source in sources):
        raise ValueError("Voz · Una elección de estudio requiere locución real en todos sus tramos.")
    if (not isinstance(expected_digest, str) or not DIGEST.fullmatch(expected_digest) or chosen.is_symlink() or not chosen.is_file()
            or chosen.suffix.casefold() != ".wav" or video_digest(chosen) != expected_digest
            or chosen.resolve() == Path(media).resolve() or any(source.digest == expected_digest for source in sources)):
        raise ValueError("Voz · La prueba elegida cambió o es la grabación de origen. Recuperá la escucha aprobada.")
    if sources != voice_sources(media, output):
        raise ValueError("Voz · Las fuentes ya no coinciden con la prueba de estudio.")
    candidate = decode_audio(chosen, "Elección de estudio", expected_digest=expected_digest)
    words = Path(transcript).read_bytes()
    recipe = _verify_candidate(output, media, sources, words, chosen, candidate)
    lock = StudioLock(cut_key(media, sources), expected_digest, hashlib.sha256(words).hexdigest())
    if recipe is not None:
        receipt = {"selection": lock.identity(), "adjustments": json.loads(recipe)}
        payload = json.dumps(receipt, ensure_ascii=False, allow_nan=False).encode()
        lock = replace(lock, cadence=hashlib.sha256(payload).hexdigest())
    target = _archive(output, lock)
    if target.parent.is_symlink() or target.is_symlink():
        raise ValueError("Voz · La reserva debe estar dentro de cuts, sin enlaces.")
    target.parent.mkdir(exist_ok=True, parents=True)
    if not target.exists():
        with chosen.open("rb") as source, target.open("xb") as destination:
            shutil.copyfileobj(source, destination)
    if target.is_symlink() or video_digest(target) != lock.master:
        raise ValueError("Voz · La copia de estudio guardada en cuts no coincide con la escucha aprobada.")
    if recipe is not None:
        plan = _map_path(target, lock)
        if not plan.exists() and not plan.is_symlink():
            with plan.open("xb") as destination:
                destination.write(payload)
        _check_map(target, lock)
    match = VERSION_FOLDER_PATTERN.fullmatch(Path(output).parent.name)
    number = int(match.group(1)) if match else 0
    scope = piece_scope(output)
    owner = f"/{scope}" if scope else ""
    proof = f" | {lock.cadence}" if lock.cadence else ""
    return f"{LOCK}: v{number}{owner} | {lock.timeline} | {lock.master} | {lock.transcript}{proof}"


def check_selection(output, media, sources, transcript, master_digest, *, restore=False):
    """Require the chosen master even if the plan omits it or hashes an alternate file."""
    output = version_destination(output)
    lock = approved_voice(output, media, sources)
    if lock is None:
        if master_digest is not None or studio_path(output).exists() or studio_path(output).is_symlink():
            raise ValueError("Voz · Falta la elección independiente del máster. Usá la etapa de estudio.")
        return None
    if any(source.origin != HUMAN for source in sources):
        raise ValueError("Voz · El origen cambió desde la elección de estudio. Revisá las fuentes.")
    target = studio_path(output)
    archive = _archive(output, lock)
    if target.parent.is_symlink() or target.parent.parent.is_symlink() or archive.parent.is_symlink():
        raise ValueError("Voz · Revisá los enlaces de las carpetas de estudio antes de mezclar.")
    if not archive.is_file() or archive.is_symlink() or video_digest(archive) != lock.master:
        raise ValueError("Voz · Falta el original de estudio elegido en cuts o fue sustituido. Recuperalo antes de mezclar.")
    _check_map(archive, lock)
    words = Path(selected_transcript(str(media), transcript))
    if not words.is_file() or video_digest(words) != lock.transcript:
        raise ValueError("Voz · Cambió la transcripción del corte aprobado. Verificá antes la sincronía de la locución.")
    if restore and not target.exists() and not target.is_symlink():
        target.parent.mkdir(parents=True, exist_ok=True)
        with archive.open("rb") as saved, target.open("xb") as destination:
            shutil.copyfileobj(saved, destination)
    if (not target.is_file() or target.is_symlink() or video_digest(target) != lock.master
            or ((not restore or master_digest is not None) and master_digest != lock.master)):
        raise ValueError("Voz · La mezcla debe usar íntegro el máster de estudio que se eligió. "
                         "Recuperá la copia de cuts y revisá el inicio, el cuerpo y el cierre.")
    return lock


def verify_narration(video, record, enabled):
    """Check the exported cut against the independent decision made before mixing."""
    output = version_destination(video)
    if not enabled:
        if (record.get(MASTER_DIGEST) or record.get(PROCESSED_DIGEST)
                or any(item.get("treatment") == STUDIO for item in record.get(VOICE_RECORD, []))):
            raise ValueError("El proyecto pide conservar la voz original. Revisá el tratamiento aplicado.")
        if has_selection(output):
            check_selection(output, video, voice_sources(video, output), None, None)
        return None
    sources = voice_sources(video, output)
    if narration_record(sources, enabled) != record.get(VOICE_RECORD):
        raise ValueError("El tratamiento de voz no coincide con el origen de las grabaciones. Revisá la mezcla.")
    lock = check_selection(output, video, sources, None, record.get(MASTER_DIGEST))
    if lock or not any(source.origin == HUMAN for source in sources):
        if PROCESSED_DIGEST in record:
            raise ValueError("Voz · La mezcla declara una segunda pista de estudio que no corresponde.")
        return studio_path(output) if lock else None
    witness = processed_path(video)
    if (witness.is_symlink() or not witness.is_file() or video_digest(witness) != record.get(PROCESSED_DIGEST)
            or any(source.digest == record[PROCESSED_DIGEST] for source in sources)):
        raise ValueError("Voz · Falta la pista aislada procesada de esta mezcla o fue sustituida. Revisá la preparación.")
    return witness
