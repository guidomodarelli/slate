"""Choose one collision-free cutaway corner and crop the moving speaker around their eyes."""
from functools import lru_cache
from itertools import chain
import math

import numpy as np
from PIL import Image

from constants import CANVAS_SIZE, FRAMES_PER_SECOND
from face_avoidance import ink_boxes
from safe_layout import SAFE_BOTTOM, SAFE_LEFT, SAFE_RIGHT, SAFE_TOP

DIAMETER = 310
FEATHER_PX = 12
GUTTER = 24
CROP_SPANS = 4.6
EYE_LINE = .42


def _free_corner(scene, blocks, frame_count):
    frames = range(max(0, math.ceil(scene.start * FRAMES_PER_SECOND)),
                   min(frame_count, math.ceil(scene.end * FRAMES_PER_SECOND)))
    if not frames:
        return None
    corners = [(left, top) for top in (SAFE_TOP + GUTTER, SAFE_BOTTOM - GUTTER - DIAMETER)
               for left in (SAFE_LEFT + GUTTER, SAFE_RIGHT - GUTTER - DIAMETER)]
    boxes = (part.box for frame in frames for part in scene.layout_parts(frame / FRAMES_PER_SECOND))
    overlays = (ink_boxes(block, frames).values() for block in blocks
                if any(block.is_visible(block.moment_at(frame / FRAMES_PER_SECOND)
                                        if hasattr(block, "moment_at") else frame / FRAMES_PER_SECOND)
                       for frame in frames))
    for occupied in chain((boxes,), overlays):
        for x0, y0, x1, y1 in occupied:
            corners = [(left, top) for left, top in corners
                       if x1 + GUTTER <= left or x0 >= left + DIAMETER + GUTTER
                       or y1 + GUTTER <= top or y0 >= top + DIAMETER + GUTTER]
            if not corners:
                return None
    return corners[0]


def place_windows(plan, frame_count):
    """Reserve a single portrait for the last eligible full-screen explanation."""
    eligible = [scene for scene in plan.scenes if getattr(scene, "speaker_cutaway", False)]
    for scene in plan.scenes:
        if hasattr(scene, "speaker_corner"):
            scene.speaker_corner = None
    if plan.speaker_window and eligible:
        scene = eligible[-1]
        scene.speaker_corner = _free_corner(scene, plan.text_blocks, frame_count)


@lru_cache(maxsize=1)
def _mask():
    y, x = np.ogrid[:DIAMETER, :DIAMETER]
    radius = np.hypot(x + .5 - DIAMETER/2, y + .5 - DIAMETER/2)
    fade = np.clip((DIAMETER/2 - radius) / FEATHER_PX, 0, 1)
    return Image.fromarray((255 * fade**2 * (3 - 2 * fade)).astype(np.uint8))


def geometry(context, corner):
    width, height = context.display.size if context.display is not None else CANVAS_SIZE
    side = min(width, height, max(1, context.eye_span * CROP_SPANS))
    x, y = context.eye_center
    left = min(max(0, x - side / 2), width - side)
    top = min(max(0, y - side * EYE_LINE), height - side)
    scale = DIAMETER / side
    eyes = corner[0] + (x-left)*scale, corner[1] + (y-top)*scale
    return (left, top, left+side, top+side), eyes, scale


def draw_window(canvas, context, corner):
    crop, _, _ = geometry(context, corner)
    speaker = context.display.resize((DIAMETER, DIAMETER), Image.Resampling.LANCZOS, box=crop)
    canvas.paste(speaker, corner, _mask())
