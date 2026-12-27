"""Draws the frames of a kinetic reel, in segments and in the processes that the kit's segments.py spreads."""
from contextlib import nullcontext
import copy
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image

import kinetic_paths  # noqa: F401  (adds the kit's tools/, where raster.py and segments.py live)
import raster
import segments
from constants import (ANALYSIS_SIZE, CANVAS_HEIGHT, CANVAS_SIZE, CANVAS_WIDTH, COLOR_GRADE, DEFOCUS_SECONDS,
                       EYE_SPAN_SOURCE_PX, FRAMES_PER_SECOND, VIGNETTE_ANGLE)
from effects import defocus, idea_glitch
from fonts import set_brand_fonts
from layout_record import KIND_FACE, KIND_GRAPHIC, LayoutRecorder, element_identity
from scenes import FrameContext, GraphicCutaway, TalkingScene
from text_layers import BEHIND_LAYER, FRONT_LAYER, WordBlock

FACE_ELEMENT_ID = "face"
FACE_LABEL = "cara"
BEHIND_ID_SUFFIX = "-behind"
LUMA_BYTES = CANVAS_WIDTH * CANVAS_HEIGHT


class SourceFrame(FrameContext):
    """A video frame exactly as FFmpeg delivers it (yuv420p). The color of the reel and the small version used to find the
    person are computed only if a scene asks for them."""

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
        # The chroma of yuv420p is already at half size, which is the size of the analysis.
        u, v = self._planar[LUMA_BYTES:].reshape(2, *ANALYSIS_SIZE[::-1])
        return raster.lookup(cv2.resize(luma, ANALYSIS_SIZE, interpolation=cv2.INTER_AREA), u, v, raster.color_table())[..., :3]


def source_of(video_path):
    """What each segment decodes from the input video."""
    return segments.Source(str(video_path), "", CANVAS_SIZE, FRAMES_PER_SECOND)


def source_still(video_path, frame_index, eye_center=None, eye_span=EYE_SPAN_SOURCE_PX):
    """A single frame, sought directly: the same one the render draws."""
    frames = segments.read_frames(source_of(video_path), frame_index, frame_index + 1)
    try:
        return SourceFrame(frame_index / FRAMES_PER_SECOND, next(frames), eye_center, eye_span)
    finally:
        frames.close()


@dataclass(frozen=True)
class SegmentJob:
    """What a segment needs from the plan to be drawn, and nothing else: it names the segment in the kit's cache. If a
    correction does not change the SegmentJob of a segment, that segment is not drawn again."""
    scenes: list
    numbered_blocks: list
    pixelates: list
    defocus_intro: bool
    glitch_start: float
    brand_fonts: dict
    eye_centers: list
    eye_span: float


def segment_job(plan, eye_track, first, stop):
    """The job of the frames [first, stop) of the plan. eye_track holds the eyes of the whole video."""
    return job_at(plan, [index / FRAMES_PER_SECOND for index in range(first, stop)], eye_track[first:stop])


def job_at(plan, times, eye_centers):
    """The job of these moments of the plan, with the eyes of each one."""
    scenes = list({id(scene): scene for scene in (scene_at(plan.scenes, time) for time in times)}.values())
    glitch = plan.glitch_start if any(scene.start == plan.glitch_start for scene in scenes) else None
    return SegmentJob(
        [_scene_between(scene, times[0], times[-1]) for scene in scenes],
        [(index, block) for index, block in enumerate(plan.text_blocks, 1)
         if any(block.is_visible(element_time(block, time)) for time in times)],
        [effect for effect in plan.pixelates if any(effect.closeness(time) > 0 for time in times)],
        plan.defocus_intro and times[0] < DEFOCUS_SECONDS, glitch, plan.brand_fonts,
        [tuple(float(value) for value in center) for center in eye_centers],
        plan.eye_span_in_use or plan.eye_span_px or EYE_SPAN_SOURCE_PX)


def _scene_between(scene, start, end):
    """The scene with the framings of that moment: changing a shot does not touch the segments where it is not seen."""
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
    # A presenter can hold the screen. A Blender sequence has no image outside its own interval.
    last = scenes[-1]
    if hasattr(getattr(last, "scene", last), "blender_shot"):
        raise ValueError(f"Falta un plano en {time:.2f} s. Revisá los empalmes y la duración de la animación "
                         "antes de dibujar los cuadros de Blender.")
    return last


def draw_element(block, index, canvas, time, layer, recorder, behind_person=False):
    """Draws a text block or a graphic; if the layout is being recorded, it notes where it ended up.

    behind_person tells whether what is drawn really stays behind the person: the back layer in a scene with a mask. In a
    scene without one (the presentation window, for instance) the words of the back layer are drawn on top and count as
    front, under another id: that way the face check covers them."""
    if recorder is None:
        block.draw(canvas, time, layer)
        return
    element_id, kind, label, scene = element_identity(block, index)
    unmasked_of = element_id + BEHIND_ID_SUFFIX if layer == BEHIND_LAYER and not behind_person else None
    with recorder.element(element_id + (BEHIND_ID_SUFFIX if behind_person else ""), kind, label, canvas,
                          behind_person=behind_person, scene=scene, unmasked_of=unmasked_of):
        block.draw(canvas, time, layer)


def element_time(element, time):
    """The moment at which an element is drawn in the frame of time: texts run ahead (WordBlock.moment_at) so that each word
    finishes coming in when it starts to sound; graphics run at their own moment (their beats already follow the
    voice)."""
    return element.moment_at(time) if isinstance(element, WordBlock) else time


def _base(scene, context):
    """The scene on a canvas of its own. The camera framing already returns a new one."""
    image = scene.render(context)
    return image if hasattr(image, "shared_pixels") else image.convert("RGBA")


def compose(job, context, recorder=None):
    """A complete frame (RGBA): the base of the scene, texts (the back ones stay behind the person) and transitions.
    With recorder (a LayoutRecorder), it notes where each text, each graphic and the face ended up."""
    time = context.time
    scene = scene_at(job.scenes, time)
    canvas = _base(scene, context)
    if job.glitch_start is not None and scene.start == job.glitch_start:
        canvas = idea_glitch(canvas, time, scene.start)
    if isinstance(scene, GraphicCutaway) and scene.speaker_corner is not None:
        from speaker_window import draw_window
        draw_window(canvas, context, scene.speaker_corner)
    # A cut can cross a sustained sentence. Transition the shot before composing its readable layers.
    for pixelate in job.pixelates:
        if pixelate.closeness(time) > 0:
            pixels = pixelate.apply(raster.pixels(canvas), time)
            canvas = Image.fromarray(pixels).convert("RGBA")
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
        for index, block in behind:   # without a mask, the back layer stays on top of the person
            draw_element(block, index, canvas, element_time(block, time), BEHIND_LAYER, recorder, behind_person=False)
    for index, block in visible:
        draw_element(block, index, canvas, element_time(block, time), FRONT_LAYER, recorder)
    if recorder is not None:
        face = scene.face_box(context)
        if face is not None:
            recorder.add_box(FACE_ELEMENT_ID, KIND_FACE, FACE_LABEL, face)
            recorder.add_eye_point(FACE_ELEMENT_ID, scene.eye_point(context))
            if not isinstance(scene, TalkingScene):
                recorder.mark_secondary_face(FACE_ELEMENT_ID)
        for part in scene.layout_parts(time):   # what the scene draws on top of its background (robot, phone…)
            recorder.add_box(part.id, KIND_GRAPHIC, part.label, part.box, part.look,
                             scene=getattr(scene, "layout_scene", None))
    frame = raster.pixels(canvas)
    if job.defocus_intro:
        frame = defocus(frame, time)
    return frame


def paint(job, indexes, frames, emit):
    """One segment, for segments.render. Returns what it recorded of the layout: elements, camera evidence and Blender frames."""
    set_brand_fonts(job.brand_fonts)
    with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
        for index, planar, eye_center in zip(indexes, frames, job.eye_centers, strict=True):
            recorder.begin_frame(index)
            emit(compose(job, SourceFrame(index / FRAMES_PER_SECOND, planar, eye_center, job.eye_span), recorder))
        return recorder.as_dict(indexes.stop)["elements"], recorder.first_transforms, recorder.camera_motion, recorder.blender
