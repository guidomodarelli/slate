"""Cámara virtual: encuadres (zoom, posición de la cara, giro) y cortes entre «ángulos» de un mismo plano."""
import bisect
import copy
import math
from dataclasses import dataclass
from functools import partial

import numpy as np
from PIL import Image

import kinetic_paths  # noqa: F401  (adds the kit's tools/, where raster.py lives)
import raster
from layout_record import active_recorder
from constants import CANVAS_HEIGHT, CANVAS_WIDTH, DEFAULT_PUSH_PER_SECOND, FACE_SOURCE_POINT

COVERAGE_ZOOM_STEP = 0.01
MAX_COVERAGE_ZOOM = 3.0


@dataclass(frozen=True)
class Framing:
    """Encuadre: con este zoom, la cara del crudo (source_point, en píxeles del crudo a 1080×1920) queda en
    (face_x, face_y) del lienzo, girada rotation_deg. source_point vale FACE_SOURCE_POINT, la cara de EXEN6302: con
    otra grabación, pasá dónde está la cara en ese crudo (por ejemplo, el centro de los ojos de eye_tracking_start)."""
    zoom: float
    face_x: float
    face_y: float
    rotation_deg: float = 0.0
    push_per_second: float = DEFAULT_PUSH_PER_SECOND
    source_point: tuple = FACE_SOURCE_POINT


def face_framing(source_point):
    """Un Framing que ya sabe dónde está la cara en este crudo: Shot = face_framing((430, 820)); Shot(1.2, 540, 800)."""
    return partial(Framing, source_point=tuple(source_point))


def _inverse_coefficients(framing, zoom):
    """Coeficientes AFFINE de PIL: para cada punto del lienzo, de qué punto del crudo sale."""
    radians = math.radians(framing.rotation_deg)
    cosine, sine = math.cos(radians), math.sin(radians)
    source_x, source_y = framing.source_point
    a, b = cosine / zoom, sine / zoom
    d, e = -sine / zoom, cosine / zoom
    c = source_x - a * framing.face_x - b * framing.face_y
    f = source_y - d * framing.face_x - e * framing.face_y
    return a, b, c, d, e, f


def map_point(framing, zoom, point):
    """Lleva un punto del crudo al lienzo con el mismo encuadre."""
    radians = math.radians(framing.rotation_deg)
    cosine, sine = math.cos(radians), math.sin(radians)
    relative_x = (point[0] - framing.source_point[0]) * zoom
    relative_y = (point[1] - framing.source_point[1]) * zoom
    return (framing.face_x + cosine * relative_x - sine * relative_y,
            framing.face_y + sine * relative_x + cosine * relative_y)


def _covers_canvas(framing, zoom, source_size):
    a, b, c, d, e, f = _inverse_coefficients(framing, zoom)
    width, height = source_size
    for x, y in ((0, 0), (CANVAS_WIDTH, 0), (0, CANVAS_HEIGHT), (CANVAS_WIDTH, CANVAS_HEIGHT)):
        source_x, source_y = a * x + b * y + c, d * x + e * y + f
        if not (0 <= source_x <= width and 0 <= source_y <= height):
            return False
    return True


def coverage_zoom(framing, zoom, source_size=(CANVAS_WIDTH, CANVAS_HEIGHT)):
    """El zoom más chico (≥ el pedido) con el que no quedan bordes negros."""
    while not _covers_canvas(framing, zoom, source_size) and zoom < MAX_COVERAGE_ZOOM:
        zoom += COVERAGE_ZOOM_STEP
    return zoom


def apply_framing(image, framing, zoom, source_scale=1.0):
    """El encuadre sobre el lienzo de 1080×1920. source_scale dice qué tamaño tiene la imagen respecto del crudo
    (0,5 para una máscara a media resolución): la escala va dentro de la misma transformación, sin agrandarla antes."""
    coefficients = tuple(value * source_scale for value in _inverse_coefficients(framing, zoom))
    recorder = active_recorder()
    if recorder is not None and image.mode != "L":
        recorder.record_camera(coefficients)
    return _transform(image, coefficients, (CANVAS_WIDTH, CANVAS_HEIGHT))


def _transform(image, coefficients, size):
    """Pillow's bilinear AFFINE transform, done by the kit. A mask (L) is still L; an image comes out on a new RGBA
    canvas, opaque outside the raw take too (black)."""
    if image.mode == "L":
        return Image.fromarray(raster.affine(np.asarray(image), coefficients, size, border=0))
    pixels = raster.pixels(image if image.mode == "RGBA" else image.convert("RGBA"))
    return raster.canvas(raster.affine(pixels, coefficients, size))


def _crop_box(size, aspect_ratio, center_y=None):
    """La caja (izquierda, arriba, derecha, abajo) que recorta crop_center sobre una imagen de ese tamaño."""
    width, height = size
    if width / height > aspect_ratio:
        new_width = int(height * aspect_ratio)
        left = (width - new_width) // 2
        return left, 0, left + new_width, height
    new_height = int(width / aspect_ratio)
    middle = height // 2 if center_y is None else int(center_y)
    top = int(np.clip(middle - new_height // 2, 0, height - new_height))
    return 0, top, width, top + new_height


def apply_framing_to_size(image, framing, zoom, size):
    """Lo mismo que encuadrar en el lienzo, recortar al centro con la proporción de size y achicar a size (para las
    tarjetas de video), pero encuadrando solo la parte que se recorta: el mismo resultado (salvo algún redondeo de
    1 nivel) con un tercio menos de píxeles. (Encuadrar directo al tamaño final sería más rápido, pero sin el filtro de achicar los bordes
    finos se serruchan: hasta 55 niveles de diferencia en el pelo.)"""
    left, top, right, bottom = _crop_box((CANVAS_WIDTH, CANVAS_HEIGHT), size[0] / size[1])
    a, b, c, d, e, f = _inverse_coefficients(framing, zoom)
    coefficients = (a, b, c + a * left + b * top, d, e, f + d * left + e * top)
    cropped = _transform(image, coefficients, (right - left, bottom - top))
    return cropped.resize(size, Image.Resampling.BILINEAR)


class FramingTimeline:
    """Encuadres que cambian por corte en tiempos dados, con un leve acercamiento continuo dentro de cada uno."""

    def __init__(self, keyframes, *, rests=()):
        self.rests = sorted(rests, key=lambda rest: rest.start)
        self.keyframes = sorted(keyframes, key=lambda keyframe: keyframe[0])
        self.times = [time for time, _ in self.keyframes]
        self.base_zooms = [coverage_zoom(framing, framing.zoom) for _, framing in self.keyframes]
        for (time, framing), zoom in zip(self.keyframes, self.base_zooms):
            if zoom > framing.zoom + 0.005:
                print(f"  · encuadre de {time:.2f}s: subo el zoom de {framing.zoom:.2f} a {zoom:.2f} para no mostrar bordes")

    def at(self, time):
        """Devuelve (encuadre, zoom actual, segundos desde el último corte, segundos hasta el próximo)."""
        index = max(0, bisect.bisect_right(self.times, time) - 1)
        start_time, framing = self.keyframes[index]
        since_change = time - start_time
        until_change = self.times[index + 1] - time if index + 1 < len(self.times) else math.inf
        # Pause only the drift clock. Cuts and their transitions stay on video time.
        elapsed = 0.
        cursor = start_time
        for rest in self.rests:
            if rest.start >= time:
                break
            elapsed += max(0., rest.start - cursor)
            cursor = max(cursor, rest.end)
        elapsed += max(0., time - cursor)
        zoom = self.base_zooms[index] + framing.push_per_second * elapsed
        return framing, zoom, since_change, until_change

    def between(self, start, end):
        """The same framings between start and end: the one before start (it tells how long ago the cut was), the ones
        that start in between and the next one."""
        first = max(0, bisect.bisect_right(self.times, start) - 1)
        stop = bisect.bisect_right(self.times, end) + 1
        part = copy.copy(self)
        part.keyframes, part.times, part.base_zooms = (values[first:stop] for values in
                                                       (self.keyframes, self.times, self.base_zooms))
        return part

    def cut_times(self):
        return list(self.times[1:])


def crop_center(image, aspect_ratio, center_y=None):
    """Recorta al centro con la proporción ancho/alto pedida (para tarjetas y pantallas)."""
    return image.crop(_crop_box(image.size, aspect_ratio, center_y))
