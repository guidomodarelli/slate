"""Keep one stable graphic stage above an eye-tracked speaker, without a second inset."""

import numpy as np
from PIL import Image, ImageFilter

from constants import CANVAS_HEIGHT, CANVAS_SIZE, CANVAS_WIDTH, FRAMES_PER_SECOND
from layout_record import KIND_GRAPHIC, active_recorder, ink_box, record_volume
from motion import paste_rgba
from pixel_stage import PART_LABEL, PixelStageScene
from safe_layout import SAFE_LEFT, UPPER_RIGHT
from scenes import GraphicCutaway, Scene, ScenePart, _face_box_around, scene_frames

GRAPHIC_TOP = 360
GRAPHIC_BOTTOM = 870
SPLIT_Y = 896
EYE_Y = 1320  # Keep hair and headroom above the eyes even during a forward lean.
EYE_SPAN = 145
DARK_MATTE = (16, 16, 16)


SOFT_SPLIT_START = 706
SOFT_SPLIT_END = 970
PORTRAIT_PUSH = 1.22
PORTRAIT_EYE_Y = 1280
PORTRAIT_CENTER_X = 488
EDGE_SAFE_SPANS = 1.55
EDGE_PUSH = 1.41


def portrait_geometry(context):
    """Map the actual crop to the recording coordinates, including off-centre subjects."""
    eye_x, eye_y = context.eye_center
    # Keep original edges at the edge of the screen if the camera already cropped the head.
    margin = min(eye_x, CANVAS_WIDTH - eye_x)
    proximity = max(0., min(1., (EDGE_SAFE_SPANS * context.eye_span - margin) / context.eye_span))
    scale = PORTRAIT_PUSH + proximity * (EDGE_PUSH - PORTRAIT_PUSH)
    left = round(min(0, max(CANVAS_WIDTH * (1-scale), PORTRAIT_CENTER_X - scale * eye_x)))
    top = round(PORTRAIT_EYE_Y - scale * eye_y)
    return (left, top), (left + scale * eye_x, top + scale * eye_y), scale


def blend_portrait(canvas, context):
    """Reveal the live shot over the existing background, feathering the horizontal seam."""
    offset, _, scale = portrait_geometry(context)
    width, height = context.display.size
    speaker = context.display.resize((round(width * scale), round(height * scale)), Image.Resampling.LANCZOS)
    left, top = offset
    vertical = np.clip((np.arange(speaker.height) + top - SOFT_SPLIT_START) / (SOFT_SPLIT_END - SOFT_SPLIT_START), 0, 1)
    mask = Image.fromarray(np.uint8(255 * vertical[:, None])).resize(speaker.size)
    canvas.paste(speaker, offset, mask)
    recorder = active_recorder()
    if recorder is not None:
        recorder.record_camera((left, top, left + speaker.width, top + speaker.height), "soft-split-speaker")


def _portrait(context):
    """Use exactly the same crop during layout analysis (no display) and frame rendering."""
    width, height = context.display.size if context.display is not None else CANVAS_SIZE
    scale = max(CANVAS_WIDTH / width, (CANVAS_HEIGHT - SPLIT_Y) / height, EYE_SPAN / context.eye_span)
    eye_x, eye_y = context.eye_center
    crop_width, crop_height = CANVAS_WIDTH / scale, (CANVAS_HEIGHT - SPLIT_Y) / scale
    left = max(0, min(width - crop_width, eye_x - crop_width / 2))
    top = max(0, min(height - crop_height, eye_y - (EYE_Y - SPLIT_Y) / scale))
    eyes = (eye_x - left) * scale, SPLIT_Y + (eye_y - top) * scale
    return (left, top, min(width, left + crop_width), min(height, top + crop_height)), eyes, scale


class SplitStage(Scene):
    """Scale the whole animation envelope once so entrance and exit motions retain their amplitude."""

    def __init__(self, scene, *, graphic_top=GRAPHIC_TOP):
        if not isinstance(scene, GraphicCutaway) or not (
                isinstance(scene, PixelStageScene) or hasattr(scene, "_draw_at") or hasattr(scene, "split_layer")):
            raise TypeError("SplitStage requiere una animación de Blender o una escena con capas separables.")
        if not 0 <= graphic_top < GRAPHIC_BOTTOM:
            raise ValueError(f"SplitStage: graphic_top debe estar entre 0 y {GRAPHIC_BOTTOM - 1}.")
        super().__init__(scene.start, scene.end)
        self.scene = scene
        self.graphic_top = graphic_top
        self.fit_graphic()

    def fit_graphic(self):
        """Fit the current silhouettes, including a corrected sequence on an existing plan."""
        boxes = [box for frame in scene_frames(self)
                 for _, _, _, box in self._art(frame / FRAMES_PER_SECOND, measure=True)]
        if not boxes:
            raise ValueError("SplitStage: el gráfico no se ve en ningún cuadro del tramo.")
        left = min(box[0] for box in boxes)
        top = min(box[1] for box in boxes)
        width = max(box[2] for box in boxes) - left
        height = max(box[3] for box in boxes) - top
        self.scale = min((UPPER_RIGHT - SAFE_LEFT) / width, (GRAPHIC_BOTTOM - self.graphic_top) / height)
        self.offset_x = (SAFE_LEFT + UPPER_RIGHT - width*self.scale) / 2 - left*self.scale
        self.offset_y = (self.graphic_top + GRAPHIC_BOTTOM - height*self.scale) / 2 - top*self.scale

    def _art(self, time, *, measure=False):
        # Never render the original scene onto a dummy canvas: it would record unscaled boxes.
        if isinstance(self.scene, PixelStageScene):
            for index, actor in enumerate(self.scene.actors, 1):
                sprite = self.scene._sprite(actor, time)
                if sprite is None:
                    continue
                image, left, top = sprite
                bounds = ink_box(image)
                if not bounds:
                    continue
                x0, y0, x1, y1 = bounds
                box = left+x0, top+y0, left+x1, top+y1
                yield (self.scene._part_id(f"actor-{index}"), PART_LABEL.format(actor=actor.label()),
                       None if measure else image.crop(bounds), box)
        elif hasattr(self.scene, "split_layer"):
            yield self.scene.split_layer(time, measure=measure)
        else:
            box = self.scene._box(time)
            size = box[2]-box[0], box[3]-box[1]
            image = None if measure else self.scene._draw_at(time, size)
            yield self.scene._part_id("insert"), self.scene.layout_label, image, box

    def _layers(self, time):
        for identifier, label, image, (x0, y0, x1, y1) in self._art(time):
            left, right = (round(self.offset_x + x*self.scale) for x in (x0, x1))
            top, bottom = (round(self.offset_y + y*self.scale) for y in (y0, y1))
            if right <= left or bottom <= top:
                continue
            method = Image.Resampling.NEAREST if isinstance(self.scene, PixelStageScene) else Image.Resampling.LANCZOS
            sprite = image.resize((right-left, bottom-top), method)
            box = ink_box(sprite)
            if box:
                yield ScenePart(identifier, label, (left+box[0], top+box[1], left+box[2], top+box[3])), sprite, left, top

    def layout_parts(self, time):
        return [part for part, *_ in self._layers(time)]

    @property
    def soft_portrait(self):
        return getattr(self.scene, "use_footage", False)

    def eye_point(self, context):
        if self.soft_portrait:
            return portrait_geometry(context)[1]
        return _portrait(context)[1]

    def face_box(self, context):
        _, eyes, scale = portrait_geometry(context) if self.soft_portrait else _portrait(context)
        return _face_box_around(*eyes, scale, context.eye_span)

    def render(self, context):
        canvas = Image.new("RGB", CANVAS_SIZE, DARK_MATTE)
        if isinstance(self.scene, PixelStageScene):
            canvas.paste(self.scene.background, (0, 0))
        canvas = canvas.convert("RGBA")
        recorder = active_recorder()
        if self.soft_portrait:
            source = context.display.resize((81, 144)).filter(ImageFilter.GaussianBlur(6))
            canvas = Image.blend(Image.new("RGBA", CANVAS_SIZE, DARK_MATTE),
                                 source.convert("RGBA").resize(CANVAS_SIZE), .43)
            blend_portrait(canvas, context)
        else:
            crop, _, _ = _portrait(context)
            speaker = context.display.resize((CANVAS_WIDTH, CANVAS_HEIGHT-SPLIT_Y), Image.Resampling.LANCZOS, box=crop)
            canvas.paste(speaker, (0, SPLIT_Y))
            if recorder is not None:
                recorder.record_camera(crop, self._part_id("speaker-camera"))
        for part, sprite, left, top in self._layers(context.time):
            if recorder is not None and not isinstance(self.scene, PixelStageScene):
                recorder.record_camera(part.box, self._part_id("insert-camera"))
                with recorder.element(part.id, KIND_GRAPHIC, part.label, canvas, scene=self.scene.layout_scene):
                    paste_rgba(canvas, sprite, left, top)
                if hasattr(self.scene, "blender_shot"):
                    record_volume(self.scene.blender_shot)
            else:
                paste_rgba(canvas, sprite, left, top)
        return canvas
