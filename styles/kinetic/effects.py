"""Full-frame transitions and focus effects for the kinetic renderer."""
import math

import numpy as np
from PIL import Image, ImageFilter

import kinetic_paths  # noqa: F401  (adds the kit's tools/, where raster.py lives)
import raster
from constants import (CANVAS_HEIGHT, CANVAS_SIZE, CANVAS_WIDTH, DEFOCUS_MAX_RADIUS_PX, DEFOCUS_SECONDS,
                       FRAMES_PER_SECOND, PIXELATE_HALF_SECONDS, PIXELATE_MAX_BLOCK_PX, ZOOM_BLUR_SAMPLES)
from motion import ease_in_cubic, ease_out_cubic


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
