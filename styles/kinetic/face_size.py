"""Qué tan grande sale la cara en el crudo: la distancia entre los ojos que usan la caja de la cara y los recuadros de los
ojos (M18 en audit/improvements.json, resuelto el 27/11/2026).

Antes la caja de la cara suponía siempre una cara de cerca (EYE_SPAN_SOURCE_PX = 170 px del crudo de un ojo al otro).
En #4 Guido grabó más lejos (~100 px) y la caja salía ~1,7 veces más grande que la cara: el verificador podía avisar
«tapa la cara» con algo que no la tocaba y el motor no tenía con qué saber dónde termina la cara de verdad para correr
los objetos pixel que van al costado (face_avoidance.py).

Cómo se mide (sin OpenCV ni modelos: numpy):
  1. En EYE_SPAN_SAMPLES cuadros repartidos en todo el video, alrededor del punto de los ojos que ya tiene el motor
     (el seguimiento o el <video>.eyes.json), se buscan dos manchas oscuras iguales, una a cada lado del punto y a la
     misma distancia: con un laplaciano de gaussiana (LoG) a la escala de cada distancia candidata
     (BLOB_SIGMA_PER_SPAN), se elige el par cuya mancha más débil responde más fuerte. En las grabaciones de Guido lo
     que más responde es el comienzo de las cejas (la parte más oscura y gruesa, junto a la nariz): en #4 lo encuentra
     en los 15 cuadros de cada gancho (86–92 px) y en el cuerpo da 86–112 px; en TUSM1096, 116–166.
  2. La mediana de los cuadros, por EYEBROW_TO_EYE_SPAN (la distancia entre los ojos es un 15 % más que la del
     comienzo de las cejas: en #4, 86 contra ~99 medidos a mano), es la distancia entre los ojos.
  3. Las caras de cerca quedan como antes: desde CLOSE_FACE_EYE_SPAN_PX la caja usa EYE_SPAN_SOURCE_PX, igual que
     siempre (TUSM1096 mide 145; IMG_4554, 216; EXEN6302, 214); hasta SMALL_FACE_EYE_SPAN_PX usa la medida (#4: los
     ganchos 99 y el cuerpo 113); en el medio se pasa de una a la otra sin saltos (face_eye_span).
Si en menos de MIN_MEASURED_SAMPLES cuadros aparece un par, o las medidas no coinciden entre sí (MAX_SPREAD), se usa la
de siempre: nunca queda una caja más chica por una medida dudosa. El plan puede decir la distancia él mismo
(ReelPlan.eye_span_px) y entonces no se mide nada.
"""
from dataclasses import dataclass

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from constants import EYE_SPAN_SOURCE_PX

# Cuántos cuadros se miden y cuántos tienen que dar un par para confiar en la mediana
EYE_SPAN_SAMPLES = 15
MIN_MEASURED_SAMPLES = 5
# Si la mitad central de las medidas (del cuartil 1 al 3) ocupa más que esta parte de la mediana, no se confía
MAX_SPREAD = 0.35
# Las distancias candidatas entre las dos manchas, en píxeles del crudo (de a SPAN_STEP_PX). Más que el tope es una
# cara de cerca (la caja de siempre); en IMG_4554, con el tope en 250, la mitad de los cuadros daba el pelo de los
# costados (240–250) en vez de las cejas.
MIN_SPAN_PX = 50
MAX_SPAN_PX = 200
SPAN_STEP_PX = 2
# La mancha que se busca mide esto de la distancia entre las dos (sigma de la gaussiana): con 0,05, el comienzo de las
# cejas en #4 (unos 12 px de grueso con 86 de distancia); con 0,07 o 0,09 los resultados de #4 no cambian y los de
# IMG_4554 se dispersan más.
BLOB_SIGMA_PER_SPAN = 0.05
SIGMA_STEP = 0.5
# Hasta dónde se busca cada mancha alrededor de su lugar, en distancias entre las dos: el par se puede correr del
# punto de los ojos a lo ancho (SHIFT), estar más arriba o más abajo (las cejas, ~0,3 arriba del punto en #4) y
# torcido (la cabeza inclinada: en el gancho 1 de #4 un ojo está 13 px más abajo que el otro).
CENTER_SHIFT_SPANS = 0.12
VERTICAL_REACH_SPANS = 0.35
TILT_REACH_SPANS = 0.25
SEARCH_STEP_PX = 2
# El recorte que se analiza alrededor del punto de los ojos, en píxeles del crudo
CROP_HALF_WIDTH_PX = 220
CROP_HALF_HEIGHT_PX = 130
# Una mancha tiene que ser al menos así de oscura contra lo de alrededor (respuesta del LoG normalizada, en niveles de
# gris): en los videos de Guido, el par elegido da de 40 a 58; una pared lisa, menos de 2.
MIN_BLOB_RESPONSE = 8.0
GRAY_WEIGHTS = (0.299, 0.587, 0.114)
# Del comienzo de las cejas al centro de los ojos (medido en #4: 86 px entre las cejas y ~99 entre los ojos)
EYEBROW_TO_EYE_SPAN = 1.15
# Hasta acá la cara es chica y la caja usa la medida; desde CLOSE, la de siempre. Las medidas de los videos de Guido:
# #4, 99 (los ganchos) y 113 (el cuerpo); TUSM1096, 145; IMG_4554 y EXEN6302, más de 200.
SMALL_FACE_EYE_SPAN_PX = 120
CLOSE_FACE_EYE_SPAN_PX = 135


@dataclass(frozen=True)
class EyeSpan:
    """La distancia entre los ojos que usa la caja de la cara (in_use, en píxeles del crudo) y de dónde sale: measured
    es la medida de los cuadros (None si no se pudo medir o no se confía) y samples, la de cada cuadro medido."""
    in_use: float
    measured: float = None
    samples: tuple = ()

    @property
    def is_small(self):
        """¿La caja usa una cara más chica que la de siempre?"""
        return self.in_use < EYE_SPAN_SOURCE_PX


def _gray(frame):
    return np.asarray(frame, np.float64) @ np.array(GRAY_WEIGHTS) if np.ndim(frame) == 3 else np.asarray(frame, np.float64)


def _gaussian_blur(image, sigma):
    """Desenfoque gaussiano separable (bordes repetidos)."""
    radius = max(1, int(3 * sigma))
    kernel = np.exp(-0.5 * (np.arange(-radius, radius + 1) / sigma) ** 2)
    kernel /= kernel.sum()
    padded = np.pad(image, radius, mode="edge")
    rows = sliding_window_view(padded, len(kernel), axis=1) @ kernel
    return sliding_window_view(rows, len(kernel), axis=0) @ kernel


def _dark_blobs(image, sigma):
    """Laplaciano de gaussiana normalizado (σ² ∇²G): positivo y grande en una mancha oscura de ese tamaño."""
    smooth = _gaussian_blur(image, sigma)
    laplacian = np.zeros_like(smooth)
    laplacian[1:-1, 1:-1] = (smooth[:-2, 1:-1] + smooth[2:, 1:-1] + smooth[1:-1, :-2] + smooth[1:-1, 2:]
                             - 4 * smooth[1:-1, 1:-1])
    return sigma ** 2 * laplacian


def _sigma_for(span):
    return round(BLOB_SIGMA_PER_SPAN * span / SIGMA_STEP) * SIGMA_STEP


def measure_eyebrow_span(frame, eye_center):
    """La distancia (píxeles del crudo) entre las dos manchas oscuras iguales que hay a los costados de eye_center
    (el comienzo de las cejas, en las grabaciones de Guido), o None si no hay un par claro. frame es el cuadro del crudo
    (RGB o gris, 1080×1920) y eye_center, el punto entre los ojos (x, y)."""
    gray = _gray(frame)
    center_x, center_y = int(round(eye_center[0])), int(round(eye_center[1]))
    left, right = max(0, center_x - CROP_HALF_WIDTH_PX), min(gray.shape[1], center_x + CROP_HALF_WIDTH_PX + 1)
    top, bottom = max(0, center_y - CROP_HALF_HEIGHT_PX), min(gray.shape[0], center_y + CROP_HALF_HEIGHT_PX + 1)
    if right - left < 2 * MIN_SPAN_PX or bottom - top < MIN_SPAN_PX:
        return None
    crop = gray[top:bottom, left:right]
    origin_x, origin_y = center_x - left, center_y - top
    responses = {}
    best_value, best_span = MIN_BLOB_RESPONSE, None
    for span in range(MIN_SPAN_PX, MAX_SPAN_PX + 1, SPAN_STEP_PX):
        sigma = _sigma_for(span)
        if sigma not in responses:
            responses[sigma] = _dark_blobs(crop, sigma)
        blobs = responses[sigma]
        shift_reach, tilt_reach = int(CENTER_SHIFT_SPANS * span), int(TILT_REACH_SPANS * span)
        lowest_dy, highest_dy = int(-VERTICAL_REACH_SPANS * span), int(VERTICAL_REACH_SPANS * span)
        rows, columns = highest_dy - lowest_dy + 1, 2 * shift_reach + 1
        for tilt in range(-tilt_reach, tilt_reach + 1, SEARCH_STEP_PX):
            # La mancha de la izquierda en (origen + corrimiento − span/2, origen + dy − tilt/2); la otra, a span de
            # distancia y tilt más abajo. Se prueban todos los corrimientos y alturas a la vez.
            left_top, right_top = origin_y + lowest_dy - tilt // 2, origin_y + lowest_dy + tilt - tilt // 2
            left_column = origin_x - shift_reach - span // 2
            right_column = left_column + span
            if (min(left_top, right_top, left_column) < 0 or max(left_top, right_top) + rows > blobs.shape[0]
                    or right_column + columns > blobs.shape[1]):
                continue
            pair = np.minimum(blobs[left_top:left_top + rows, left_column:left_column + columns],
                              blobs[right_top:right_top + rows, right_column:right_column + columns])
            value = float(pair.max())
            if value > best_value:
                best_value, best_span = value, span
    return best_span


def face_eye_span(measured):
    """La distancia entre los ojos que usa la caja de la cara para una medida (píxeles del crudo): la medida si la cara
    es chica, EYE_SPAN_SOURCE_PX (la de siempre) si es de cerca y, en el medio, una mezcla sin saltos."""
    if measured is None or measured >= CLOSE_FACE_EYE_SPAN_PX:
        return float(EYE_SPAN_SOURCE_PX)
    if measured <= SMALL_FACE_EYE_SPAN_PX:
        return float(measured)
    blend = (measured - SMALL_FACE_EYE_SPAN_PX) / (CLOSE_FACE_EYE_SPAN_PX - SMALL_FACE_EYE_SPAN_PX)
    return float(measured + blend * (EYE_SPAN_SOURCE_PX - measured))


def sample_frames(frame_count):
    """Los cuadros que se miden: EYE_SPAN_SAMPLES repartidos en todo el video (sin el primero ni el último)."""
    if frame_count <= 0:
        return []
    return sorted({int(round(share * (frame_count - 1))) for share in np.linspace(0.03, 0.97, EYE_SPAN_SAMPLES)})


def estimate_eye_span(frames_with_eyes):
    """EyeSpan a partir de cuadros del crudo con su punto de los ojos ([(cuadro, (x, y)), …]): la mediana de lo que
    mide cada uno, pasada a distancia entre los ojos, con la caja de siempre si la cara es de cerca o no se puede
    confiar en la medida."""
    samples = []
    for frame, eye_center in frames_with_eyes:
        span = measure_eyebrow_span(frame, eye_center)
        if span is not None:
            samples.append(span * EYEBROW_TO_EYE_SPAN)
    if len(samples) < MIN_MEASURED_SAMPLES:
        return EyeSpan(float(EYE_SPAN_SOURCE_PX), None, tuple(samples))
    median = float(np.median(samples))
    lower, upper = np.percentile(samples, [25, 75])
    if upper - lower > MAX_SPREAD * median:
        return EyeSpan(float(EYE_SPAN_SOURCE_PX), None, tuple(samples))
    return EyeSpan(face_eye_span(median), median, tuple(samples))
