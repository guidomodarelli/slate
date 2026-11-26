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


def _foreground(analysis_frame):
    rgb = analysis_frame.astype(np.float32) / 255
    value = rgb.max(axis=2)
    saturation = (value - rgb.min(axis=2)) / np.maximum(value, 1e-4)
    foreground = ((saturation > SATURATION_THRESHOLD) | (value < DARK_THRESHOLD)
                  | ((saturation > MIXED_SATURATION_THRESHOLD) & (value < MIXED_DARK_THRESHOLD)))
    cleaned = Image.fromarray(foreground.astype(np.uint8) * 255).filter(ImageFilter.MedianFilter(5))
    return np.asarray(cleaned) > 127


def _smooth_edge(first_rows):
    half = EDGE_SMOOTHING_COLUMNS // 2
    padded = np.pad(first_rows, half, mode="edge")
    return np.median(sliding_window_view(padded, EDGE_SMOOTHING_COLUMNS), axis=1)


def person_mask(analysis_frame, eye_center_source):
    """Máscara L del tamaño del crudo (blanco = persona) a partir del cuadro de análisis (media resolución)."""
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
    image = Image.fromarray(mask.astype(np.uint8) * 255).filter(ImageFilter.GaussianBlur(EDGE_FEATHER_PX))
    return image.resize(CANVAS_SIZE, Image.Resampling.BILINEAR)
