"""Transformación pixel (M26): un dibujo pixel que pasa a ser otro en vez de desaparecer y que aparezca el siguiente.

Viene de la idea de «una sola forma que nunca se corta», llevada al pixel art de Guido (28/11/2026: «Sí, sumala y
también agrega la idea nueva»): el informe se llena de tildes, la carpeta se vuelve el robotito, el chat se vuelve
engranajes. Las dos figuras se ponen en una misma grilla de celdas (una celda = un píxel del dibujo) y cada celda pasa
del dibujo de partida al de llegada en su turno: un barrido en diagonal, de arriba a la izquierda hacia abajo a la
derecha, con el borde tramado (una matriz de Bayer de 4×4, como los fundidos de los juegos viejos). Nunca se suaviza
ni se mezclan colores: en cada cuadro, cada celda es de un dibujo o del otro, y la imagen se agranda de a píxeles
enteros. Al principio es exactamente el dibujo de partida y al final, el de llegada, así no hay saltos.

Lo usan PixelPropSequence (prop_overlays.py, con morph_seconds) y los actores de la escena pixel (pixel_stage.py,
StageActor con changes). Los dibujos son los de pixel_props.PROPS o el robotito (ROBOT).

The verification animation draws a check in two strokes. Other changes still use the grid wipe.
"""
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from PIL import Image

from pixel_detail import DETAIL, display_size
from pixel_props import native_prop, reply_step, verification_step
from pixel_robot import DEFAULT_LOOK, DEFAULT_OUTFIT, grid_to_image, palette_for, pixel_robot_grid, pixel_size_for
from robot import RobotPose

ROBOT = "robot"                 # el dibujo del robotito (los demás son claves de pixel_props.PROPS)
MORPH_SECONDS = 0.45            # lo que tarda en transformarse: 11 cuadros a 25 cps, se ve celda por celda
MORPH_STEPS = 64                # el avance se redondea a 1/64 para reusar las mezclas (a 25 cps sobran)
MORPH_SWEEP_SHARE = 0.7         # el orden de cada celda: 70 % el barrido en diagonal y 30 % el tramado
BAYER_4 = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32) / 16
ANCHORS = ("center", "top", "bottom")
REFERENCE_SWITCH_PROGRESS = 0.5   # hasta acá se ubica como el dibujo de partida; después, como el de llegada


@dataclass(frozen=True)
class Drawing:
    """Un dibujo pixel: una clave de pixel_props.PROPS o ROBOT (con su pose y su vestuario)."""
    kind: str
    pose: object = None
    outfit: str = DEFAULT_OUTFIT


@lru_cache(maxsize=128)
def drawing_cells(drawing):
    """Render the fine-grid drawing with the same outline and hard shadow as the props."""
    if drawing.kind == ROBOT:
        grid = pixel_robot_grid(DEFAULT_LOOK, drawing.pose or RobotPose(), drawing.outfit)
        return grid_to_image(grid, palette_for(DEFAULT_LOOK), DETAIL)
    return native_prop(drawing.kind)


def robot_pixel_size(height_px):
    """El tamaño del píxel del robotito que mide unos height_px de alto (el mismo que usa render_pixel_robot)."""
    return pixel_size_for(DEFAULT_LOOK, height_px)


@lru_cache(maxsize=64)
def switch_order(width, height):
    """En qué momento de la transformación (de 0 a 1) cambia cada celda de una grilla de width × height: el barrido en
    diagonal con el borde tramado. Son rangos parejos (cada paso cambia la misma cantidad de celdas), todos entre 0 y 1
    sin tocarlos: con avance 0 no cambió ninguna y con 1, todas."""
    rows, columns = np.mgrid[0:height, 0:width]
    diagonal = (rows + columns) / max(1, width + height - 2)
    order = MORPH_SWEEP_SHARE * diagonal + (1 - MORPH_SWEEP_SHARE) * BAYER_4[rows % 4, columns % 4]
    ranks = order.ravel().argsort(kind="stable").argsort().reshape(order.shape)
    return (ranks + 0.5) / order.size


def _offset(canvas_size, size, anchor):
    """Dónde va un dibujo de ese tamaño en la grilla común: centrado a lo ancho y, a lo alto, según anchor."""
    left = (canvas_size[0] - size[0]) // (2 * DETAIL) * DETAIL
    top = {"top": 0, "bottom": canvas_size[1] - size[1], "center": (canvas_size[1] - size[1]) // 2}[anchor]
    return left, top // DETAIL * DETAIL


@lru_cache(maxsize=128)
def _mixed_cells(source, target, step, anchor):
    if source.kind == "robot_head" and target.kind == "robot_reply":
        return reply_step(step, MORPH_STEPS), (0, 0), (0, 0)
    if source.kind == "review_page" and target.kind == "report_checked" and step:
        return verification_step(step, MORPH_STEPS), (0, 0), (0, 0)
    source_cells, target_cells = drawing_cells(source), drawing_cells(target)
    size = (max(source_cells.width, target_cells.width), max(source_cells.height, target_cells.height))
    layers = []
    offsets = []
    for cells in (source_cells, target_cells):
        left, top = _offset(size, cells.size, anchor)
        layer = np.zeros((size[1], size[0], 4), np.uint8)
        layer[top:top + cells.height, left:left + cells.width] = np.asarray(cells.convert("RGBA"))
        layers.append(layer)
        offsets.append((left, top))
    switched = switch_order(*size) < step / MORPH_STEPS
    mixed = np.where(switched[..., None], layers[1], layers[0])
    return Image.fromarray(np.ascontiguousarray(mixed), "RGBA"), offsets[0], offsets[1]


@dataclass(frozen=True)
class MorphFrame:
    """Un cuadro de la transformación, ya agrandado: la imagen y dónde queda dentro de ella (en píxeles) el dibujo de
    referencia, el de partida hasta la mitad y el de llegada después. Quien la pega la ubica como si ese dibujo
    estuviera solo, así el primer y el último cuadro quedan exactamente donde estaba y donde va a estar."""
    image: object
    pixel_size: int
    reference: Drawing
    reference_offset: tuple


def morph_frame(source, target, progress, pixel_size, anchor="center"):
    """El cuadro de la transformación de source a target (Drawing) con avance progress (0 a 1), con celdas de
    pixel_size píxeles. Devuelve un MorphFrame, o None si pixel_size no llega a un píxel."""
    if anchor not in ANCHORS:
        raise ValueError(f"pixel_morph: anchor tiene que ser uno de {ANCHORS}, no «{anchor}»")
    pixel_size = int(pixel_size)
    if pixel_size <= 0:
        return None
    step = int(round(min(1.0, max(0.0, progress)) * MORPH_STEPS))
    cells, source_offset, target_offset = _mixed_cells(source, target, step, anchor)
    image = display_size(cells, pixel_size)
    before_half = step / MORPH_STEPS < REFERENCE_SWITCH_PROGRESS
    reference, offset = (source, source_offset) if before_half else (target, target_offset)
    return MorphFrame(image, pixel_size, reference, tuple(value // DETAIL * pixel_size for value in offset))


def reference_size(frame):
    """El tamaño en píxeles que tendría el dibujo de referencia solo, con el tamaño de píxel del cuadro."""
    cells = drawing_cells(frame.reference)
    return tuple(length // DETAIL * frame.pixel_size for length in cells.size)
