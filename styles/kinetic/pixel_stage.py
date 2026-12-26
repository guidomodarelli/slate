"""Escena pixel a pantalla completa: objetos pixel y el robotito que entran, se mueven y se van sobre un fondo oscuro con
una grilla de puntos, sin la persona.

Es para explicar una frase con una animación cuando la idea se entiende mejor viendo el objeto que la cara (regla de
Guido del 27/11/2026, en profiles/guido.md: «por cada frase […] animaciones que expliquen lo que yo estoy contando.
Incluso también podría ocupar toda la pantalla»). Cada actor es un objeto de pixel_props.PROPS o el robotito, con un
recorrido: el plan dice dónde está en cada momento y la escena lo mueve entre esos puntos, siempre de a píxeles enteros
del dibujo (crece al aparecer, se achica al irse y avanza por la grilla de su propio píxel), así no se deforma.

Movimiento (M23): aparece con un resorte (se pasa un poco y vuelve) y recorre su camino con un resorte por cada tramo
(motion.spring_path), una función pura del tiempo. Continuidad (M26): un actor puede cambiar de dibujo en su
recorrido (changes) y se transforma celda por celda en el nuevo (pixel_morph.py) en vez de cortar: la carpeta que se
vuelve el robotito, el informe que se llena de tildes.

Los nombres o rótulos van como textos del plan (WordBlock), como en la escena «sistema»: entran con la voz y el
verificador los revisa. Cada actor va al layout como un gráfico (layout_parts): el verificador avisa si Instagram lo
tapa y el render lo avisa antes de dibujar (safe_layout.warn_about_scenes).

The current document animation uses a single check. Speech bubbles follow the dialogue cue.
"""
import math
from dataclasses import dataclass, replace

import numpy as np
from PIL import Image, ImageFilter

from constants import ANALYSIS_BACKGROUND_BOTTOM, ANALYSIS_BACKGROUND_TOP, CANVAS_HEIGHT, CANVAS_WIDTH, FRAMES_PER_SECOND
from graphics import vignette_mask
from layout_record import placed_ink_box
from motion import clamp01, directional_blur, ease_in_cubic, lerp, paste_rgba, spring_path, spring_pop
from pixel_morph import MORPH_SECONDS, ROBOT, Drawing, morph_frame, reference_size, robot_pixel_size
from pixel_props import make_prop
from pixel_robot import DEFAULT_LOOK, DEFAULT_OUTFIT, PIXEL_LOOKS, pixel_size_for, render_pixel_robot
from robot import RobotPose
from scenes import GraphicCutaway, ScenePart, visible_parts

# ROBOT (de pixel_morph) es el actor que es el robotito; los demás son claves de pixel_props.PROPS
POP_SECONDS = 0.25              # lo que tarda un actor en aparecer (crece con un resorte) o en irse (se achica)
BOB_PX = 10
BOB_PERIOD_SECONDS = 1.1
GRID_STEP_CELLS = 6
GRID_DOT = (52, 60, 86)
VIGNETTE_STRENGTH = 0.45
DEFAULT_BACKGROUND_PIXEL = 8
SCENE_NAME = "escena pixel"
PART_LABEL = "{actor} de la " + SCENE_NAME
# Expose half a frame and cap the trail to preserve small silhouettes.
SHUTTER_SECONDS = .5 / FRAMES_PER_SECOND
MIN_TRAIL_PX = 6
MAX_TRAIL_PX = 18
EXPOSURES = 5
GAZE_LEAD_SECONDS = .14
ARM_LIFT_SECONDS = .36
POINT_ANGLE_DEGREES = -12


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
    momento del reel; antes de la primera clave está en la primera y entre dos va con un resorte que arranca en la
    primera y se asienta en la segunda (se pasa apenas y vuelve). appear: cuándo aparece; leave: cuándo empieza a irse
    (None = hasta que termina la escena). pixel_size: el tamaño de cada píxel de un objeto. bob: si flota quieto en su
    lugar. Para el robotito: height (alto en píxeles), pose (robot.RobotPose) y outfit (vestuario de pixel_robot).
    changes: ((segundo, dibujo), …), en orden: desde ese momento el actor es otro dibujo (una clave de PROPS o ROBOT)
    y se transforma celda por celda en morph_seconds (0 = de golpe); el tamaño de su píxel pasa del de un dibujo al
    del otro con un resorte."""
    kind: str
    path: tuple
    appear: float
    leave: float = None
    pixel_size: int = 8
    bob: bool = True
    height: int = 360
    pose: object = None
    outfit: str = DEFAULT_OUTFIT
    changes: tuple = ()
    morph_seconds: float = MORPH_SECONDS
    motion_blur: bool = False
    point_right_at: float = None

    def pose_at(self, time):
        """Lead the pointing hand with the gaze, then settle on the object to the right."""
        pose = self.pose or RobotPose()
        if self.point_right_at is None or time < self.point_right_at:
            return pose
        elapsed = time - self.point_right_at
        lift = spring_pop(max(0, elapsed - GAZE_LEAD_SECONDS), ARM_LIFT_SECONDS)
        return replace(pose, look=1, right_arm_deg=pose.right_arm_deg * (1 - lift) + POINT_ANGLE_DEGREES * lift)

    def __post_init__(self):
        if not self.path:
            raise ValueError(f"StageActor: «{self.kind}» necesita al menos un punto en path ((segundo, (x, y)), …)")
        times = [time for time, _ in self.path]
        if times != sorted(times):
            raise ValueError(f"StageActor: los puntos del recorrido de «{self.kind}» tienen que ir en orden de tiempo")
        for kind in (self.kind, *(kind for _, kind in self.changes)):
            if kind != ROBOT:
                make_prop(kind, 1)   # falla enseguida, diciendo cuáles hay, si el objeto no existe
        change_times = [time for time, _ in self.changes]
        if change_times != sorted(change_times):
            raise ValueError(f"StageActor: los cambios de dibujo de «{self.kind}» tienen que ir en orden de tiempo")
        if self.morph_seconds < 0:
            raise ValueError(f"StageActor: morph_seconds de «{self.kind}» no puede ser negativo ({self.morph_seconds})")

    def presence(self, time, scene_end):
        """De 0 a algo más de 1: cuánto se ve (al aparecer crece con un resorte; al irse se achica hasta 0)."""
        grow = spring_pop(time - self.appear, POP_SECONDS) if time >= self.appear else 0.0
        leave = scene_end if self.leave is None else self.leave
        shrink = 1.0 - ease_in_cubic(clamp01((time - leave) / POP_SECONDS))
        return grow * shrink if time >= self.appear else 0.0

    def center(self, time):
        """Dónde está el centro en ese momento, siguiendo el recorrido: un resorte por tramo (motion.spring_path)."""
        return spring_path(time, self.path)

    def drawing_at(self, time):
        """(dibujo de ahora, el de antes si se está transformando o None, avance de la transformación, desde cuándo)."""
        current, previous, since = self.kind, None, None
        for changed_at, kind in self.changes:
            if changed_at > time:
                break
            current, previous, since = kind, current, changed_at
        if previous is None or self.morph_seconds <= 0 or time - since >= self.morph_seconds or previous == current:
            return current, None, 1.0, since
        return current, previous, (time - since) / self.morph_seconds, since

    def drawing(self, kind, time=0):
        """El dibujo de pixel_morph para una de las formas del actor (el robotito, con su pose y su vestuario)."""
        return Drawing(kind, self.pose_at(time), self.outfit) if kind == ROBOT else Drawing(kind)

    def pixel_size_of(self, kind):
        """El tamaño del píxel de un dibujo del actor: el del robotito sale de su alto; el de un objeto, pixel_size."""
        return robot_pixel_size(self.height) if kind == ROBOT else self.pixel_size

    def label(self):
        names = [_drawing_label(self.kind)] + [_drawing_label(kind) for _, kind in self.changes]
        return " → ".join(dict.fromkeys(names))


def _drawing_label(kind):
    return "robotito" if kind == ROBOT else f"objeto pixel «{kind}»"


def _expose_actor(sprite, actor, time, scene_end):
    """Measure speed before snapping to the grid. Slow bobbing and check marks stay sharp."""
    image, left, top = sprite
    before, after = time - SHUTTER_SECONDS / 2, time + SHUTTER_SECONDS / 2
    start_x, start_y = actor.center(before)
    end_x, end_y = actor.center(after)
    delta_x, delta_y = end_x - start_x, end_y - start_y
    grow = actor.presence(after, scene_end) - actor.presence(before, scene_end)
    scale_delta = grow / actor.presence(time, scene_end)
    travel = math.hypot(delta_x, delta_y) + max(image.size) * abs(scale_delta) / 2
    if travel < MIN_TRAIL_PX:
        return sprite
    limit = min(1., MAX_TRAIL_PX / travel)
    delta_x, delta_y, scale_delta = delta_x * limit, delta_y * limit, scale_delta * limit
    if abs(scale_delta) * max(image.size) < 1:
        layer, shift_x, shift_y = directional_blur(image, delta_x, delta_y)
        return layer, left + shift_x, top + shift_y

    # Average premultiplied samples inside the actor bounds, including its exit margin.
    border = math.ceil(min(travel, MAX_TRAIL_PX) / 2) + 1
    width, height = image.size
    ink = image.convert("RGBa")
    total = np.zeros((height + 2 * border, width + 2 * border, 4), dtype=np.uint16)
    for index in range(EXPOSURES):
        offset = index / (EXPOSURES - 1) - .5
        scale = 1 + offset * scale_delta
        size = (max(1, round(width * scale)), max(1, round(height * scale)))
        sample = ink.resize(size, Image.Resampling.NEAREST)
        x = border + round((width - sample.width) / 2 + offset * delta_x)
        y = border + round((height - sample.height) / 2 + offset * delta_y)
        total[y:y + sample.height, x:x + sample.width] += np.asarray(sample)
    averaged = ((total + EXPOSURES // 2) // EXPOSURES).astype(np.uint8)
    layer = Image.frombytes("RGBa", (total.shape[1], total.shape[0]), averaged.tobytes())
    return layer.convert("RGBA"), left - border, top - border


def defocused_footage(context, exposure=.4):
    """Blur the real graded frame at low resolution, keeping the subject behind the artwork."""
    source = (Image.fromarray(context.analysis) if context.analysis is not None else context.display).convert("RGB")
    small = source.resize((81, 144)).filter(ImageFilter.GaussianBlur(6))
    shade = Image.blend(Image.new("RGB", small.size, (8, 8, 10)), small, exposure)
    return shade.resize((CANVAS_WIDTH, CANVAS_HEIGHT), Image.Resampling.BILINEAR).convert("RGBA")


class PixelStageScene(GraphicCutaway):
    """Actores pixel (objetos y el robotito) que entran, se mueven y se van a pantalla completa, sin la persona."""

    def __init__(self, start, end, actors, background_pixel_size=DEFAULT_BACKGROUND_PIXEL):
        super().__init__(start, end)
        if not actors:
            raise ValueError("PixelStageScene: hace falta al menos un actor")
        self.actors = list(actors)
        self.use_footage = False
        self.background = pixel_grid_background(int(background_pixel_size))

    def _sprite(self, actor, time):
        """Use the same sprite for layout checks and rendering."""
        sprite = self._sharp_sprite(actor, time)
        if sprite is None or not actor.motion_blur:
            return sprite
        return _expose_actor(sprite, actor, time, self.end)

    def _sharp_sprite(self, actor, time):
        """(imagen, izquierda, arriba) de un actor en ese momento, o None si no se ve. El tamaño y la posición van de
        a píxeles enteros del dibujo, como el robotito y los objetos de las otras escenas."""
        presence = actor.presence(time, self.end)
        if presence <= 0:
            return None
        kind, previous, progress, since = actor.drawing_at(time)
        if previous is not None:
            return self._morph_sprite(actor, time, presence, kind, previous, progress, since)
        if kind == ROBOT:
            canvas_height = PIXEL_LOOKS[DEFAULT_LOOK].canvas[1]
            height = round(actor.height * presence / canvas_height) * canvas_height
            if height <= 0:
                return None
            image = render_pixel_robot(actor.pose_at(time), height, DEFAULT_LOOK, actor.outfit)
            pixel = pixel_size_for(DEFAULT_LOOK, height)
        else:
            pixel = round(actor.pixel_size * presence)
            if pixel <= 0:
                return None
            image = make_prop(kind, pixel)
        left, top = self._grid_place(actor, time, image.width, image.height, pixel)
        return image, left, top

    @staticmethod
    def _grid_place(actor, time, width, height, pixel):
        """(izquierda, arriba) de un dibujo de ese tamaño centrado donde va el actor, en la grilla de su píxel."""
        center_x, center_y = actor.center(time)
        if actor.bob:
            center_y += BOB_PX * math.sin(2 * math.pi * (time - actor.appear) / BOB_PERIOD_SECONDS)
        return round((center_x - width / 2) / pixel) * pixel, round((center_y - height / 2) / pixel) * pixel

    def _morph_sprite(self, actor, time, presence, kind, previous, progress, since):
        """El actor mientras se transforma de previous en kind: las celdas cambian en su turno y el tamaño del píxel pasa
        del de un dibujo al del otro con un resorte, siempre en enteros. Se ubica como el dibujo de referencia solo
        (el de partida hasta la mitad, el de llegada después), así empieza y termina exactamente donde estaba."""
        blend = spring_pop(time - since, actor.morph_seconds)
        from_pixel, to_pixel = actor.pixel_size_of(previous), actor.pixel_size_of(kind)
        # el resorte se pasa: al achicarse (del robotito de 8 a un objeto de 1) bajaría de 1 y el actor desaparecería
        # unos cuadros; nunca baja del píxel más chico de los dos dibujos
        drawing_pixel = max(min(from_pixel, to_pixel), lerp(from_pixel, to_pixel, blend))
        pixel = round(drawing_pixel * presence)
        frame = morph_frame(actor.drawing(previous, time), actor.drawing(kind, time), progress, pixel)
        if frame is None:
            return None
        left, top = self._grid_place(actor, time, *reference_size(frame), frame.pixel_size)
        return frame.image, left - frame.reference_offset[0], top - frame.reference_offset[1]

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
        canvas = defocused_footage(context) if self.use_footage else self.background.convert("RGBA")
        for actor in self.actors:   # en el orden del plan: el último queda adelante
            sprite = self._sprite(actor, context.time)
            if sprite is not None:
                paste_rgba(canvas, *sprite)
        frame = np.asarray(canvas.convert("RGB")).astype(np.float32) * vignette_mask(VIGNETTE_STRENGTH)
        return Image.fromarray(frame.astype(np.uint8))
