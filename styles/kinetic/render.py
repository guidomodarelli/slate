"""Arma un reel con el estilo kinético a partir de un plan (escenas, textos, transiciones y sonidos)."""
import json
import os
import sys
import time as clock
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from constants import (ANALYSIS_SIZE, CANVAS_SIZE, CANVAS_WIDTH, COLOR_GRADE_FILTER, FRAMES_PER_SECOND,
                       GRAIN_STRENGTH, LOUDNESS_FILTER, TRACKING_SIZE, VIDEO_CRF)
from disk_cache import cache_key, cached_array, file_identity, source_fingerprint
from effects import defocus
from scenes import FrameContext
from sound import build_soundtrack
from text_layers import BEHIND_LAYER, FRONT_LAYER
from tracking import track_eye_band
from video_io import TRAILING_REPEAT_LIMIT, FrameReader, FrameWriter, VideoReadError, probe_duration, read_frame_at

PROGRESS_EVERY_FRAMES = 50
STILL_READ_WORKERS = max(2, min(8, os.cpu_count() or 2))
# Los cuadros sueltos son para mirar: compresión baja, que escribe rápido y no pierde nada (PNG siempre es sin pérdida)
STILL_PNG_COMPRESSION = 1
CUTS_MANIFEST_SUFFIX = ".cuts.json"
# Nombre anterior de la lista de cortes (hasta el 26/11/2026): se sigue leyendo para no romper los proyectos viejos
LEGACY_CUTS_MANIFEST_SUFFIX = ".cortes.json"
CUTS_MANIFEST_PATH_KEYS = ("fuente", "transcripcion_fuente")


@dataclass
class ReelPlan:
    """Todo lo que define un reel: de qué video sale, qué escenas tiene y qué pasa en cada momento."""
    video_path: str
    output_path: str
    scenes: list
    text_blocks: list
    framing_timeline: object
    eye_tracking_start: tuple
    light_leaks: list = field(default_factory=list)
    pixelates: list = field(default_factory=list)
    sound_events: list = field(default_factory=list)
    defocus_intro: bool = True


def _use_utf8_output():
    """Claude lee la salida del render por un pipe, que en Windows es cp1252 y no tiene el ✔: sin esto, el render
    termina con código 1 después de haber escrito el reel. Se hace al renderizar (no al importar) para no cambiarle la
    salida a quien solo importa el motor."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def _scene_at(scenes, time):
    for scene in scenes:
        if scene.start <= time < scene.end:
            return scene
    return scenes[-1]


def _compose(plan, context):
    """Un cuadro completo: base de la escena, textos (los de atrás quedan detrás de la persona) y transiciones."""
    time = context.time
    scene = _scene_at(plan.scenes, time)
    canvas = scene.render(context).convert("RGBA")
    visible = [block for block in plan.text_blocks if block.is_visible(time)]
    behind = [block for block in visible if block.has_words_behind()]
    mask = scene.subject_mask(context) if behind and scene.supports_subject_mask else None
    if behind and mask is not None:
        layered = canvas.copy()
        for block in behind:
            block.draw(layered, time, BEHIND_LAYER)
        canvas = Image.composite(canvas, layered, mask)
    else:
        for block in behind:
            block.draw(canvas, time, BEHIND_LAYER)
    for block in visible:
        block.draw(canvas, time, FRONT_LAYER)
    frame = np.asarray(canvas.convert("RGB"))
    for leak in plan.light_leaks:
        frame = leak.apply(frame, time)
    for pixelate in plan.pixelates:
        frame = pixelate.apply(frame, time)
    if plan.defocus_intro:
        frame = defocus(frame, time)
    return frame


def _eye_track(plan, frame_count):
    """El seguimiento de ojos de todo el video. Se guarda en la caché en disco: la segunda corrida con el mismo video,
    el mismo punto de arranque y los mismos cortes lo lee en milisegundos (idéntico) en vez de recalcularlo."""
    cut_times = plan.framing_timeline.cut_times() + [scene.start for scene in plan.scenes]
    start_time, start_center = plan.eye_tracking_start
    key = cache_key(file_identity(plan.video_path), FRAMES_PER_SECOND, frame_count, start_time, tuple(start_center),
                    tuple(sorted(cut_times)), TRACKING_SIZE, CANVAS_WIDTH, source_fingerprint("tracking", "video_io"))
    return cached_array("eye_track", key, lambda: track_eye_band(plan.video_path, FRAMES_PER_SECOND, frame_count,
                                                                 start_time, start_center, cut_times))


def _prepare(plan):
    duration = probe_duration(plan.video_path)
    frame_count = int(duration * FRAMES_PER_SECOND)
    print("[1/3] Siguiendo tus ojos cuadro a cuadro…", flush=True)
    return frame_count, _eye_track(plan, frame_count)


def _frames(plan, frame_count, eye_track):
    display_reader = FrameReader(plan.video_path, CANVAS_SIZE, FRAMES_PER_SECOND, COLOR_GRADE_FILTER)
    analysis_reader = FrameReader(plan.video_path, ANALYSIS_SIZE, FRAMES_PER_SECOND)
    try:
        for frame_index in range(frame_count):
            display = Image.fromarray(display_reader.read())
            analysis = analysis_reader.read()
            yield frame_index, FrameContext(frame_index / FRAMES_PER_SECOND, display, analysis, tuple(eye_track[frame_index]))
    finally:
        display_reader.close()
        analysis_reader.close()


def _copy_cuts_manifest(video_path, output_path):
    """Si el video de entrada trae su lista de cortes (<video>.cuts.json, o <video>.cortes.json en proyectos
    anteriores), la deja junto al reel como <reel>.cuts.json: el verificador la usa para revisar que ningún corte se
    coma el final de una palabra. Las rutas se escriben con «/», que sirve en Windows, Mac y Linux."""
    base = os.path.splitext(video_path)[0]
    source = next((base + suffix for suffix in (CUTS_MANIFEST_SUFFIX, LEGACY_CUTS_MANIFEST_SUFFIX)
                   if os.path.exists(base + suffix)), None)
    if source is None:
        print(f"  · aviso: no hay «{os.path.basename(base + CUTS_MANIFEST_SUFFIX)}»; el verificador no va a poder revisar "
              "los cortes", flush=True)
        return
    with open(source, encoding="utf-8") as manifest_file:
        manifest = json.load(manifest_file)
    target = os.path.splitext(output_path)[0] + CUTS_MANIFEST_SUFFIX
    source_folder = os.path.dirname(os.path.abspath(source))
    target_folder = os.path.dirname(os.path.abspath(target))
    for key in CUTS_MANIFEST_PATH_KEYS:
        if key in manifest:
            absolute = os.path.normpath(os.path.join(source_folder, manifest[key]))
            manifest[key] = os.path.relpath(absolute, target_folder).replace(os.sep, "/")
    with open(target, "w", encoding="utf-8") as manifest_file:
        json.dump(manifest, manifest_file, ensure_ascii=False, indent=1)


def render(plan):
    _use_utf8_output()
    started = clock.time()
    frame_count, eye_track = _prepare(plan)
    print("[2/3] Mezclando tu voz con los efectos de sonido…", flush=True)
    audio_path = os.path.splitext(plan.output_path)[0] + ".mezcla.wav"
    build_soundtrack(plan.video_path, plan.sound_events, audio_path)
    print(f"[3/3] Dibujando {frame_count} cuadros…", flush=True)
    writer = FrameWriter(plan.output_path, CANVAS_SIZE, FRAMES_PER_SECOND, audio_path, VIDEO_CRF, GRAIN_STRENGTH,
                         LOUDNESS_FILTER)
    try:
        for frame_index, context in _frames(plan, frame_count, eye_track):
            writer.write(_compose(plan, context))
            if frame_index % PROGRESS_EVERY_FRAMES == 0:
                elapsed = clock.time() - started
                print(f"      {frame_index:4d}/{frame_count} cuadros · {elapsed:5.0f} s", flush=True)
    finally:
        writer.close()
    os.remove(audio_path)
    _copy_cuts_manifest(plan.video_path, plan.output_path)
    print(f"✔ {plan.output_path} ({clock.time() - started:.0f} s)", flush=True)


def _read_still(video_path, frame_index, size, extra_filter=None):
    """El cuadro pedido buscándolo directo. Los últimos cuadros pueden no existir (el render los completa repitiendo
    el último, por redondeo): en ese caso se toma el anterior, como hace FrameReader."""
    first_error = None
    for candidate in range(frame_index, max(0, frame_index - TRAILING_REPEAT_LIMIT) - 1, -1):
        try:
            return read_frame_at(video_path, candidate, size, FRAMES_PER_SECOND, extra_filter)
        except VideoReadError as error:
            first_error = first_error or error
    raise first_error


def render_stills(plan, times, output_folder):
    """Cuadros sueltos en PNG para revisar el diseño sin renderizar todo el video.

    Cada cuadro se busca directo en el video (no se decodifica todo lo anterior) y el seguimiento de ojos sale de la
    caché: 5 cuadros tardan unos segundos en vez de medio minuto. Son los mismos cuadros que en el render, salvo el
    tramado de la viñeta (hasta 1 nivel de 255, que no se ve)."""
    _use_utf8_output()
    os.makedirs(output_folder, exist_ok=True)
    frame_count, eye_track = _prepare(plan)
    wanted = {min(frame_count - 1, int(round(time * FRAMES_PER_SECOND))): time for time in times}
    # Cada cuadro es un ffmpeg aparte: se piden todos a la vez (son procesos, no compiten por el GIL).
    with ThreadPoolExecutor(max_workers=STILL_READ_WORKERS) as pool:
        displays = {index: pool.submit(_read_still, plan.video_path, index, CANVAS_SIZE, COLOR_GRADE_FILTER)
                    for index in wanted}
        analyses = {index: pool.submit(_read_still, plan.video_path, index, ANALYSIS_SIZE) for index in wanted}
        paths = []
        for frame_index in sorted(wanted):
            context = FrameContext(frame_index / FRAMES_PER_SECOND, Image.fromarray(displays[frame_index].result()),
                                   analyses[frame_index].result(), tuple(eye_track[frame_index]))
            path = os.path.join(output_folder, f"cuadro_{wanted[frame_index]:06.2f}.png")
            Image.fromarray(_compose(plan, context)).save(path, compress_level=STILL_PNG_COMPRESSION)
            paths.append(path)
    print(f"✔ {len(paths)} cuadros en {output_folder}", flush=True)
    return paths
