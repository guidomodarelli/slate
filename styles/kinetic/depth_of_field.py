"""Selective focus for clean background plates before compositing any foreground."""

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class Focus:
    """Lens radius is a fraction of frame width. The near plane remains visibly distinct."""

    radius: float
    near_fraction: float
    saturation: float
    contrast: float
    shoulder: float


DEFAULT_FOCUS = Focus(0.022, 0.64, 0.70, 0.80, 0.8)
SETS = {
    "oficina": Focus(0.021, 0.62, 0.69, 0.79, 0.66),
    "salon": Focus(0.025, 0.61, 0.72, 0.77, 0.58),
    "edicion": Focus(0.026, 0.68, 0.65, 0.84, 1.37),
}


def _lens(plate, radius):
    """An antialiased circular aperture gives the defocused lamps a soft edge."""
    extent = max(1, int(np.ceil(radius + 1)))
    y, x = np.ogrid[-extent : extent + 1, -extent : extent + 1]
    kernel = np.clip((radius - np.hypot(x, y)) / max(1.5, radius * 0.36) + 0.5, 0, 1)
    return cv2.filter2D(
        plate, -1, np.float32(kernel / kernel.sum()), borderType=cv2.BORDER_REFLECT
    )


def soften(plate, focus=DEFAULT_FOCUS):
    """Return a graded RGB background, keeping its foreground, lettering and contact shadows separate."""
    if (
        plate.dtype != np.uint8
        or plate.ndim != 3
        or plate.shape[2] != 3
        or min(plate.shape[:2]) < 4
    ):
        raise ValueError(
            "Fondo de estudio. Usá una placa RGB de 8 bits sin objetos superpuestos."
        )
    height, width = plate.shape[:2]
    # Work on a smaller image before compositing any sharp layers. Keep the lens size resolution-independent.
    sample = cv2.resize(
        plate, (max(1, width // 4), max(1, height // 4)), interpolation=cv2.INTER_AREA
    )
    source = sample.astype(np.float32) / 255
    radius = max(0.5, focus.radius * sample.shape[1])
    back = _lens(source, radius)
    desk = _lens(source, radius * focus.near_fraction)
    fraction = np.clip(
        (np.linspace(0, 1, len(source), dtype=np.float32) - 0.57) / 0.26, 0, 1
    )
    weight = (fraction * fraction * (3 - 2 * fraction))[:, None, None]
    combined = back + (desk - back) * weight
    # Roll off practical highlights without crushing the dark surfaces behind B3.
    luma = cv2.cvtColor(combined, cv2.COLOR_RGB2GRAY)[:, :, None]
    color = luma + focus.saturation * (combined - luma)
    color *= focus.contrast / (1 + focus.shoulder * np.maximum(luma - 0.13, 0))
    color += np.float32([0.021, 0.027, 0.040])
    graded = cv2.resize(color, (width, height), interpolation=cv2.INTER_CUBIC)
    return np.clip(np.rint(graded * 255), 0, 255).astype(np.uint8)


# These ratios describe the approved Cycles studio plates, not the content of arbitrary reels.
PHONE_WIDTH = 360
MAX_EDGE_RATIO = 0.46
MAX_HIGHLIGHT_RATIO = 0.72
MIN_CONTRAST_RATIO = 0.30


def _measure(plate):
    """Measure the room at phone scale, before any shadow, text or foreground is added."""
    height, width = plate.shape[:2]
    reduced = cv2.resize(
        plate,
        (PHONE_WIDTH, round(height * PHONE_WIDTH / width)),
        interpolation=cv2.INTER_AREA,
    )
    gray = cv2.cvtColor(reduced, cv2.COLOR_RGB2GRAY).astype(np.float32)
    gradient = cv2.magnitude(
        cv2.Sobel(gray, cv2.CV_32F, 1, 0), cv2.Sobel(gray, cv2.CV_32F, 0, 1)
    )
    return (
        float(np.sqrt(np.mean(gradient**2))),
        float(np.percentile(gray, 99.5)),
        float(gray.std()),
    )


def check_focus(room, source, treated):
    """Reject a lost room, bright lamp or sharp backdrop when a known studio set is used."""
    if room not in SETS or source.shape != treated.shape:
        raise ValueError(
            f"Foco de {room} · Confirmá el ambiente y compará las dos placas al mismo tamaño."
        )
    detail, highlights, contrast = _measure(source)
    final_detail, final_highlights, final_contrast = _measure(treated)
    if min(detail, contrast, highlights) <= 0 or final_contrast < MIN_CONTRAST_RATIO * contrast:
        raise ValueError(
            f"Foco de {room} · Se perdió la escenografía. Recuperá contraste entre las superficies."
        )
    if final_detail > MAX_EDGE_RATIO * detail:
        raise ValueError(
            f"Foco de {room} · Suavizá el detalle del decorado antes de componer la acción."
        )
    if final_highlights > MAX_HIGHLIGHT_RATIO * highlights:
        raise ValueError(
            f"Foco de {room} · Bajá las luces del fondo que compiten con la acción."
        )
    return {
        "detail": final_detail / detail,
        "highlights": final_highlights / highlights,
        "contrast": final_contrast / contrast,
    }
