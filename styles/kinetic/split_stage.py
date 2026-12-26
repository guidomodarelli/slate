"""Keep one stable graphic stage above an eye-tracked speaker, without a second inset."""
import math

from PIL import Image

from constants import CANVAS_HEIGHT, CANVAS_SIZE, CANVAS_WIDTH, FRAMES_PER_SECOND
from layout_record import KIND_GRAPHIC, active_recorder, ink_box
from motion import paste_rgba
from pixel_stage import PART_LABEL, PixelStageScene
from safe_layout import SAFE_LEFT, UPPER_RIGHT
from scenes import GraphicCutaway, Scene, ScenePart, _face_box_around

GRAPHIC_TOP = 360
GRAPHIC_BOTTOM = 870
SPLIT_Y = 896
EYE_Y = 1320  # Keep hair and headroom above the eyes even during a forward lean.
EYE_SPAN = 145
DARK_MATTE = (16, 16, 16)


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
        if not isinstance(scene, GraphicCutaway) or not (isinstance(scene, PixelStageScene) or hasattr(scene, "_draw_at")):
            raise TypeError("SplitStage requiere PixelStageScene o InsertScene.")
        if not 0 <= graphic_top < GRAPHIC_BOTTOM:
            raise ValueError(f"SplitStage: graphic_top debe estar entre 0 y {GRAPHIC_BOTTOM - 1}.")
        super().__init__(scene.start, scene.end)
        self.scene = scene
        self.graphic_top = graphic_top
        first = math.ceil(self.start * FRAMES_PER_SECOND)
        stop = math.ceil(self.end * FRAMES_PER_SECOND)
        boxes = [box for frame in range(first, stop)
                 for _, _, _, box in self._art(frame / FRAMES_PER_SECOND, measure=True)]
        if not boxes:
            raise ValueError("SplitStage: el gráfico no se ve en ningún cuadro del tramo.")
        left = min(box[0] for box in boxes)
        top = min(box[1] for box in boxes)
        width = max(box[2] for box in boxes) - left
        height = max(box[3] for box in boxes) - top
        self.scale = min((UPPER_RIGHT - SAFE_LEFT) / width, (GRAPHIC_BOTTOM - graphic_top) / height)
        self.offset_x = (SAFE_LEFT + UPPER_RIGHT - width*self.scale) / 2 - left*self.scale
        self.offset_y = (graphic_top + GRAPHIC_BOTTOM - height*self.scale) / 2 - top*self.scale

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

    def eye_point(self, context):
        return _portrait(context)[1]

    def face_box(self, context):
        _, eyes, scale = _portrait(context)
        return _face_box_around(*eyes, scale, context.eye_span)

    def render(self, context):
        canvas = Image.new("RGB", CANVAS_SIZE, DARK_MATTE)
        if isinstance(self.scene, PixelStageScene):
            canvas.paste(self.scene.background, (0, 0))
        canvas = canvas.convert("RGBA")
        crop, _, _ = _portrait(context)
        speaker = context.display.resize((CANVAS_WIDTH, CANVAS_HEIGHT-SPLIT_Y), Image.Resampling.LANCZOS, box=crop)
        canvas.paste(speaker, (0, SPLIT_Y))
        recorder = active_recorder()
        if recorder is not None:
            recorder.record_camera(crop, self._part_id("speaker-camera"))
        for part, sprite, left, top in self._layers(context.time):
            if recorder is not None and not isinstance(self.scene, PixelStageScene):
                recorder.record_camera(part.box, self._part_id("insert-camera"))
                with recorder.element(part.id, KIND_GRAPHIC, part.label, canvas, scene=self.scene.layout_scene):
                    paste_rgba(canvas, sprite, left, top)
            else:
                paste_rgba(canvas, sprite, left, top)
        return canvas
