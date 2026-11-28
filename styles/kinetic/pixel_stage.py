"""Escena pixel a pantalla completa: objetos pixel y el robotito que entran, se mueven y se van sobre un fondo oscuro con
una grilla de puntos, sin la persona.

Es para explicar una frase con una animación cuando la idea se entiende mejor viendo el objeto que la cara (regla de
Guido del 27/11/2026, en profiles/guido.md: «por cada frase […] animaciones que expliquen lo que yo estoy contando.
Incluso también podría ocupar toda la pantalla»). Cada actor es un objeto de pixel_props.PROPS o el robotito, con un
recorrido: el plan dice dónde está en cada momento y la escena lo mueve entre esos puntos, siempre de a píxeles enteros
del dibujo (crece al aparecer, se achica al irse y avanza por la grilla de su propio píxel), así no se deforma.

Los nombres o rótulos van como textos del plan (WordBlock), como en la escena «sistema»: entran con la voz y el
verificador los revisa. Cada actor va al layout como un gráfico (layout_parts): el verificador avisa si Instagram lo
tapa y el render lo avisa antes de dibujar (safe_layout.warn_about_scenes).
"""
import math
from dataclasses import dataclass

import numpy as np
from PIL import Image

from constants import ANALYSIS_BACKGROUND_BOTTOM, ANALYSIS_BACKGROUND_TOP, CANVAS_HEIGHT, CANVAS_WIDTH
from graphics import vignette_mask
from layout_record import placed_ink_box
from motion import clamp01, ease_in_cubic, ease_in_out_cubic, ease_out_back, lerp, paste_rgba
from pixel_props import make_prop
from pixel_robot import DEFAULT_LOOK, DEFAULT_OUTFIT, PIXEL_LOOKS, pixel_size_for, render_pixel_robot
from robot import RobotPose
from scenes import Scene, ScenePart, visible_parts

ROBOT = "robot"                 # el actor que es el robotito (los demás son claves de pixel_props.PROPS)
POP_SECONDS = 0.25              # lo que tarda un actor en aparecer (crece con rebote) o en irse (se achica)
BOB_PX = 10
BOB_PERIOD_SECONDS = 1.1
GRID_STEP_CELLS = 6
GRID_DOT = (52, 60, 86)
VIGNETTE_STRENGTH = 0.45
DEFAULT_BACKGROUND_PIXEL = 8
SCENE_NAME = "escena pixel"
PART_LABEL = "{actor} de la " + SCENE_NAME


def pixel_grid_background(pixel_size):
    """El fondo de las escenas pixel: degradé oscuro de arriba abajo con una grilla de puntos, cada punto un píxel del
    dibujo entero (pixel_size × pixel_size). Lo comparten esta escena y la escena «sistema»."""
    rows = np.linspace(0, 1, CANVAS_HEIGHT, dtype=np.float32)[:, None, None]
    top, bottom = (np.array(color, np.float32) for color in (ANALYSIS_BACKGROUND_TOP, ANALYSIS_BACKGROUND_BOTTOM))
    pixels = np.repeat((top + (bottom - top) * rows).astype(np.uint8), CANVAS_WIDTH, axis=1)
    step = GRID_STEP_CELLS * pixel_size
    pixels[step // 2::step, step // 2::step] = GRID_DOT
    for offset in range(1, pixel_size):
        pixels[step // 2 + offset::step, step // 2::step] = GRID_DOT
        pixels[step // 2::step, step // 2 + offset::step] = GRID_DOT
        pixels[step // 2 + offset::step, step // 2 + offset::step] = GRID_DOT
    return Image.fromarray(pixels)


@dataclass(frozen=True)
class StageActor:
    """Un objeto pixel o el robotito dentro de una escena pixel.

    kind: una clave de pixel_props.PROPS, o ROBOT. path: ((segundo, (x, y)), …), el centro en el cuadro en cada
    momento del reel; antes de la primera clave está en la primera, después de la última en la última, y entre dos se
    mueve con aceleración y frenado suaves. appear: cuándo aparece; leave: cuándo empieza a irse (None = hasta que
    termina la escena). pixel_size: el tamaño de cada píxel de un objeto. bob: si flota quieto en su lugar. Para el
    robotito: height (alto en píxeles), pose (robot.RobotPose) y outfit (vestuario de pixel_robot)."""
    kind: str
    path: tuple
    appear: float
    leave: float = None
    pixel_size: int = 8
    bob: bool = True
    height: int = 360
    pose: object = None
    outfit: str = DEFAULT_OUTFIT

    def __post_init__(self):
        if not self.path:
            raise ValueError(f"StageActor: «{self.kind}» necesita al menos un punto en path ((segundo, (x, y)), …)")
        times = [time for time, _ in self.path]
        if times != sorted(times):
            raise ValueError(f"StageActor: los puntos del recorrido de «{self.kind}» tienen que ir en orden de tiempo")
        if self.kind != ROBOT:
            make_prop(self.kind, 1)   # falla enseguida, diciendo cuáles hay, si el objeto no existe

    def presence(self, time, scene_end):
        """De 0 a algo más de 1: cuánto se ve (al aparecer rebota un poco; al irse se achica hasta 0)."""
        grow = ease_out_back(clamp01((time - self.appear) / POP_SECONDS)) if time >= self.appear else 0.0
        leave = scene_end if self.leave is None else self.leave
        shrink = 1.0 - ease_in_cubic(clamp01((time - leave) / POP_SECONDS))
        return grow * shrink if time >= self.appear else 0.0

    def center(self, time):
        """Dónde está el centro en ese momento, siguiendo el recorrido."""
        if time <= self.path[0][0]:
            return self.path[0][1]
        for (start, start_point), (end, end_point) in zip(self.path, self.path[1:]):
            if time <= end:
                progress = ease_in_out_cubic(clamp01((time - start) / max(1e-6, end - start)))
                return (lerp(start_point[0], end_point[0], progress), lerp(start_point[1], end_point[1], progress))
        return self.path[-1][1]

    def label(self):
        return "robotito" if self.kind == ROBOT else f"objeto pixel «{self.kind}»"


class PixelStageScene(Scene):
    """Actores pixel (objetos y el robotito) que entran, se mueven y se van a pantalla completa, sin la persona."""

    def __init__(self, start, end, actors, background_pixel_size=DEFAULT_BACKGROUND_PIXEL):
        super().__init__(start, end)
        if not actors:
            raise ValueError("PixelStageScene: hace falta al menos un actor")
        self.actors = list(actors)
        self.background = pixel_grid_background(int(background_pixel_size))

    def _sprite(self, actor, time):
        """(imagen, izquierda, arriba) de un actor en ese momento, o None si no se ve. El tamaño y la posición van de
        a píxeles enteros del dibujo, como el robotito y los objetos de las otras escenas."""
        presence = actor.presence(time, self.end)
        if presence <= 0:
            return None
        if actor.kind == ROBOT:
            canvas_height = PIXEL_LOOKS[DEFAULT_LOOK].canvas[1]
            height = round(actor.height * presence / canvas_height) * canvas_height
            if height <= 0:
                return None
            image = render_pixel_robot(actor.pose or RobotPose(), height, DEFAULT_LOOK, actor.outfit)
            pixel = pixel_size_for(DEFAULT_LOOK, height)
        else:
            pixel = round(actor.pixel_size * presence)
            if pixel <= 0:
                return None
            image = make_prop(actor.kind, pixel)
        center_x, center_y = actor.center(time)
        if actor.bob:
            center_y += BOB_PX * math.sin(2 * math.pi * (time - actor.appear) / BOB_PERIOD_SECONDS)
        left = round((center_x - image.width / 2) / pixel) * pixel
        top = round((center_y - image.height / 2) / pixel) * pixel
        return image, left, top

    def layout_parts(self, time):
        """Cada actor que se ve, con la caja de tinta con que se pega en el cuadro."""
        parts = []
        for index, actor in enumerate(self.actors, 1):
            sprite = self._sprite(actor, time)
            if sprite is not None:
                parts.append(ScenePart(self._part_id(f"actor-{index}"), PART_LABEL.format(actor=actor.label()),
                                       placed_ink_box(*sprite)))
        return visible_parts(parts)

    def render(self, context):
        canvas = self.background.convert("RGBA")
        for actor in self.actors:   # en el orden del plan: el último queda adelante
            sprite = self._sprite(actor, context.time)
            if sprite is not None:
                paste_rgba(canvas, *sprite)
        frame = np.asarray(canvas.convert("RGB")).astype(np.float32) * vignette_mask(VIGNETTE_STRENGTH)
        return Image.fromarray(frame.astype(np.uint8))
