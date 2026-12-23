"""Dibuja los cuadros de un reel kinético, de a tramos y en los procesos que reparte segments.py del kit."""
from contextlib import nullcontext
import copy
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image

import kinetic_paths  # noqa: F401  (suma tools/ del kit, donde están raster.py y segments.py)
import raster
import segments
from constants import (ANALYSIS_SIZE, CANVAS_HEIGHT, CANVAS_SIZE, CANVAS_WIDTH, COLOR_GRADE, DEFOCUS_SECONDS,
                       EYE_SPAN_SOURCE_PX, FRAMES_PER_SECOND, VIGNETTE_ANGLE)
from effects import defocus, idea_glitch
from fonts import set_brand_fonts
from layout_record import KIND_FACE, KIND_GRAPHIC, LayoutRecorder, element_identity
from scenes import FrameContext, GraphicCutaway
from text_layers import BEHIND_LAYER, FRONT_LAYER, WordBlock

FACE_ELEMENT_ID = "face"
FACE_LABEL = "cara"
BEHIND_ID_SUFFIX = "-behind"
LUMA_BYTES = CANVAS_WIDTH * CANVAS_HEIGHT


class SourceFrame(FrameContext):
    """Un cuadro del video tal como lo entrega FFmpeg (yuv420p). El color del reel y la versión chica con la que se busca
    a la persona se calculan recién si una escena los pide."""

    def __init__(self, time, planar, eye_center, eye_span=EYE_SPAN_SOURCE_PX):
        self.time, self.eye_center, self.eye_span = time, eye_center, eye_span
        self._planar = planar
        self._display = self._source_mask = None

    @property
    def display(self):
        if self._display is None:
            shade = raster.vignette(CANVAS_SIZE, VIGNETTE_ANGLE)
            self._display = raster.canvas(raster.to_rgba(self._planar, CANVAS_SIZE, raster.color_table(COLOR_GRADE), shade))
        return self._display

    @property
    def analysis(self):
        luma = self._planar[:LUMA_BYTES].reshape(CANVAS_HEIGHT, CANVAS_WIDTH)
        # El color de yuv420p ya viene a la mitad, que es el tamaño del análisis.
        u, v = self._planar[LUMA_BYTES:].reshape(2, *ANALYSIS_SIZE[::-1])
        return raster.lookup(cv2.resize(luma, ANALYSIS_SIZE, interpolation=cv2.INTER_AREA), u, v, raster.color_table())[..., :3]


def source_of(video_path):
    """Lo que decodifica cada tramo del video de entrada."""
    return segments.Source(str(video_path), "", CANVAS_SIZE, FRAMES_PER_SECOND)


def source_still(video_path, frame_index, eye_center=None, eye_span=EYE_SPAN_SOURCE_PX):
    """Un cuadro suelto, buscándolo directo: es el mismo que dibuja el render."""
    frames = segments.read_frames(source_of(video_path), frame_index, frame_index + 1)
    try:
        return SourceFrame(frame_index / FRAMES_PER_SECOND, next(frames), eye_center, eye_span)
    finally:
        frames.close()


@dataclass(frozen=True)
class SegmentJob:
    """Lo que hace falta del plan para dibujar un tramo, y nada más: con esto se nombra el tramo en la caché del kit. Si
    una corrección no cambia el SegmentJob de un tramo, ese tramo no se vuelve a dibujar."""
    scenes: list
    numbered_blocks: list
    light_leaks: list
    pixelates: list
    defocus_intro: bool
    glitch_start: float
    brand_fonts: dict
    eye_centers: list
    eye_span: float


def segment_job(plan, eye_track, first, stop):
    """El trabajo de los cuadros [first, stop) del plan. eye_track son los ojos de todo el video."""
    return job_at(plan, [index / FRAMES_PER_SECOND for index in range(first, stop)], eye_track[first:stop])


def job_at(plan, times, eye_centers):
    """El trabajo de estos momentos del plan, con los ojos de cada uno."""
    scenes = list({id(scene): scene for scene in (scene_at(plan.scenes, time) for time in times)}.values())
    glitch = plan.glitch_start if any(scene.start == plan.glitch_start for scene in scenes) else None
    return SegmentJob(
        [_scene_between(scene, times[0], times[-1]) for scene in scenes],
        [(index, block) for index, block in enumerate(plan.text_blocks, 1)
         if any(block.is_visible(element_time(block, time)) for time in times)],
        [leak for leak in plan.light_leaks if any(leak.intensity(time) > 0 for time in times)],
        [effect for effect in plan.pixelates if any(effect.closeness(time) > 0 for time in times)],
        plan.defocus_intro and times[0] < DEFOCUS_SECONDS, glitch, plan.brand_fonts,
        [tuple(float(value) for value in center) for center in eye_centers],
        plan.eye_span_in_use or plan.eye_span_px or EYE_SPAN_SOURCE_PX)


def _scene_between(scene, start, end):
    """La escena con los encuadres de ese momento: cambiar un plano no toca los tramos donde no se ve."""
    timeline = getattr(scene, "timeline", None)
    if timeline is None:
        return scene
    trimmed = copy.copy(scene)
    trimmed.timeline = timeline.between(start, end)
    return trimmed


def scene_at(scenes, time):
    for scene in scenes:
        if scene.start <= time < scene.end:
            return scene
    return scenes[-1]


def draw_element(block, index, canvas, time, layer, recorder, behind_person=False):
    """Dibuja un bloque de texto o un gráfico; si se está registrando el layout, anota dónde quedó.

    behind_person dice si lo que se dibuja queda de verdad detrás de la persona: la capa de atrás en una escena con
    máscara. En una escena sin máscara (la ventana de presentación, por ejemplo) las palabras de atrás se dibujan
    encima y cuentan como adelante, con otro id: así el chequeo de la cara las controla."""
    if recorder is None:
        block.draw(canvas, time, layer)
        return
    element_id, kind, label, scene = element_identity(block, index)
    unmasked_of = element_id + BEHIND_ID_SUFFIX if layer == BEHIND_LAYER and not behind_person else None
    with recorder.element(element_id + (BEHIND_ID_SUFFIX if behind_person else ""), kind, label, canvas,
                          behind_person=behind_person, scene=scene, unmasked_of=unmasked_of):
        block.draw(canvas, time, layer)


def element_time(element, time):
    """El momento en que se dibuja un elemento en el cuadro de time: los textos van adelantados (WordBlock.moment_at)
    para que cada palabra termine de entrar cuando empieza a sonar; los gráficos, en su momento (sus toques ya van con
    la voz)."""
    return element.moment_at(time) if isinstance(element, WordBlock) else time


def _base(scene, context):
    """La escena sobre un lienzo propio. El encuadre de la cámara ya entrega uno nuevo."""
    image = scene.render(context)
    return image if hasattr(image, "shared_pixels") else image.convert("RGBA")


def compose(job, context, recorder=None):
    """Un cuadro completo (RGBA): base de la escena, textos (los de atrás quedan detrás de la persona) y transiciones.
    Con recorder (un LayoutRecorder), anota dónde quedó cada texto, cada gráfico y la cara."""
    time = context.time
    scene = scene_at(job.scenes, time)
    canvas = _base(scene, context)
    if job.glitch_start is not None and scene.start == job.glitch_start:
        canvas = idea_glitch(canvas, time, scene.start)
    if isinstance(scene, GraphicCutaway) and scene.speaker_corner is not None:
        from speaker_window import draw_window
        draw_window(canvas, context, scene.speaker_corner)
    visible = [(index, block) for index, block in job.numbered_blocks if block.is_visible(element_time(block, time))]
    behind = [(index, block) for index, block in visible if block.has_words_behind()]
    mask = scene.subject_mask(context) if behind and scene.supports_subject_mask else None
    if behind and mask is not None:
        layered = canvas.copy()
        with (recorder.occluded_by(mask) if recorder is not None else nullcontext()):
            for index, block in behind:
                draw_element(block, index, layered, element_time(block, time), BEHIND_LAYER, recorder, behind_person=True)
        canvas = Image.composite(canvas, layered, mask)
    else:
        for index, block in behind:   # sin máscara, la capa de atrás queda encima de la persona
            draw_element(block, index, canvas, element_time(block, time), BEHIND_LAYER, recorder, behind_person=False)
    for index, block in visible:
        draw_element(block, index, canvas, element_time(block, time), FRONT_LAYER, recorder)
    if recorder is not None:
        face = scene.face_box(context)
        if face is not None:
            recorder.add_box(FACE_ELEMENT_ID, KIND_FACE, FACE_LABEL, face)
            recorder.add_eye_point(FACE_ELEMENT_ID, scene.eye_point(context))
        for part in scene.layout_parts(time):   # lo que la escena dibuja encima de su fondo (robotito, celular…)
            recorder.add_box(part.id, KIND_GRAPHIC, part.label, part.box, part.look,
                             scene=getattr(scene, "layout_scene", None))
    frame = raster.pixels(canvas)
    for leak in job.light_leaks:
        frame = leak.apply(frame, time)
    for pixelate in job.pixelates:
        frame = pixelate.apply(frame, time)
    if job.defocus_intro:
        frame = defocus(frame, time)
    return frame


def paint(job, indexes, frames, emit):
    """Un tramo, para segments.render. Devuelve lo que registró del layout: (elementos, primeras cámaras, hubo movimiento)."""
    set_brand_fonts(job.brand_fonts)
    with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
        for index, planar, eye_center in zip(indexes, frames, job.eye_centers, strict=True):
            recorder.begin_frame(index)
            emit(compose(job, SourceFrame(index / FRAMES_PER_SECOND, planar, eye_center, job.eye_span), recorder))
        return recorder.as_dict(indexes.stop)["elements"], recorder.first_transforms, recorder.camera_motion
