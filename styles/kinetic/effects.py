"""Full-frame effects: brushstroke light leaks (only to re-render older plans), zoom blur (on cuts between angles and
in the folder scene), pixelate (on a cut, from the plan) and focus blur."""
import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import kinetic_paths  # noqa: F401  (adds the kit's tools/, where raster.py lives)
import raster
from constants import (FRAMES_PER_SECOND, CANVAS_HEIGHT, CANVAS_SIZE, CANVAS_WIDTH, DEFOCUS_MAX_RADIUS_PX, DEFOCUS_SECONDS,
                       LEAK_HIGHLIGHT, LEAK_ORANGE, LEAK_STROKE, LEAK_YELLOW, LIGHT_LEAK_FALL_SECONDS,
                       LIGHT_LEAK_RISE_SECONDS, PIXELATE_HALF_SECONDS, PIXELATE_MAX_BLOCK_PX, ZOOM_BLUR_SAMPLES)
from motion import clamp01, ease_in_cubic, ease_out_cubic

TEXTURE_SIZE = (540, 960)
STROKE_SPECKLE_RATIO = 0.14
LEAK_EXPOSURE_BOOST = 0.45
LEAK_STROKE_OPACITY = 0.86
LEAK_WASHOUT_START = 0.55
LEAK_DRIFT_PX = 70

# Hotspot del destello y pinceladas (coordenadas relativas, ancho relativo al lienzo) para cada variante.
LEAK_VARIANTS = (
    {"hotspot": (0.30, 0.34), "strokes": [([(0.02, 0.27), (0.78, 0.25)], 0.075), ([(0.21, 0.25), (0.22, 0.57)], 0.08),
                                          ([(0.04, 0.98), (0.96, 0.73)], 0.065)]},
    {"hotspot": (0.72, 0.26), "strokes": [([(0.98, 0.20), (0.24, 0.24)], 0.07), ([(0.78, 0.22), (0.76, 0.50)], 0.075),
                                          ([(0.02, 0.80), (0.92, 0.95)], 0.06)]},
    {"hotspot": (0.50, 0.62), "strokes": [([(0.08, 0.10), (0.92, 0.36)], 0.06), ([(0.30, 0.58), (0.97, 0.88)], 0.085)]},
)


def _gradient(hotspot):
    width, height = TEXTURE_SIZE
    columns, rows = np.meshgrid(np.arange(width, dtype=np.float32), np.arange(height, dtype=np.float32))
    distance = np.hypot(columns - hotspot[0] * width, rows - hotspot[1] * height) / math.hypot(width, height)
    distance = np.clip(distance * 1.6, 0, 1)[..., None]
    highlight, yellow, orange = (np.array(color, np.float32) / 255 for color in (LEAK_HIGHLIGHT, LEAK_YELLOW, LEAK_ORANGE))
    first = np.clip(distance / 0.35, 0, 1)
    second = np.clip((distance - 0.35) / 0.5, 0, 1)
    return (highlight * (1 - first) + yellow * first) * (1 - second) + orange * second


def _strokes(strokes, seed):
    """Pinceladas ásperas: muchos óvalos irregulares a lo largo de un trazo, con huecos de grano."""
    width, height = TEXTURE_SIZE
    rng = np.random.default_rng(seed)
    mask = Image.new("L", TEXTURE_SIZE, 0)
    draw = ImageDraw.Draw(mask)
    for points, relative_width in strokes:
        stroke_width = relative_width * width
        for (start_x, start_y), (end_x, end_y) in zip(points, points[1:]):
            length = math.hypot((end_x - start_x) * width, (end_y - start_y) * height)
            steps = max(2, int(length / (stroke_width / 3)))
            for step in range(steps + 1):
                fraction = step / steps
                center_x = (start_x + (end_x - start_x) * fraction) * width
                center_y = (start_y + (end_y - start_y) * fraction) * height
                radius = stroke_width / 2 * rng.uniform(0.75, 1.2)
                draw.ellipse([center_x - radius, center_y - radius * 0.8, center_x + radius, center_y + radius * 0.8],
                             fill=int(rng.uniform(170, 255)))
    speckles = (rng.random((height, width)) > STROKE_SPECKLE_RATIO).astype(np.float32)
    texture = np.asarray(mask, np.float32) / 255 * speckles
    softened = Image.fromarray((texture * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2))
    return np.asarray(softened, np.float32) / 255


@lru_cache(maxsize=None)
def _leak_textures(variant):
    settings = LEAK_VARIANTS[variant % len(LEAK_VARIANTS)]
    gradient = Image.fromarray((_gradient(settings["hotspot"]) * 255).astype(np.uint8)).resize(CANVAS_SIZE, Image.Resampling.BILINEAR)
    strokes = Image.fromarray((_strokes(settings["strokes"], variant) * 255).astype(np.uint8)).resize(CANVAS_SIZE, Image.Resampling.BILINEAR)
    return np.asarray(gradient, np.float32) / 255, np.asarray(strokes, np.float32) / 255


class LightLeak:
    """Destello amarillo-naranja con pinceladas, centrado en peak_time (tapa un corte)."""

    def __init__(self, peak_time, variant=0):
        self.peak_time = peak_time
        self.variant = variant

    def intensity(self, time):
        offset = time - self.peak_time
        if -LIGHT_LEAK_RISE_SECONDS <= offset < 0:
            return ease_in_cubic(clamp01(1 + offset / LIGHT_LEAK_RISE_SECONDS))
        if 0 <= offset <= LIGHT_LEAK_FALL_SECONDS:
            return 1 - ease_out_cubic(clamp01(offset / LIGHT_LEAK_FALL_SECONDS))
        return 0.0

    def apply(self, frame, time):
        strength = self.intensity(time)
        if strength <= 0.01:
            return frame
        gradient, strokes = _leak_textures(self.variant)
        drift = int((time - self.peak_time) * LEAK_DRIFT_PX / LIGHT_LEAK_FALL_SECONDS)
        if drift:
            strokes = np.roll(strokes, drift, axis=1)
        base = frame[..., :3].astype(np.float32) / 255
        lit = 1 - (1 - base) * (1 - gradient * strength)
        lit = np.clip(lit * (1 + LEAK_EXPOSURE_BOOST * strength), 0, 1)
        washout = max(0.0, strength - LEAK_WASHOUT_START) / (1 - LEAK_WASHOUT_START)
        if washout > 0:
            lit = lit * (1 - 0.7 * washout) + gradient * 0.7 * washout
        alpha = (strokes * min(1.0, strength * 1.15) * LEAK_STROKE_OPACITY)[..., None]
        stroke_color = np.array(LEAK_STROKE, np.float32) / 255
        result = lit * (1 - alpha) + stroke_color * alpha
        lit_frame = frame.copy()
        lit_frame[..., :3] = np.clip(result, 0, 1) * 255
        return lit_frame


class Pixelate:
    """A pixelate transition that grows and comes back, centered on peak_time (a cut): the blocks grow from 4 px to
    PIXELATE_MAX_BLOCK_PX at the peak and shrink back within PIXELATE_HALF_SECONDS on each side (Guido, 03/12/2026:
    the transitions come back)."""

    def __init__(self, peak_time):
        self.peak_time = peak_time

    def closeness(self, time):
        """How close the most pixelated moment is: 1 at the cut, 0 or less when it no longer shows."""
        return 1 - abs(time - self.peak_time) / PIXELATE_HALF_SECONDS

    def apply(self, frame, time):
        closeness = self.closeness(time)
        if closeness <= 0:
            return frame
        block = int(4 + (PIXELATE_MAX_BLOCK_PX - 4) * ease_in_cubic(closeness))
        small_size = (max(1, CANVAS_WIDTH // block), max(1, CANVAS_HEIGHT // block))
        image = Image.fromarray(frame).resize(small_size, Image.Resampling.BOX).resize(CANVAS_SIZE, Image.Resampling.NEAREST)
        return np.asarray(image)


def defocus(frame, time):
    """Arranque desenfocado que entra en foco (como el primer cuadro de la referencia)."""
    if time >= DEFOCUS_SECONDS:
        return frame
    radius = DEFOCUS_MAX_RADIUS_PX * (1 - ease_out_cubic(time / DEFOCUS_SECONDS))
    if radius < 0.6:
        return frame
    small = Image.fromarray(frame).resize((CANVAS_WIDTH // 4, CANVAS_HEIGHT // 4), Image.Resampling.BILINEAR)
    blurred = small.filter(ImageFilter.GaussianBlur(radius / 4)).resize(CANVAS_SIZE, Image.Resampling.BICUBIC)
    return np.asarray(blurred)


def zoom_blur(image, strength, center):
    """Desenfoque radial de zoom (varias copias apenas agrandadas, promediadas)."""
    if strength < 0.004:
        return image
    accumulator = raster.pixels(image).astype(np.uint16)   # the copy that is not enlarged (scale 1) is the image itself
    source = raster.pixels(image)
    center_x, center_y = center
    for sample in range(1, ZOOM_BLUR_SAMPLES):
        scale = 1 + strength * sample / (ZOOM_BLUR_SAMPLES - 1)
        inverse = 1 / scale
        coefficients = (inverse, 0, center_x * (1 - inverse), 0, inverse, center_y * (1 - inverse))
        accumulator += raster.affine(source, coefficients)
    blurred = (accumulator // ZOOM_BLUR_SAMPLES).astype(np.uint8)
    return raster.canvas(blurred) if image.mode == "RGBA" else Image.fromarray(blurred)


def scale_about(image, scale, center, fill=(0, 0, 0)):
    """Agranda (o achica) toda la imagen alrededor de un punto, manteniendo el tamaño del lienzo."""
    inverse = 1 / scale
    coefficients = (inverse, 0, center[0] * (1 - inverse), 0, inverse, center[1] * (1 - inverse))
    return Image.fromarray(raster.affine(raster.pixels(image), coefficients, border=(*fill, 255)))


def directional_blur_frame(frame, delta_x, delta_y):
    """Desenfoque de movimiento de cámara sobre el cuadro entero."""
    length = math.hypot(delta_x, delta_y)
    if length < 2:
        return frame
    samples = int(max(3, min(9, length / 8)))
    pad_x, pad_y = int(abs(delta_x) / 2) + 1, int(abs(delta_y) / 2) + 1
    padded = np.pad(frame.astype(np.float32), ((pad_y, pad_y), (pad_x, pad_x), (0, 0)), mode="edge")
    height, width = frame.shape[:2]
    accumulator = np.zeros((height, width, 3), np.float32)
    for sample in range(samples):
        fraction = sample / (samples - 1) - 0.5
        offset_x = int(round(pad_x + fraction * delta_x))
        offset_y = int(round(pad_y + fraction * delta_y))
        accumulator += padded[offset_y:offset_y + height, offset_x:offset_x + width]
    return (accumulator / samples).astype(np.uint8)


def idea_glitch(frame, time, start):
    """Two localized channel offsets on the incoming cutaway, before the captions."""
    step = math.floor((time - start) * FRAMES_PER_SECOND + 1e-8)
    if step not in (0, 1):
        return frame
    shifted = np.array(frame)
    for top, height, direction in ((.24, .025, 1), (.42, .05, -1), (.72, .018, 1)):
        row = round(frame.height * top)
        band = shifted[row:row + round(frame.height * height)]
        offset = direction * (14 if step == 0 else -5)
        for channel, distance in enumerate((offset, offset//2, -offset)):
            band[:, :, channel] = np.roll(band[:, :, channel], distance, axis=1)
    return Image.fromarray(shifted)
