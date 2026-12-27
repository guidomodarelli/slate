"""Distinguish internal movement from a held graphic while captions continue to animate."""
from collections import defaultdict
from math import ceil, floor

import numpy as np

from kinetic_delivery import is_illustration
from reel_contracts import KIND_GRAPHIC, KIND_TEXT
from .constants import (GRAPHIC_MOTION_MIN_PIXELS, GRAPHIC_MOTION_MIN_SHARE, GRAPHIC_PIXEL_CHANGE,
                        MAX_GRAPHIC_HOLD_SECONDS, PIXELATE_ANALYSIS_SIZE)


class GraphicMotion:
    """Watch the actual artwork during the existing video pass, retaining one reference image."""

    def __init__(self, elements, size, shots, fps):
        self.fps = fps
        self.start = self.last = self.shot = None
        self.spans = []
        self.subjects = defaultdict(list)
        self.captions = defaultdict(list)
        width, height = PIXELATE_ANALYSIS_SIZE
        for item in elements:
            if item.kind not in (KIND_GRAPHIC, KIND_TEXT):
                continue
            graphic = is_illustration(item)
            for index, (left, top, right, bottom) in item.boxes.items():
                # A typographic Blender scene is the subject. A caption over it is not.
                subject = graphic or (item.kind == KIND_GRAPHIC and item.letters and index in shots)
                target = self.subjects if subject else self.captions
                x1, x2 = max(0, floor(left * width / size[0])), min(width, ceil(right * width / size[0]))
                y1, y2 = max(0, floor(top * height / size[1])), min(height, ceil(bottom * height / size[1]))
                if x2 > x1 and y2 > y1:
                    target[index].append((slice(y1, y2), slice(x1, x2)))

    def _finish(self):
        if self.start is not None and self.last + 1 - self.start >= self.fps * MAX_GRAPHIC_HOLD_SECONDS:
            self.spans.append((self.start / self.fps, (self.last + 1) / self.fps))
        self.start = None

    def observe(self, index, gray, shot):
        boxes = self.subjects.get(index)
        if not boxes:
            self._finish()
            return
        region = np.zeros(gray.shape, dtype=bool)
        if shot and len(boxes) > 1:
            # A connection or hand-off can cross the gap between stationary parts of the same shot.
            rows, columns = zip(*boxes)
            region[min(row.start for row in rows):max(row.stop for row in rows),
                   min(column.start for column in columns):max(column.stop for column in columns)] = True
        else:
            for box in boxes:
                region[box] = True
        captions = self.captions.get(index, ())
        for box in captions:
            region[box] = False
        if not region.any():
            self._finish()
            return
        if self.start is not None:
            if self.last + 1 != index or self.shot != shot:
                self._finish()
            else:
                # Accumulate slow travel relative to the last visible change, not just the previous frame.
                active = region | self.reference_region
                for box in (*captions, *self.reference_captions):
                    active[box] = False
                count = np.count_nonzero(active)
                change = np.count_nonzero(np.abs(gray[active] - self.reference[active]) > GRAPHIC_PIXEL_CHANGE)
                if change >= max(GRAPHIC_MOTION_MIN_PIXELS, GRAPHIC_MOTION_MIN_SHARE * count):
                    self._finish()
        if self.start is None:
            self.start, self.shot = index, shot
            self.reference, self.reference_region, self.reference_captions = gray, region, captions
        self.last = index

    def intervals(self):
        self._finish()
        return tuple(self.spans)
