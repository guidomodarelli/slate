"""Curvas de animación, resortes, desenfoques de movimiento y pegado seguro de imágenes RGBA."""
import math

import numpy as np
from PIL import Image, ImageFilter

from layout_record import note_paste

MIN_DIRECTIONAL_BLUR_PX = 1.5
MIN_GAUSSIAN_BLUR_PX = 0.4
ALPHA_EPSILON = 1e-4

# Resortes (M23): un movimiento con peso, que llega a su objetivo, se pasa un poco y vuelve. Cada resorte se define por
# cuánto tarda en asentarse: a los settle_seconds el vaivén ya es menor que SPRING_SETTLE_FRACTION del salto (×1,25 a
# ×1,5 por la amortiguación). Cuánto se pasa lo decide la amortiguación (1 = sin pasarse): con 0,6 se pasa un 9 %, con
# 0,75 un 3 %. Guido pidió un sobreimpulso leve como máximo, nada de rebotes exagerados (28/11/2026).
SPRING_SETTLE_FRACTION = 0.02
POP_DAMPING_RATIO = 0.6       # al aparecer: crece, se pasa un píxel del dibujo y vuelve (antes, ease_out_back: un 8 %)
PATH_DAMPING_RATIO = 0.75     # al recorrer un camino: llega y se pasa apenas (un 3 % del tramo)
SPRING_STEP_SECONDS = 0.02    # un tramo más corto que esto (medio cuadro a 25 cps) es un salto, no un resorte
# En un recorrido, el resorte de cada tramo se asienta a los 3/4 del tramo: cruza el punto de llegada a la mitad, se
# pasa apenas y para el segundo de llegada ya está ahí (a menos del 1 % del tramo), como dice el plan
PATH_SETTLE_SHARE = 0.75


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


def spring(elapsed, settle_seconds, damping_ratio=PATH_DAMPING_RATIO):
    """Resorte amortiguado de 0 a 1, en forma cerrada: pura función del tiempo (no simula los cuadros anteriores, así
    un cuadro suelto o un proceso que dibuja cuadros salteados da lo mismo que el render entero).

    elapsed: segundos desde que arrancó (antes, 0). Arranca quieto, cruza el 1, se pasa un poco (según damping_ratio,
    entre 0 y 1) y vuelve; a los settle_seconds el vaivén ya es menor que SPRING_SETTLE_FRACTION. Es
    1 - exp(-z·w·t)·(cos(wd·t) + (z·w/wd)·sin(wd·t)), con z la amortiguación, w la frecuencia propia y wd = w·√(1-z²)."""
    if not 0 < damping_ratio < 1:
        raise ValueError(f"motion.spring: la amortiguación tiene que estar entre 0 y 1 (sin incluirlos), no {damping_ratio}")
    if elapsed <= 0:
        return 0.0
    if settle_seconds <= 0:
        return 1.0
    natural = math.log(1 / SPRING_SETTLE_FRACTION) / (damping_ratio * settle_seconds)
    decay = damping_ratio * natural
    damped = natural * math.sqrt(1 - damping_ratio ** 2)
    return 1 - math.exp(-decay * elapsed) * (math.cos(damped * elapsed) + decay / damped * math.sin(damped * elapsed))


def spring_path(time, keyframes, damping_ratio=PATH_DAMPING_RATIO):
    """Dónde está en ese momento algo que va por varios puntos, con un resorte por cada cambio de objetivo.

    keyframes: ((segundo, valor), …) en orden de tiempo; valor es un número o una tupla (x, y). Es la suma de un resorte
    por tramo: el de cada tramo arranca en el segundo de su punto de partida, con la diferencia entre su punto de
    llegada y el de partida, y se asienta para el segundo de llegada (a los PATH_SETTLE_SHARE del tramo, así a esa
    altura ya volvió de pasarse). Sigue siendo una función pura del tiempo (Guido,
    28/11/2026): cambiar de objetivo en el medio no simula nada cuadro a cuadro. Antes del primer punto está en el
    primero; dos puntos iguales seguidos lo dejan quieto, y un tramo de menos de SPRING_STEP_SECONDS es un salto (un
    corte de cámara)."""
    if not keyframes:
        raise ValueError("motion.spring_path: hace falta al menos un punto ((segundo, valor), …)")
    first_value = keyframes[0][1]
    is_point = isinstance(first_value, (tuple, list))
    position = [float(component) for component in first_value] if is_point else [float(first_value)]
    for (start, origin), (end, target) in zip(keyframes, keyframes[1:]):
        if time <= start:
            break
        if end - start < SPRING_STEP_SECONDS:
            weight = 1.0 if time >= end else 0.0
        else:
            weight = spring(time - start, (end - start) * PATH_SETTLE_SHARE, damping_ratio)
        origins = origin if is_point else (origin,)
        targets = target if is_point else (target,)
        for index, (from_value, to_value) in enumerate(zip(origins, targets)):
            position[index] += weight * (to_value - from_value)
    return tuple(position) if is_point else position[0]


def spring_pop(elapsed, settle_seconds):
    """La escala de algo que aparece: de 0 a 1 con el resorte de POP_DAMPING_RATIO (se pasa un 9 % y vuelve)."""
    return spring(elapsed, settle_seconds, POP_DAMPING_RATIO)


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
