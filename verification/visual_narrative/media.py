"""Inspect the actual exports. The independent reviewer assesses meaning."""
import json
import math
import subprocess
from fractions import Fraction
from pathlib import Path

import numpy as np

from folder_layout import REVIEW_FILES, folder_for
from reel_contracts import WORK_SUFFIX, text_block_of, video_digest
from thresholds import FFMPEG, FFPROBE
from .accessibility import captions_path, verify_subtitles
from .plan import AUTONOMY, DIAGNOSTIC, text_inventory, text_visible

SAMPLE_WIDTH = 90
SAMPLE_HEIGHT = 160
# Allow for resampling, grain and localized type differences.
MAX_SCENE_DIFFERENCE = 24
MAX_RETAINED_INK_CHANGE = 24
MIN_REMOVED_INK = 5
MAX_SAMPLES_PER_SECOND = 5


def proof_path(video, mode):
    name = REVIEW_FILES[mode]
    if not isinstance(name, str) or Path(name).name != name or not name.endswith(".mp4"):
        raise ValueError(f"Revisá el nombre de la prueba {mode} en plantillas/edicion.json.")
    return folder_for(Path(video).parent / "review", "revision", "avances") / name


def _read(command):
    result = subprocess.run(command, capture_output=True)
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip()[:240]
        raise ValueError(f"No se pudo evaluar el medio con {Path(command[0]).name}. {detail}")
    return result.stdout


def _probe(path):
    if not path.is_file():
        raise ValueError(f"falta {path.name}. Sin el medio real la evaluación queda provisional")
    return json.loads(_read([FFPROBE, "-v", "error", "-show_entries",
                             "stream=codec_type,codec_name,nb_frames,width,height,duration,avg_frame_rate:"
                             "stream_disposition=default,forced:format=duration", "-of", "json", str(path)]))


def proof_duration(proof):
    """Measure the timeline of the silent image seen by the first reviewer."""
    media = _probe(proof)
    if [stream["codec_type"] for stream in media["streams"]] != ["video"]:
        raise ValueError("autonomía requiere una pista de imagen sin audio ni subtítulos")
    return float(media["format"]["duration"])


def archived_duration(video, digest):
    """A separate reviewer's immutable report can also be backed by the exact archived MP4."""
    controls = folder_for(video.with_suffix(WORK_SUFFIX), "trabajo", "controles")
    for proof in controls.glob(f"*/review/{proof_path(video, AUTONOMY).parent.name}/{REVIEW_FILES[AUTONOMY]}"):
        if proof.is_file() and proof.resolve().is_relative_to(controls) and video_digest(proof) == digest:
            return proof_duration(proof)
    raise ValueError("Falta la duración de la primera mirada. Conservá en controles la copia que vio el revisor.")


def _samples(path, step):
    """Decode both timelines and compare corresponding low-resolution frames."""
    pixels = _read([FFMPEG, "-nostdin", "-v", "error", "-xerror", "-threads", "3", "-i", str(path),
                    "-an", "-sn", "-vf", f"select=not(mod(n\\,{step})),"
                    f"scale={SAMPLE_WIDTH}:{SAMPLE_HEIGHT}:flags=area,format=gray", "-fps_mode", "passthrough",
                    "-pix_fmt", "gray", "-f", "rawvideo", "-"])
    return np.frombuffer(pixels, dtype=np.uint8).reshape(-1, SAMPLE_HEIGHT, SAMPLE_WIDTH)


def _check_frames(video, proof, scenes, layout, fps, frames):
    step = max(1, round(fps / MAX_SAMPLES_PER_SECOND))
    reference, muted = _samples(video, step), _samples(proof, step)
    if reference.shape != muted.shape or len(reference) != math.ceil(frames / step):
        raise ValueError("la duración decodificada de la prueba no coincide con el montaje")
    difference = np.abs(reference.astype(np.int16) - muted)
    for scene in scenes:
        start = math.ceil(scene["at"] * fps / step)
        stop = math.ceil(scene["until"] * fps / step)
        if stop > start and start < len(difference) and difference[start:stop].mean() > MAX_SCENE_DIFFERENCE:
            raise ValueError(f"{scene['id']} · la toma muda no coincide con el encuadre del MP4")
    if layout is None:
        return
    # Compare measured ink in both directions: muted-only and removing all labels are different failures.
    width, height = layout.size
    ink = {}
    elements = text_inventory(scenes)
    for item in layout.elements:
        key = text_block_of(item.id) or item.id
        if key not in elements:
            continue
        for frame, (left, top, right, bottom) in item.boxes.items():
            if frame % step or not 0 <= frame // step < len(difference):
                continue
            crop = difference[frame // step, max(0, int(top * SAMPLE_HEIGHT / height)):math.ceil(bottom * SAMPLE_HEIGHT / height),
                              max(0, int(left * SAMPLE_WIDTH / width)):math.ceil(right * SAMPLE_WIDTH / width)]
            if crop.size:
                ink.setdefault(key, []).append(float(crop.mean()))
    for key, changes in ink.items():
        if text_visible(elements[key], AUTONOMY):
            if np.median(changes) > MAX_RETAINED_INK_CHANGE:
                raise ValueError(f"{key} · falta el apoyo identificativo o informativo previsto para autonomía")
        elif max(changes) < MIN_REMOVED_INK:
            raise ValueError(f"{key} · la zona explicativa parece intacta. Prepará autonomía desde las capas")


def _captions(video, words, duration, streams):
    if not any(stream["codec_type"] == "audio" for stream in streams):
        raise ValueError("falta la pista de audio de la experiencia completa")
    tracks = [stream for stream in streams if stream["codec_type"] == "subtitle"]
    external = captions_path(video)
    if not tracks and not external.is_file():
        raise ValueError("faltan los subtítulos de accesibilidad en la entrega")
    transcript = [dict(word=word.text, start=word.start, end=word.end) for word in words]
    content = []
    if external.is_file():
        content.append(external.read_text(encoding="utf-8-sig"))
    if tracks:
        content.append(_read([FFMPEG, "-nostdin", "-v", "error", "-i", str(video), "-map", "0:s:0",
                              "-f", "srt", "-"]).decode("utf-8"))
    for text in content:
        verify_subtitles(text, transcript, duration)


def check_media(video, scenes, layout, duration, words, silent, review):
    """Validate identity, duration, geometry, silence and coverage of the main visual proof."""
    complete = _probe(video)
    if not silent:
        _captions(video, words, duration, complete["streams"])
    main = next(stream for stream in complete["streams"] if stream["codec_type"] == "video")
    proof = proof_path(video, AUTONOMY)
    muted = _probe(proof)
    if review.get("autonomy_sha256") != video_digest(proof):
        raise ValueError("la prueba de autonomía cambió después de la revisión")
    streams = muted["streams"]
    if len(streams) != 1 or streams[0]["codec_type"] != "video":
        raise ValueError("autonomía requiere una pista de imagen sin audio ni subtítulos")
    track = streams[0]
    fps = float(Fraction(main["avg_frame_rate"]))
    if (main["width"] * track["height"] != main["height"] * track["width"]
            or not math.isclose(float(Fraction(track["avg_frame_rate"])), fps, abs_tol=.001)
            or int(track["nb_frames"]) != int(main["nb_frames"])
            or abs(float(muted["format"]["duration"]) - duration) > 1 / fps):
        raise ValueError("autonomía debe conservar el formato, duración, frecuencia y cuadros del montaje")
    _check_frames(video, proof, scenes, layout, fps, int(main["nb_frames"]))


def diagnostic_note(video, diagnostic):
    """Report diagnostic problems as information only."""
    try:
        path = proof_path(video, DIAGNOSTIC)
        if not isinstance(diagnostic, dict) or not path.is_file():
            return "Diagnóstico sin palabras pendiente. No condiciona la aprobación."
        if diagnostic.get("sha256") != video_digest(path) or not diagnostic.get("observation"):
            return "Diagnóstico de otra copia o sin lectura. Volvé a contrastarlo cuando sea viable."
        if [track["codec_type"] for track in _probe(path)["streams"]] != ["video"]:
            return "La copia diagnóstica contiene otras pistas. Repetí la prueba cuando sea viable."
        return ""
    except (OSError, ValueError, KeyError, TypeError) as error:
        return f"Diagnóstico pendiente. {error}"
