"""Escena «sistema»: el robotito (la IA) en el centro y, de a uno, los objetos pixel que le dan lo que necesita,
conectados con cables amarillos (el arnés), sobre un fondo oscuro con una grilla de puntos. Para cuando se dice de
qué está hecho algo («un sistema donde la IA tenga contexto, fuentes, instrucciones y control»).

Los nombres de cada parte van como textos del plan (WordBlock) debajo de cada objeto: así entran con la voz y el
verificador los revisa como a cualquier texto. La escena no muestra a la persona.

El robotito y cada objeto van al layout como gráficos (layout_parts): el verificador avisa si Instagram los tapa y el
render lo avisa antes de dibujar (safe_layout.warn_about_scenes). En TUSM1096 v1 la diana (x 820, y 1050, con
pixel_size=8) quedaba debajo de la columna de íconos y el verificador daba todo bien porque no la veía. Los cables no
van: son líneas finas que terminan en el robotito y en cada objeto (que sí se controlan), y la caja de una línea en
diagonal es casi toda vacía (avisaría de más).
"""
import math
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw

from constants import ANALYSIS_BACKGROUND_BOTTOM, ANALYSIS_BACKGROUND_TOP, CANVAS_HEIGHT, CANVAS_SIZE, CANVAS_WIDTH
from graphics import vignette_mask
from layout_record import placed_ink_box
from motion import clamp01, ease_out_back, paste_rgba
from pixel_assets import PIXEL_INK, PIXEL_YELLOW, pixel_layer, upscale_layer
from pixel_props import make_prop
from pixel_robot import DEFAULT_LOOK, PIXEL_LOOKS, pixel_size_for, render_pixel_robot
from robot import RobotPose
from scenes import Scene, ScenePart, visible_parts

CABLE_SECONDS = 0.28            # lo que tarda el cable en llegar del robotito al objeto
NODE_POP_SECONDS = 0.25
NODE_ARRIVAL_SHARE = 0.7        # el objeto aparece cuando el cable hizo el 70 % del camino
ROBOT_POP_SECONDS = 0.3
ROBOT_BOB_PX = 10
ROBOT_BOB_PERIOD_SECONDS = 1.1
GRID_STEP_CELLS = 6
GRID_DOT = (52, 60, 86)
VIGNETTE_STRENGTH = 0.45
SCENE_NAME = "sistema"
ROBOT_PART_LABEL = f"robotito de la escena «{SCENE_NAME}»"
NODE_PART_LABEL = "objeto pixel «{prop}» de la escena «" + SCENE_NAME + "»"


@dataclass(frozen=True)
class SystemNode:
    """Una parte del sistema: qué objeto (clave de pixel_props.PROPS), dónde (centro en el cuadro) y cuándo se
    conecta (empieza a salir el cable; el objeto aparece cuando llega)."""
    time: float
    prop: str
    center: tuple


def _line_cells(start, end):
    """Celdas de una línea recta entre dos celdas, en orden desde start."""
    steps = max(abs(end[0] - start[0]), abs(end[1] - start[1])) + 1
    xs = np.rint(np.linspace(start[0], end[0], steps)).astype(int)
    ys = np.rint(np.linspace(start[1], end[1], steps)).astype(int)
    return list(zip(xs, ys))


class SystemScene(Scene):
    """El robotito al centro y los objetos de nodes conectados por cables, de a uno en su momento."""

    def __init__(self, start, end, robot_center, nodes, robot_height=300, pixel_size=5, outfit="traje"):
        super().__init__(start, end)
        if not nodes:
            raise ValueError("SystemScene: hace falta al menos una parte (nodes)")
        for node in nodes:
            make_prop(node.prop, 1)   # falla enseguida, diciendo cuáles hay, si el objeto no existe
        self.robot_center, self.nodes = robot_center, sorted(nodes, key=lambda node: node.time)
        self.robot_height, self.pixel_size, self.outfit = int(robot_height), int(pixel_size), outfit
        self.background = self._background()

    def _background(self):
        rows = np.linspace(0, 1, CANVAS_HEIGHT, dtype=np.float32)[:, None, None]
        top, bottom = (np.array(color, np.float32) for color in (ANALYSIS_BACKGROUND_TOP, ANALYSIS_BACKGROUND_BOTTOM))
        pixels = np.repeat((top + (bottom - top) * rows).astype(np.uint8), CANVAS_WIDTH, axis=1)
        step = GRID_STEP_CELLS * self.pixel_size
        pixels[step // 2::step, step // 2::step] = GRID_DOT
        for offset in range(1, self.pixel_size):   # cada punto de la grilla es un píxel del dibujo entero
            pixels[step // 2 + offset::step, step // 2::step] = GRID_DOT
            pixels[step // 2::step, step // 2 + offset::step] = GRID_DOT
            pixels[step // 2 + offset::step, step // 2 + offset::step] = GRID_DOT
        return Image.fromarray(pixels)

    def _cell(self, point):
        return int(point[0] // self.pixel_size), int(point[1] // self.pixel_size)

    def _cables(self, canvas, time):
        layer = pixel_layer(CANVAS_SIZE, self.pixel_size)
        draw = ImageDraw.Draw(layer)
        drawn = []
        for node in self.nodes:
            progress = clamp01((time - node.time) / CABLE_SECONDS)
            if progress <= 0:
                continue
            cells = _line_cells(self._cell(self.robot_center), self._cell(node.center))
            drawn.append(cells[:max(1, math.ceil(len(cells) * progress))])
        for cells in drawn:   # primero el contorno de todos, después el amarillo: los cables se ven enteros
            for x, y in cells:
                draw.rectangle((x - 1, y - 1, x + 1, y + 1), fill=PIXEL_INK)
        for cells in drawn:
            for x, y in cells:
                draw.point((x, y), fill=PIXEL_YELLOW)
        canvas.alpha_composite(upscale_layer(layer, self.pixel_size, CANVAS_SIZE))

    def _robot_sprite(self, time):
        """(imagen, izquierda, arriba) del robotito en ese momento (aparece con rebote y flota), o None antes."""
        appear = ease_out_back(clamp01((time - self.start) / ROBOT_POP_SECONDS))
        canvas_height = PIXEL_LOOKS[DEFAULT_LOOK].canvas[1]
        height = round(self.robot_height * appear / canvas_height) * canvas_height
        if height <= 0:
            return None
        connected = all(time >= node.time + CABLE_SECONDS for node in self.nodes)
        robot = render_pixel_robot(RobotPose(happy_eyes=connected), height, DEFAULT_LOOK, self.outfit)
        pixel = pixel_size_for(DEFAULT_LOOK, height)
        bob = round(ROBOT_BOB_PX * math.sin(2 * math.pi * (time - self.start) / ROBOT_BOB_PERIOD_SECONDS) / pixel) * pixel
        return robot, self.robot_center[0] - robot.width / 2, self.robot_center[1] - robot.height / 2 + bob

    def _node_sprite(self, node, time):
        """(imagen, izquierda, arriba) de un objeto en ese momento (aparece cuando le llega el cable), o None antes."""
        arrived = node.time + CABLE_SECONDS * NODE_ARRIVAL_SHARE
        appear = ease_out_back(clamp01((time - arrived) / NODE_POP_SECONDS))
        size = round(self.pixel_size * appear)
        if size <= 0:
            return None
        image = make_prop(node.prop, size)
        return image, node.center[0] - image.width / 2, node.center[1] - image.height / 2

    def _robot(self, canvas, time):
        sprite = self._robot_sprite(time)
        if sprite is not None:
            paste_rgba(canvas, *sprite)

    def _nodes(self, canvas, time):
        for node in self.nodes:
            sprite = self._node_sprite(node, time)
            if sprite is not None:
                paste_rgba(canvas, *sprite)

    def layout_parts(self, time):
        """El robotito y cada objeto que ya apareció, con la caja de tinta con que se pegan en el cuadro."""
        parts = []
        robot = self._robot_sprite(time)
        if robot is not None:
            parts.append(ScenePart(self._part_id("robot"), ROBOT_PART_LABEL, placed_ink_box(*robot)))
        for node_index, node in enumerate(self.nodes, 1):
            sprite = self._node_sprite(node, time)
            if sprite is not None:
                parts.append(ScenePart(self._part_id(f"node-{node_index}"), NODE_PART_LABEL.format(prop=node.prop),
                                       placed_ink_box(*sprite)))
        return visible_parts(parts)

    def render(self, context):
        time = context.time
        canvas = self.background.convert("RGBA")
        self._cables(canvas, time)
        self._robot(canvas, time)
        self._nodes(canvas, time)
        frame = np.asarray(canvas.convert("RGB")).astype(np.float32) * vignette_mask(VIGNETTE_STRENGTH)
        return Image.fromarray(frame.astype(np.uint8))
