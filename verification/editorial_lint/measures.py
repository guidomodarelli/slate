"""Medidas del layout que usan varias reglas: ilustraciones (con las escenas pixel juntas), cambios de ángulo y niveles
de zoom."""
import re
from dataclasses import dataclass
from statistics import median

from reel_contracts import KIND_FACE, KIND_GRAPHIC, KIND_TEXT

from .constants import (ACCENT_STROKE_ID_PREFIX, ACTOR_SUFFIX_PATTERN, ANGLE_CUT_MIN_CHANGE, FRAME_AREA_PX)

ACTOR_SUFFIX = re.compile(ACTOR_SUFFIX_PATTERN)
ZOOM_LEVEL_TOLERANCE = 1 + ANGLE_CUT_MIN_CHANGE


@dataclass(frozen=True)
class Illustration:
    """Una ilustración, un objeto pixel o una escena (los actores de una escena pixel van juntos)."""
    name: str
    first_frame: int
    last_frame: int
    peak_width: int
    peak_height: int
    peak_area_share: float

    def seconds(self, fps):
        return self.first_frame / fps, (self.last_frame + 1) / fps

    @property
    def longest_side(self):
        return max(self.peak_width, self.peak_height)


def is_illustration(element):
    """Un gráfico que no es un trazo de énfasis ni las letras de un gráfico (esas se juzgan como texto)."""
    return (element.kind == KIND_GRAPHIC and not element.letters and not element.id.startswith(ACCENT_STROKE_ID_PREFIX))


def illustrations_of(elements):
    """Las ilustraciones del layout. Los «…-actor-N» de una escena pixel forman una sola, con la caja que los junta."""
    groups = {}
    for element in elements:
        if not is_illustration(element):
            continue
        match = ACTOR_SUFFIX.match(element.id)
        groups.setdefault(match.group("scene") if match else element.id, []).append(element)
    found = []
    for name, members in groups.items():
        frames = sorted({frame for member in members for frame in member.boxes})
        peak = (0, 0, 0)
        for frame in frames:
            boxes = [member.boxes[frame] for member in members if frame in member.boxes]
            width = max(box[2] for box in boxes) - min(box[0] for box in boxes)
            height = max(box[3] for box in boxes) - min(box[1] for box in boxes)
            if width * height > peak[0] * peak[1]:
                peak = (width, height, frame)
        found.append(Illustration(name, frames[0], frames[-1], peak[0], peak[1], peak[0] * peak[1] / FRAME_AREA_PX))
    return sorted(found, key=lambda item: item.first_frame)


def face_widths(elements):
    """{cuadro: ancho de la caja de la cara}, o {} si el layout no tiene cara."""
    for element in elements:
        if element.kind == KIND_FACE:
            return {frame: box[2] - box[0] for frame, box in element.boxes.items()}
    return {}


def angle_cuts(elements, fps):
    """Segundos de los cambios de ángulo: saltos del ancho de la cara entre dos cuadros seguidos."""
    widths = face_widths(elements)
    return [frame / fps for frame in sorted(widths)
            if frame - 1 in widths and abs(widths[frame] / widths[frame - 1] - 1) >= ANGLE_CUT_MIN_CHANGE]


def zoom_levels(elements, fps):
    """Cuántos planos de zoom distintos hay: el ancho típico de la cara en cada toma (entre dos cambios de ángulo),
    agrupado con la tolerancia de un cambio de ángulo. None si el layout no tiene cara."""
    widths = face_widths(elements)
    if not widths:
        return None
    frames = sorted(widths)
    shots, current = [], [widths[frames[0]]]
    for previous, frame in zip(frames, frames[1:]):
        if frame - previous > 1 or abs(widths[frame] / widths[previous] - 1) >= ANGLE_CUT_MIN_CHANGE:
            shots.append(current)
            current = []
        current.append(widths[frame])
    shots.append(current)
    typical = sorted(median(shot) for shot in shots)
    levels, base = 0, None
    for width in typical:
        if base is None or width > base * ZOOM_LEVEL_TOLERANCE:
            levels, base = levels + 1, width
    return levels


def text_words(elements):
    """Las palabras de texto del layout, sin las copias que van encima de la persona en una escena sin máscara."""
    return [element for element in elements if element.kind == KIND_TEXT and not element.unmasked_of]


def text_height(element):
    return max(box[3] - box[1] for box in element.boxes.values())


def first_time(element, fps):
    return min(element.boxes) / fps
