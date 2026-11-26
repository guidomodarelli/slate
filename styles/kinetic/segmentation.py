"""Máscara de la persona para poner texto «detrás de la cabeza».

Funciona con fondos de pared lisa y poco saturada (gris, blanco): la piel, el pelo y la ropa se separan por
saturación y oscuridad. Dentro de la zona de la cabeza se rellena todo lo que está debajo del borde del pelo, así
los ojos y los dientes (que son claros y poco saturados) no se confunden con la pared.
"""
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from PIL import Image, ImageFilter

from constants import CANVAS_SIZE

SATURATION_THRESHOLD = 0.17
DARK_THRESHOLD = 0.36
MIXED_SATURATION_THRESHOLD = 0.12
MIXED_DARK_THRESHOLD = 0.46
HEAD_HALF_WIDTH_SOURCE_PX = 250
HEAD_SEARCH_ABOVE_EYES_SOURCE_PX = 520
SHOULDERS_BELOW_EYES_SOURCE_PX = 380
EDGE_SMOOTHING_COLUMNS = 9
EDGE_FEATHER_PX = 1.4
PERCENT = 100
# Franjas de pared que se miran para avisar si la máscara no va a andar
WALL_STRIP_WIDTH_SHARE = 0.08
WALL_STRIP_HEIGHT_SHARE = 0.5
MAX_CHANNEL = 255


def _foreground(analysis_frame):
    """Persona = saturado, oscuro, o un poco de cada. En enteros sobre uint8 (la misma máscara que en float, más
    rápido): saturación > umbral es (máx − mín) > umbral × máx."""
    value = analysis_frame.max(axis=2).astype(np.int32)
    spread = value - analysis_frame.min(axis=2).astype(np.int32)
    saturated = spread * PERCENT > round(SATURATION_THRESHOLD * PERCENT) * value
    dark = value * PERCENT < round(DARK_THRESHOLD * PERCENT) * MAX_CHANNEL
    mixed = ((spread * PERCENT > round(MIXED_SATURATION_THRESHOLD * PERCENT) * value)
             & (value * PERCENT < round(MIXED_DARK_THRESHOLD * PERCENT) * MAX_CHANNEL))
    cleaned = Image.fromarray((saturated | dark | mixed).astype(np.uint8) * MAX_CHANNEL).filter(ImageFilter.MedianFilter(5))
    return np.asarray(cleaned) > 127


def wall_foreground_share(analysis_frame):
    """Qué parte de la pared (franjas de los costados, en la mitad de arriba del cuadro) se confunde con la persona.
    Con una pared gris o blanca es casi nada; con una pared de color, la máscara se come el fondo y el texto «detrás
    de la cabeza» no se ve (con la pared de EXEN6302 pintada de beige, el 27 % de la pared pasaba a ser persona)."""
    foreground = _foreground(analysis_frame)
    height, width = foreground.shape
    strip, rows = max(1, int(width * WALL_STRIP_WIDTH_SHARE)), max(1, int(height * WALL_STRIP_HEIGHT_SHARE))
    return float(np.concatenate([foreground[:rows, :strip].ravel(), foreground[:rows, -strip:].ravel()]).mean())


def _smooth_edge(first_rows):
    half = EDGE_SMOOTHING_COLUMNS // 2
    padded = np.pad(first_rows, half, mode="edge")
    return np.median(sliding_window_view(padded, EDGE_SMOOTHING_COLUMNS), axis=1)


def person_mask(analysis_frame, eye_center_source):
    """Máscara L (blanco = persona) del tamaño del cuadro de análisis (media resolución del crudo): se encuadra
    con framing.apply_framing(..., source_scale=ancho de la máscara / 1080), sin agrandarla antes."""
    foreground = _foreground(analysis_frame)
    height, width = foreground.shape
    scale = width / CANVAS_SIZE[0]
    eye_x, eye_y = eye_center_source[0] * scale, eye_center_source[1] * scale
    head_left = int(np.clip(eye_x - HEAD_HALF_WIDTH_SOURCE_PX * scale, 0, width))
    head_right = int(np.clip(eye_x + HEAD_HALF_WIDTH_SOURCE_PX * scale, 0, width))
    search_top = int(np.clip(eye_y - HEAD_SEARCH_ABOVE_EYES_SOURCE_PX * scale, 0, height))
    shoulders_row = int(np.clip(eye_y + SHOULDERS_BELOW_EYES_SOURCE_PX * scale, 0, height))
    mask = np.zeros_like(foreground)
    mask[shoulders_row:] = foreground[shoulders_row:]
    if head_right > head_left and shoulders_row > search_top:
        columns = foreground[search_top:shoulders_row, head_left:head_right]
        has_foreground = columns.any(axis=0)
        first_rows = np.where(has_foreground, columns.argmax(axis=0), columns.shape[0]).astype(np.float32)
        first_rows = _smooth_edge(first_rows)
        rows = np.arange(columns.shape[0], dtype=np.float32)[:, None]
        mask[search_top:shoulders_row, head_left:head_right] |= rows >= first_rows[None, :]
    return Image.fromarray(mask.astype(np.uint8) * 255).filter(ImageFilter.GaussianBlur(EDGE_FEATHER_PX))
