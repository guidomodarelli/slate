"""Timed cutaways for external images or clips, including pre-rendered 3D graphics."""

from contextlib import nullcontext
from copy import copy
from dataclasses import replace
from functools import lru_cache
import logging
import math
from pathlib import Path
import subprocess

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageOps

from constants import CANVAS_SIZE, FRAMES_PER_SECOND
from face_avoidance import face_boxes, ink_boxes, keep_off_face
from reel_contracts import CLIP_INSERT_LABEL, SCENE_LINK, STILL_INSERT_LABEL
from graphics import vignette_image
from layout_record import KIND_GRAPHIC, active_recorder
from motion import ease_out_cubic, paste_rgba, spring_pop
from overlays import POP_SECONDS, Overlay
from pixel_morph import MORPH_SECONDS, switch_order
from pixel_stage import BOB_PERIOD_SECONDS, BOB_PX, DEFAULT_BACKGROUND_PIXEL, pixel_grid_background
from frame_composer import scene_at
from safe_layout import ICONS_TOP, SAFE_CENTER_X, SAFE_LEFT, SAFE_RIGHT, SAFE_TOP, UPPER_CENTER_X, UPPER_RIGHT
from scenes import GraphicCutaway, ScenePart, TalkingScene
from text_layers import WordBlock
from thresholds import MIN_GRAPHIC_SECONDS as MIN_SCENE_SECONDS
from video_io import FFMPEG
from editorial.b_roll import MATTE, STILL_IMAGES, frame_range, validate
from editorial.timing import REFERENCE_MS, pause_ms
from editorial_lint.constants import MIN_ILLUSTRATION_SIDE_PX

# Leave space between the title at the top and two lines of captions at the bottom.
CONTENT_SIZE = (SAFE_RIGHT - SAFE_LEFT - 56, 570)
CONTENT_CENTER_Y = 810
INTRO_SCALE = 0.88
PUNCH_SECONDS = .32
PUNCH_START_SCALE = .70
PUNCH_DRIFT = .055
# The longest side of the drawing at rest: the smallest the editorial lint accepts on a phone.
ICON_SIDE = MIN_ILLUSTRATION_SIDE_PX
ICON_MARGIN = 20
ICON_Y = ICONS_TOP - ICON_SIDE / 2 - ICON_MARGIN - BOB_PX
TRANSITION_CELL = 12


@lru_cache(maxsize=1)
def _backdrop():
    return pixel_grid_background(DEFAULT_BACKGROUND_PIXEL).convert("RGBA")


@lru_cache(maxsize=4)
def _image(path):
    with Image.open(path) as source:
        return ImageOps.exif_transpose(source).convert("RGBA")


@lru_cache(maxsize=4)
def _at_rest(path, size):
    """The file at the largest size it reaches on screen."""
    image = _image(path)
    return image if image.size == size else image.resize(size, Image.Resampling.LANCZOS)


def _shrink(image, size):
    """A slightly smaller copy, at a tenth of the cost of Lanczos: an insert changes size on every frame."""
    if image.size == size:
        return image
    # Colors multiplied by their transparency: otherwise the invisible ones would stain the border.
    pixels = cv2.resize(np.asarray(image.convert("RGBa")), size, interpolation=cv2.INTER_CUBIC)
    return Image.frombuffer("RGBa", size, pixels, "raw", "RGBa", 0, 1).convert("RGBA")


@lru_cache(maxsize=4)
def _drawing(path):
    """The illustration without its transparent border, so its size is the one the viewer sees."""
    image = _image(path)
    return image.crop(image.getchannel("A").getbbox())


class FloatingIcon(Overlay):
    """The approved raster floats on the free side of the frame and follows the native face avoidance."""

    avoids_face = True

    def __init__(self, entry, centers):
        super().__init__(entry["start"], entry["end"])
        self.path = Path(entry["path"])
        self.layout_scene = entry["id"]
        self.layout_label = f"ícono «{self.layout_scene}»"
        first = min(len(centers) - 1, round(self.start * FRAMES_PER_SECOND))
        stop = max(first + 1, round(self.end * FRAMES_PER_SECOND))
        right = np.median(centers[first:stop, 0]) < UPPER_CENTER_X
        offset = ICON_SIDE / 2 + ICON_MARGIN
        self.x = UPPER_RIGHT - offset if right else SAFE_LEFT + offset
        self.y = ICON_Y
        self.size = ImageOps.contain(_drawing(self.path), (ICON_SIDE, ICON_SIDE)).size

    def translate(self, delta_x, delta_y):
        self.x += delta_x
        self.y += delta_y

    def allow_reading_time(self, limit):
        """Allow up to one spring's duration for a shortfall, without moving the entry or its sound."""
        length = self.end - self.start
        if (
            self.end >= limit
            or not MIN_SCENE_SECONDS - POP_SECONDS <= length <= MIN_SCENE_SECONDS + 1 / FRAMES_PER_SECOND
        ):
            return
        # An on-grid spring starts at zero scale. Measure actual ink including off-grid starts.
        first, stop = frame_range(self.start, self.end, limit, FRAMES_PER_SECOND)
        boxes = ink_boxes(self, range(first, stop))
        minimum = math.ceil(MIN_SCENE_SECONDS * FRAMES_PER_SECOND)
        if not boxes or len(boxes) >= minimum:
            return
        stop = min(boxes) + minimum
        end = stop / FRAMES_PER_SECOND
        if self.end < end <= min(limit, self.end + POP_SECONDS):
            self.end = end

    def lift_below_title(self, blocks, faces):
        """Leave clearance for the whole spring and bob between the title and the highest face."""
        frames = list(faces)
        titles = (block for block in blocks if isinstance(block, WordBlock) and block.anchor[1] < ICON_Y)
        title_bottom = max(
            (box[3] for title in titles for box in ink_boxes(title, frames).values()),
            default=SAFE_TOP,
        )
        target = max(SAFE_TOP + ICON_SIDE / 2, title_bottom + ICON_MARGIN)
        height = min(face[1] for face in faces.values()) - target - ICON_MARGIN - 2 * BOB_PX
        if height <= 0:
            return
        boxes = ink_boxes(self, frames)
        peak = max(box[3] - box[1] for box in boxes.values())
        if height < peak:
            self.size = tuple(max(1, math.floor(side * height / peak)) for side in self.size)
            boxes = ink_boxes(self, frames)
        self.y += target - min(box[1] for box in boxes.values())

    def entrance_sprite(self):
        return _drawing(self.path).resize(self.size, Image.Resampling.NEAREST), POP_SECONDS

    def _draw(self, canvas, time):
        from kinetic_graphics import sprite_at
        animated = sprite_at(getattr(self, "motion_frames", {}), time)
        presence = self._presence(time)
        width, height = (round(dimension * presence) for dimension in (animated.size if animated else self.size))
        if min(width, height) > 0:
            sprite = (animated or _drawing(self.path)).resize((width, height), Image.Resampling.NEAREST)
            bob = BOB_PX * math.sin(2 * math.pi * (time - self.start) / BOB_PERIOD_SECONDS)
            paste_rgba(canvas, sprite, self.x - width / 2, self.y + bob - height / 2)


class InsertScene(GraphicCutaway):
    """Fit the whole frame into the free space, without compositing the source audio."""

    def __init__(self, entries, folder, index, duration):
        entry = entries[0]
        super().__init__(entry["start"], entries[-1]["end"])
        self.states = entries
        self.punch = False
        self.layout_scene = SCENE_LINK.join(item["id"] for item in entries)
        self.path = Path(entry["path"])
        self.still = self.path.suffix.casefold() in STILL_IMAGES
        self.layout_label = STILL_INSERT_LABEL if self.still else CLIP_INSERT_LABEL
        if self.still:
            self.size = CONTENT_SIZE if len(entries) > 1 else ImageOps.contain(_image(self.path), CONTENT_SIZE).size
        else:
            self.clips = [
                self._extract(item, folder / f"clip-{index}-{step}", duration) for step, item in enumerate(entries)
            ]

    @staticmethod
    def _extract(entry, target, duration):
        # Decode once to temporary files. Workers draw frames out of order.
        first, stop = frame_range(entry["start"], entry["end"], duration, FRAMES_PER_SECOND)
        count = stop - first
        target.mkdir()
        width, height = CONTENT_SIZE
        filters = (
            f"fps={FRAMES_PER_SECOND},scale={width}:{height}:force_original_aspect_ratio=decrease:flags=lanczos,setsar=1"
        )
        command = [
            FFMPEG,
            "-v",
            "error",
            "-xerror",
            "-nostdin",
            "-i",
            entry["path"],
            "-map",
            "0:v:0",
            "-an",
            "-vf",
            filters,
            "-frames:v",
            str(count),
            "-start_number",
            "0",
            "-compression_level",
            "1",
            str(target / "%d.png"),
        ]
        subprocess.run(command, check=True)
        if not (target / f"{count - 1}.png").is_file():
            raise ValueError(f"Faltan cuadros en «{entry['path']}». Acortá su tramo de b_roll.")
        return first, stop, target, _image(target / "0.png").size

    def _clip(self, time):
        # A template can be split across several files. Keep its camera and hold its
        # last actual frame in a short pause, without stretching or looping the clip.
        index = round(time * FRAMES_PER_SECOND)
        first, stop, target, size = next((clip for clip in reversed(self.clips) if clip[0] <= index), self.clips[0])
        frame = max(0, min(index, stop - 1) - first)
        return target / f"{frame}.png", size

    def _box(self, time):
        scale = INTRO_SCALE + (1 - INTRO_SCALE) * ease_out_cubic(self.progress(time))
        if self.punch and self.still:
            state = next(item for item in reversed(self.states) if item["start"] <= time)
            elapsed = time - state["start"]
            progress = min(1., elapsed / max(.01, state["end"] - state["start"]))
            scale = PUNCH_START_SCALE + (1 - PUNCH_START_SCALE) * spring_pop(elapsed, PUNCH_SECONDS)
            scale += PUNCH_DRIFT * progress
        size = self.size if self.still else self._clip(time)[1]
        width, height = (max(1, round(value * scale)) for value in size)
        left = round(SAFE_CENTER_X - width / 2)
        top = round(CONTENT_CENTER_Y - height / 2)
        return left, top, left + width, top + height

    def _draw_at(self, time, size):
        if not self.still or len(self.states) == 1:
            if self.still and _image(self.path).width < self.size[0]:
                return _image(self.path).resize(size, Image.Resampling.NEAREST)
            return _shrink(_at_rest(*(self.path, self.size) if self.still else self._clip(time)), size)
        # Reuse the native pixel transition for any approved file. Share the camera and hold
        # the previous state through short pauses, never switching back to the speaker between poses.
        current = max(index for index, entry in enumerate(self.states) if entry["start"] <= time)
        entry = self.states[current]
        target = ImageOps.pad(_image(Path(entry["path"])), size, method=Image.Resampling.NEAREST)
        elapsed = time - entry["start"]
        transition = min(MORPH_SECONDS, (entry["end"] - entry["start"]) / 2)
        if not current or elapsed >= transition:
            return target
        source = ImageOps.pad(_image(Path(self.states[current - 1]["path"])), size, method=Image.Resampling.NEAREST)
        grid = switch_order(*(max(1, dimension // TRANSITION_CELL) for dimension in size))
        mask = Image.fromarray((grid < elapsed / transition).astype("uint8") * 255).resize(size, Image.Resampling.NEAREST)
        return Image.composite(target, source, mask)

    def render(self, context):
        left, top, right, bottom = self._box(context.time)
        canvas = _backdrop().copy() if self.still else Image.new("RGBA", CANVAS_SIZE, MATTE)
        recorder = active_recorder()
        drawing = nullcontext()
        if recorder is not None:
            recorder.record_camera((left, top, right, bottom), self._part_id("camera"))
            drawing = recorder.element(
                self._part_id("insert"), KIND_GRAPHIC, self.layout_label, canvas, scene=self.layout_scene
            )
        with drawing:
            paste_rgba(canvas, self._draw_at(context.time, (right - left, bottom - top)), left, top)
        if self.speaker_corner is not None:
            return ImageChops.multiply(canvas.convert("RGB"), vignette_image(.24)).convert("RGBA")
        return canvas

    def layout_parts(self, time):
        return [ScenePart(self._part_id("insert"), self.layout_label, self._box(time))]


def _placement(entry):
    path = Path(entry["path"])
    if path.suffix.casefold() not in STILL_IMAGES:
        return "clip"
    alpha = _image(path).getchannel("A")
    low, high = alpha.getextrema()
    if not high:
        raise ValueError(f"«{path.name}» es transparente por completo. Revisá la ilustración del catálogo.")
    return "icon" if low == 0 else "photo"


def _sequences(entries, descriptions):
    """Link consecutive states, but never substitute an asset just because its id matches.

    The kit measures and limits the pause, so its plan and this engine agree at any moment of the video.
    """
    sequence = []
    for entry in entries:
        info = descriptions.get((entry["start"], entry["end"]), {})
        item = {
            **entry,
            "placement": _placement(entry),
            "family": info.get("family"),
            "id": info.get("id") or Path(entry["path"]).stem,
        }
        if sequence:
            previous = sequence[-1]
            together = (
                item["placement"] != "photo"
                and item["placement"] == previous["placement"]
                and item["family"]
                and item["family"] == previous["family"]
                and item["id"] != previous["id"]
                and pause_ms(previous["end"], item["start"]) < REFERENCE_MS
            )
            if not together:
                yield sequence
                sequence = []
        sequence.append(item)
    if sequence:
        yield sequence


def stabilize_icons(plan, centers, cuts):
    """Rehearse native avoidance before committing an icon to opposite sides of a cut."""
    changes = [*cuts, *plan.framing_timeline.cut_times()]
    icons = [
        block
        for block in plan.text_blocks
        if isinstance(block, FloatingIcon) and any(block.start < cut < block.end for cut in changes)
    ]
    if not icons:
        return
    # Approved inserts never overlap. Only the text layers can compete with these copies.
    text = [block for block in plan.text_blocks if not isinstance(block, FloatingIcon)]
    probes = [copy(icon) for icon in icons]
    preview = replace(plan, text_blocks=[*text, *probes])
    keep_off_face(
        preview,
        len(centers),
        centers,
        plan.eye_span_px,
        scene_at,
        report=logging.getLogger(__name__).debug,
        video_cut_times=cuts,
    )
    for icon, probe in zip(icons, probes):
        if probe.face_shift is None:
            continue
        sides = {probe.x + shift < UPPER_CENTER_X for _, shift in probe.face_shift.points}
        if len(sides) > 1:
            first, stop = frame_range(icon.start, icon.end, len(centers) / FRAMES_PER_SECOND, FRAMES_PER_SECOND)
            faces = face_boxes(plan.scenes, range(first, stop), centers, plan.eye_span_px, scene_at)
            icon.lift_below_title(text, faces)


def build_scenes(job, timeline, duration, folder, centers):
    """Keep independent illustrations beside the speaker, and use the stage for explanations."""
    entries = job.get("b_roll", [])
    validate(entries, duration, FRAMES_PER_SECOND)
    descriptions = {(item["start"], item["end"]): item for item in job.get("inserts", [])}
    scenes, overlays = [], []
    previous = 0.0
    following = 0
    for index, states in enumerate(_sequences(entries, descriptions)):
        following += len(states)
        first = states[0]
        if len(states) == 1 and first["placement"] == "icon":
            icon = FloatingIcon(first, centers)
            limit = entries[following]["start"] if following < len(entries) else duration
            icon.allow_reading_time(limit)
            overlays.append(icon)
            continue
        if first["start"] > previous:
            scenes.append(TalkingScene(previous, first["start"], timeline))
        scenes.append(InsertScene(states, folder, index, duration))
        previous = states[-1]["end"]
    if previous < duration:
        scenes.append(TalkingScene(previous, duration, timeline))
    return scenes, overlays
