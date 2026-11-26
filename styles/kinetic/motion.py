"""Curvas de animación, desenfoques de movimiento y pegado seguro de imágenes RGBA."""
import math

import numpy as np
from PIL import Image, ImageFilter

from layout_record import note_paste

MIN_DIRECTIONAL_BLUR_PX = 1.5
MIN_GAUSSIAN_BLUR_PX = 0.4
ALPHA_EPSILON = 1e-4


def clamp01(value):
    return max(0.0, min(1.0, value))


def lerp(start, end, progress):
    return start + (end - start) * progress


def ease_out_cubic(progress):
    return 1 - (1 - progress) ** 3


def ease_in_cubic(progress):
    return progress ** 3


def ease_in_out_cubic(progress):
    if progress < 0.5:
        return 4 * progress ** 3
    return 1 - (-2 * progress + 2) ** 3 / 2


def ease_out_back(progress, overshoot=1.5):
    shifted = progress - 1
    return 1 + (overshoot + 1) * shifted ** 3 + overshoot * shifted ** 2


def to_premultiplied(image):
    rgba = np.asarray(image.convert("RGBA"), dtype=np.float32) / 255
    rgba[..., :3] *= rgba[..., 3:4]
    return rgba


def from_premultiplied(premultiplied):
    alpha = premultiplied[..., 3:4]
    color = np.where(alpha > ALPHA_EPSILON, premultiplied[..., :3] / np.maximum(alpha, ALPHA_EPSILON), 0)
    result = np.concatenate([color, alpha], axis=2)
    return Image.fromarray((np.clip(result, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA")


def directional_blur(image, delta_x, delta_y):
    """Desenfoque de movimiento a lo largo de (delta_x, delta_y).

    Devuelve (imagen, corrimiento_x, corrimiento_y): la imagen crece para que el rastro no se corte, y el
    corrimiento dice cuánto se movió su esquina superior izquierda respecto de la original.
    """
    length = math.hypot(delta_x, delta_y)
    if length < MIN_DIRECTIONAL_BLUR_PX:
        return image, 0, 0
    samples = int(max(4, min(16, length / 7)))
    margin_x = int(abs(delta_x) / 2) + 2
    margin_y = int(abs(delta_y) / 2) + 2
    premultiplied = to_premultiplied(image)
    height, width = premultiplied.shape[:2]
    accumulator = np.zeros((height + 2 * margin_y, width + 2 * margin_x, 4), np.float32)
    for sample_index in range(samples):
        fraction = sample_index / (samples - 1) - 0.5
        offset_x = int(round(margin_x + fraction * delta_x))
        offset_y = int(round(margin_y + fraction * delta_y))
        accumulator[offset_y:offset_y + height, offset_x:offset_x + width] += premultiplied
    accumulator /= samples
    return from_premultiplied(accumulator), -margin_x, -margin_y


def gaussian_blur_rgba(image, radius):
    """Desenfoque gaussiano sin halos oscuros (trabaja con alfa premultiplicado)."""
    if radius < MIN_GAUSSIAN_BLUR_PX:
        return image
    # «RGBa» es RGBA con el color premultiplicado por el alfa: PIL desenfoca así sin halos y sin pasar por numpy.
    return image.convert("RGBA").convert("RGBa").filter(ImageFilter.GaussianBlur(radius)).convert("RGBA")


def multiply_alpha(image, opacity):
    if opacity >= 0.999:
        return image
    result = image.copy()
    result.putalpha(result.getchannel("A").point(lambda value: int(value * opacity)))
    return result


def paste_rgba(canvas, image, left, top):
    """alpha_composite que acepta posiciones negativas o fuera del lienzo (recorta lo que no entra). Si el render
    está registrando el layout, avisa dónde quedó la tinta (sin recortar)."""
    left, top = int(round(left)), int(round(top))
    note_paste(canvas, image, left, top)
    crop_left, crop_top = max(0, -left), max(0, -top)
    right = min(image.width, canvas.width - left)
    bottom = min(image.height, canvas.height - top)
    if right <= crop_left or bottom <= crop_top:
        return
    if crop_left or crop_top or right < image.width or bottom < image.height:
        image = image.crop((crop_left, crop_top, right, bottom))
    canvas.alpha_composite(image, (left + crop_left, top + crop_top))
