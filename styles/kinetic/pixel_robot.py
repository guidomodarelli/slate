"""Robotito de Guido en pixel art: el mismo personaje (cabeza blanca con visor negro, ojos de luz amarilla,
auriculares rojos con micrófono y mechón oscuro), de traje con corbata, dibujado píxel por píxel.

Hay varias versiones (PIXEL_LOOKS) que cambian la resolución, las proporciones, los colores y las sombras, y
varios vestuarios (PIXEL_OUTFITS): el traje de siempre, el de profesor y los de fechas (Navidad, San Valentín y
Pascua). Las poses vienen de RobotPose (robot.py): brazos, piernitas para correr, hacia dónde mira, ojos, fueguito.
Cada parte lleva su propio contorno oscuro, así los brazos se separan del cuerpo como en los juegos.
"""
import math
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np
from PIL import Image

from pixel_detail import DETAIL, display_size, refine_grid

from robot import RobotPose

TRANSPARENT = 0
OUTLINE = 1
SHELL = 2
SHELL_SHADE = 3
VISOR = 4
VISOR_SHINE = 5
EYE = 6
HEADSET = 7
HEADSET_SHADE = 8
HAIR = 9
JOINT = 10
SUIT = 11
SUIT_SHADE = 12
SHIRT = 13
SHIRT_SHADE = 14
TIE = 15
TIE_SHADE = 16
GOLD = 17
GLOW = 18
SHOE = 19
SHOE_SHADE = 20
FRAME = 21
CAP = 22
HAIR_LIGHT = 23
FLAME_CORE = 24
FLAME = 25
FLAME_EDGE = 26
# Vestuarios de fechas
SANTA_RED = 27
SANTA_RED_SHADE = 28
FUR = 29
FUR_SHADE = 30
SCARF = 31
SCARF_SHADE = 32
HEART = 33
HEART_SHADE = 34
HEART_LIGHT = 35
BUNNY_PINK = 36
EGG = 37
EGG_SHADE = 38

BASE_PALETTE = {
    OUTLINE: (22, 22, 30, 255), SHELL: (246, 248, 252, 255), SHELL_SHADE: (188, 197, 214, 255),
    VISOR: (14, 16, 24, 255), VISOR_SHINE: (72, 78, 100, 255), EYE: (255, 208, 0, 255),
    HEADSET: (214, 40, 54, 255), HEADSET_SHADE: (140, 22, 34, 255), HAIR: (56, 44, 46, 255),
    JOINT: (70, 76, 92, 255), SUIT: (40, 54, 104, 255), SUIT_SHADE: (26, 34, 70, 255),
    SHIRT: (242, 244, 248, 255), SHIRT_SHADE: (198, 204, 216, 255), TIE: (214, 40, 54, 255),
    TIE_SHADE: (140, 22, 34, 255), GOLD: (255, 208, 0, 255), GLOW: (255, 214, 90, 110),
    SHOE: (214, 40, 54, 255), SHOE_SHADE: (140, 22, 34, 255), FRAME: (226, 230, 238, 255), CAP: (30, 32, 42, 255),
    HAIR_LIGHT: (104, 84, 78, 255), FLAME_CORE: (255, 240, 160, 255), FLAME: (255, 184, 0, 255),
    FLAME_EDGE: (238, 104, 20, 220),
    SANTA_RED: (214, 34, 46, 255), SANTA_RED_SHADE: (138, 18, 30, 255), FUR: (250, 250, 252, 255),
    FUR_SHADE: (196, 202, 214, 255), SCARF: (34, 146, 78, 255), SCARF_SHADE: (18, 96, 50, 255),
    HEART: (255, 84, 136, 255), HEART_SHADE: (196, 36, 92, 255), HEART_LIGHT: (255, 196, 216, 255),
    BUNNY_PINK: (252, 168, 192, 255), EGG: (130, 196, 255, 255), EGG_SHADE: (64, 120, 196, 255),
}
SHADES = {SHELL: SHELL_SHADE, SUIT: SUIT_SHADE, HEADSET: HEADSET_SHADE, SHIRT: SHIRT_SHADE, TIE: TIE_SHADE,
          SHOE: SHOE_SHADE, SANTA_RED: SANTA_RED_SHADE, FUR: FUR_SHADE, SCARF: SCARF_SHADE, HEART: HEART_SHADE,
          EGG: EGG_SHADE}
NOT_OUTLINED = (TRANSPARENT, GLOW, FLAME_CORE, FLAME, FLAME_EDGE)
DEFAULT_LOOK = "16bits"
DEFAULT_OUTFIT = "traje"
# Corazones en pixel art (filas de arriba hacia abajo; «#» pinta, «.» queda vacío)
HEART_SHAPE = (".#.#.", "#####", "#####", ".###.", "..#..")
SMALL_HEART_SHAPE = ("#.#", "###", ".#.")
# Gorro de Papá Noel, relativo a la caja de la cabeza: cada fila es (cuánto sube desde el borde de arriba de la
# cabeza, cuánto entra desde la izquierda, cuánto sale a la derecha); la punta cae por el costado derecho.
SANTA_HAT_ROWS = ((3, 1, 1), (4, 3, 2), (5, 6, 3), (6, 10, 4), (7, 15, 4))
SANTA_TIP_COLUMNS = (4, 5)          # columnas de la punta, a la derecha de la cabeza
SANTA_TIP_ROWS = (6, 2)             # desde cuánto sube hasta cuánto sube (la punta cae)
SANTA_POMPOM_OFFSET = (4, -1)       # esquina de arriba a la izquierda del pompón (3×3), desde la cabeza
# Orejas de conejo
BUNNY_EAR_WIDTH = 4
BUNNY_EAR_INSET = 2                 # cuánto entra cada oreja desde el borde de la cabeza
BUNNY_EAR_LEAN_ROWS = 4             # cada cuántas filas la oreja se abre un píxel hacia afuera


@dataclass(frozen=True)
class PixelLook:
    """Una versión del robotito en pixel art. Las cajas son (x0, y0, x1, y1) en píxeles de dibujo, inclusive."""
    title: str
    canvas: tuple
    head: tuple
    head_radius: int
    hair_spikes: tuple
    hair_height: int
    ear_cups: tuple
    visor_inset: tuple
    visor_radius: int
    eye_size: tuple
    eye_gap: int
    eye_radius: int
    neck: tuple
    body: tuple
    body_radius: int
    arm_width: float
    arm_length: float
    legs: bool = False
    leg_width: float = 2
    leg_length: float = 4
    shading: bool = True
    palette: dict = field(default_factory=dict)


PIXEL_LOOKS = {
    "8bits": PixelLook(
        title="8 bits", canvas=(24, 28), head=(5, 5, 18, 14), head_radius=3, hair_spikes=(8, 11, 14), hair_height=2,
        ear_cups=((3, 8, 4, 12), (19, 8, 20, 12)), visor_inset=(2, 2, 2, 2), visor_radius=1, eye_size=(2, 2),
        eye_gap=2, eye_radius=0, neck=(11, 15, 12, 15), body=(7, 16, 16, 23), body_radius=2, arm_width=2,
        arm_length=6, shading=False),
    "16bits": PixelLook(
        title="16 bits con sombras", canvas=(40, 48), head=(10, 7, 29, 22), head_radius=5,
        hair_spikes=(14, 18, 22, 26), hair_height=3, ear_cups=((6, 12, 9, 19), (30, 12, 33, 19)),
        visor_inset=(2, 3, 2, 2), visor_radius=2, eye_size=(3, 4), eye_gap=4, eye_radius=1, neck=(18, 23, 21, 24),
        body=(12, 25, 27, 40), body_radius=4, arm_width=3, arm_length=11, leg_width=3, leg_length=6),
    "cabezon": PixelLook(
        title="cabezón (chibi)", canvas=(36, 40), head=(5, 6, 30, 24), head_radius=7, hair_spikes=(11, 15, 19, 23),
        hair_height=3, ear_cups=((2, 12, 4, 19), (31, 12, 33, 19)), visor_inset=(2, 3, 2, 3), visor_radius=3,
        eye_size=(4, 5), eye_gap=6, eye_radius=1, neck=(16, 25, 19, 25), body=(12, 26, 23, 32), body_radius=3,
        arm_width=2, arm_length=6, legs=True, leg_width=2, leg_length=5, shading=False),
    "negro_amarillo": PixelLook(
        title="16 bits, negro y amarillo", canvas=(40, 50), head=(10, 7, 29, 22), head_radius=5,
        hair_spikes=(14, 18, 22, 26), hair_height=3, ear_cups=((6, 12, 9, 19), (30, 12, 33, 19)),
        visor_inset=(2, 3, 2, 2), visor_radius=2, eye_size=(3, 4), eye_gap=4, eye_radius=1, neck=(18, 23, 21, 24),
        body=(12, 25, 27, 39), body_radius=4, arm_width=3, arm_length=11, legs=True, leg_width=3, leg_length=6,
        palette={SUIT: (54, 56, 66, 255), SUIT_SHADE: (34, 36, 44, 255), TIE: (255, 208, 0, 255),
                 TIE_SHADE: (204, 150, 0, 255)}),
}


# ---------------------------------------------------------------- dibujo en la grilla

def _rounded_rect(grid, box, color, radius=0):
    x0, y0, x1, y1 = box
    height, width = grid.shape
    for y in range(max(0, y0), min(height, y1 + 1)):
        for x in range(max(0, x0), min(width, x1 + 1)):
            dx, dy = min(x - x0, x1 - x), min(y - y0, y1 - y)
            if radius and dx < radius and dy < radius and (radius - dx - 0.5) ** 2 + (radius - dy - 0.5) ** 2 > radius ** 2:
                continue
            grid[y, x] = color


def _set(grid, x, y, color):
    if 0 <= y < grid.shape[0] and 0 <= x < grid.shape[1]:
        grid[y, x] = color


def _limb(grid, start, angle_deg, length, width, segments):
    """Brazo o pierna: un trazo grueso desde start, coloreado por tramos [(hasta_fracción, color), ...]."""
    radians = math.radians(angle_deg)
    steps = max(1, int(length * 3))
    radius = width / 2
    for step in range(steps + 1):
        progress = step / steps
        center_x = start[0] + 0.5 + math.cos(radians) * length * progress
        center_y = start[1] + 0.5 + math.sin(radians) * length * progress
        color = next(color for until, color in segments if progress <= until + 1e-9)
        for y in range(int(math.floor(center_y - radius)) - 1, int(math.ceil(center_y + radius)) + 1):
            for x in range(int(math.floor(center_x - radius)) - 1, int(math.ceil(center_x + radius)) + 1):
                if (x + 0.5 - center_x) ** 2 + (y + 0.5 - center_y) ** 2 <= radius * radius + 0.05:
                    _set(grid, x, y, color)


def _shade(grid):
    """Sombra de abajo y a la derecha: luz que viene de arriba a la izquierda."""
    result = grid.copy()
    height, width = grid.shape
    for y in range(height):
        for x in range(width):
            color = grid[y, x]
            if color not in SHADES:
                continue
            right = grid[y, x + 1] if x + 1 < width else TRANSPARENT
            below = grid[y + 1, x] if y + 1 < height else TRANSPARENT
            if right == TRANSPARENT or below == TRANSPARENT:
                result[y, x] = SHADES[color]
    return result


def outline_grid(grid):
    """Contorno oscuro de un píxel alrededor de la parte (también en diagonal, para que sea parejo)."""
    solid = ~np.isin(grid, NOT_OUTLINED)
    padded = np.pad(solid, 1)
    around = np.zeros_like(solid)
    for offset_y in (-1, 0, 1):
        for offset_x in (-1, 0, 1):
            if offset_x or offset_y:
                around |= padded[1 + offset_y:1 + offset_y + solid.shape[0], 1 + offset_x:1 + offset_x + solid.shape[1]]
    result = grid.copy()
    result[around & ~solid] = OUTLINE
    return result


class _Parts:
    """Junta las partes de atrás hacia adelante; cada una con su contorno (y sus sombras si el look las usa)."""

    def __init__(self, look):
        self.look = look
        self.grid = np.zeros((look.canvas[1], look.canvas[0]), np.uint8)

    def new(self):
        return np.zeros_like(self.grid)

    def add(self, part, outlined=True):
        if self.look.shading:
            part = _shade(part)
        if outlined:
            part = outline_grid(part)
        mask = part != TRANSPARENT
        self.grid[mask] = part[mask]


# ---------------------------------------------------------------- partes del robotito

def _hair(parts, look):
    x0, y0, x1, y1 = look.head
    hair = parts.new()
    base_y = y0 - 1
    for spike_x in look.hair_spikes:
        for row in range(look.hair_height + 2):
            half = max(0, (look.hair_height + 1 - row) // 2)
            for x in range(spike_x - half, spike_x + half + 1):
                _set(hair, x, base_y + 1 - row, HAIR)
        _set(hair, spike_x - 1, base_y - 1, HAIR_LIGHT)
        _set(hair, spike_x, base_y - look.hair_height + 1, HAIR_LIGHT)
    parts.add(hair)


def _head(parts, look, pose, outfit):
    """Pelo, lo que el vestuario pone detrás de la cabeza, auriculares, cabeza con visor y ojos, y la vincha."""
    x0, y0, x1, y1 = look.head
    if outfit.hair:
        _hair(parts, look)
    if outfit.behind_head:
        outfit.behind_head(parts, look)
    cups = parts.new()
    for cup in look.ear_cups:
        _rounded_rect(cups, cup, HEADSET, 1)
    parts.add(cups)
    head = parts.new()
    _rounded_rect(head, look.head, SHELL, look.head_radius)
    left, top, right, bottom = look.visor_inset
    visor_box = (x0 + left, y0 + top, x1 - right, y1 - bottom)
    _rounded_rect(head, visor_box, VISOR, look.visor_radius)
    _set(head, visor_box[0] + 1, visor_box[3] - 1, VISOR_SHINE)
    _set(head, visor_box[0] + 2, visor_box[3] - 1, VISOR_SHINE)
    if outfit.heart_eyes:
        _heart_eyes(head, look, pose, visor_box)
    else:
        _eyes(head, look, pose, visor_box)
    parts.add(head)
    _headband(parts, look)


def _headband(parts, look):
    """Vincha roja de los auriculares: un arco de 2 píxeles que pasa por arriba de la cabeza y baja a las orejas."""
    x0, y0, x1, y1 = look.head
    band = parts.new()
    _rounded_rect(band, (x0 - 2, y0 - 2, x1 + 2, y1 + 2), HEADSET, look.head_radius + 2)
    inner = parts.new()
    _rounded_rect(inner, (x0 - 1, y0 - 1, x1 + 1, y1 + 1), HEADSET, look.head_radius + 1)
    band[inner != TRANSPARENT] = TRANSPARENT
    ear_top = min(cup[1] for cup in look.ear_cups)
    band[ear_top + 1:, :] = TRANSPARENT
    parts.add(band)


def _eyes(head, look, pose, visor_box):
    eye_width, eye_height = look.eye_size
    visor_width = visor_box[2] - visor_box[0] + 1
    shift = int(round(pose.look * max(1, eye_width // 2)))
    left = visor_box[0] + (visor_width - (2 * eye_width + look.eye_gap)) // 2 + shift
    brow_y = visor_box[1] + 1
    eye_top = brow_y + 2
    for eye_left in (left, left + eye_width + look.eye_gap):
        for x in range(eye_left, eye_left + eye_width):
            _set(head, x, brow_y, EYE)
        if pose.happy_eyes:
            for x in range(eye_left, eye_left + eye_width):
                _set(head, x, eye_top + 1, EYE)
            for y in range(eye_top + 2, eye_top + eye_height):
                _set(head, eye_left, y, EYE)
                _set(head, eye_left + eye_width - 1, y, EYE)
        else:
            _rounded_rect(head, (eye_left, eye_top, eye_left + eye_width - 1, eye_top + eye_height - 1), EYE,
                          look.eye_radius)


def _mic(parts, look):
    mic = parts.new()
    cup = look.ear_cups[1]
    path = [(cup[0], cup[3] + 1), (cup[0] - 1, cup[3] + 2), (cup[0] - 2, cup[3] + 2)]
    for x, y in path:
        _set(mic, x, y, JOINT)
    _set(mic, cup[0] - 3, cup[3] + 2, GOLD)
    parts.add(mic, outlined=False)


def _suit(parts, look):
    """Saco con camisa blanca en V, corbata, solapas, botones y un pin dorado."""
    body = parts.new()
    x0, y0, x1, y1 = look.body
    _rounded_rect(body, look.body, SUIT, look.body_radius)
    width = x1 - x0 + 1
    center_left = x0 + (width - 1) // 2
    center_right = x0 + width // 2
    tie_half = 0 if width < 12 else 1
    v_half = max(2, width // 4)
    for row in range(v_half + 1):
        span = v_half - row
        for x in range(center_left - span, center_right + span + 1):
            _set(body, x, y0 + row, SHIRT)
        _set(body, center_left - span - 1, y0 + row, SUIT_SHADE)
        _set(body, center_right + span + 1, y0 + row, SUIT_SHADE)
    tie_length = max(3, int((y1 - y0) * 0.62))
    for row in range(tie_length):
        y = y0 + row
        widen = 1 if row >= tie_length * 0.45 and row < tie_length - 1 else 0
        for x in range(center_left - tie_half - widen, center_right + tie_half + widen + 1):
            _set(body, x, y, TIE)
    _set(body, center_left - tie_half, y0, TIE_SHADE)
    for offset in (2, 4):
        if y0 + tie_length + offset < y1 - 1:
            _set(body, center_right + tie_half + 1, y0 + tie_length + offset - 1, GOLD)
    pin_size = 2 if width >= 14 else 1
    pin_x, pin_y = x0 + 2, y0 + v_half + 1
    _rounded_rect(body, (pin_x, pin_y, pin_x + pin_size - 1, pin_y + pin_size - 1), GOLD)
    parts.add(body)


def _arms(parts, look, pose):
    x0, y0, x1, _ = look.body
    shoulder_y = y0 + 2
    segments = [(0.62, SUIT), (0.74, SHIRT), (1.0, SHELL)]
    for shoulder_x, angle in ((x0, pose.left_arm_deg), (x1, pose.right_arm_deg)):
        arm = parts.new()
        reach = pose.right_arm_reach if shoulder_x == x1 else 1.0
        _limb(arm, (shoulder_x, shoulder_y), angle, look.arm_length * reach, look.arm_width, segments)
        parts.add(arm)


def _legs(parts, look, pose):
    x0, _, x1, y1 = look.body
    width = x1 - x0 + 1
    angles = pose.legs_deg or (90, 90)
    hips = (x0 + width // 2 - 2, x0 + (width - 1) // 2 + 2)
    for hip_x, angle in zip(hips, angles):
        leg = parts.new()
        _limb(leg, (hip_x, y1 - 1), angle, look.leg_length, look.leg_width, [(0.55, SHELL), (1.0, SHOE)])
        radians = math.radians(angle)
        foot_x = hip_x + math.cos(radians) * look.leg_length
        foot_y = y1 - 1 + math.sin(radians) * look.leg_length
        _set(leg, int(round(foot_x)) + int(look.leg_width), int(round(foot_y)), SHOE)
        parts.add(leg)


def _thruster(parts, look, pose):
    """Propulsor abajo del cuerpo con un fueguito que titila (pose.glow: 1 = llama alta, menos = más baja)."""
    x0, _, x1, y1 = look.body
    middle_left, middle_right = (x0 + x1) // 2 - 1, (x0 + x1 + 1) // 2 + 1
    flame = parts.new()
    height = 2 + int(round(2 * pose.glow))
    for row in range(height):
        shrink = row // 2
        for x in range(middle_left + shrink, middle_right - shrink + 1):
            edge = x in (middle_left + shrink, middle_right - shrink)
            color = FLAME_EDGE if row == height - 1 else (FLAME if edge else FLAME_CORE)
            _set(flame, x, y1 + 2 + row, color)
    parts.add(flame, outlined=False)
    nozzle = parts.new()
    _rounded_rect(nozzle, (middle_left, y1, middle_right, y1 + 1), JOINT)
    parts.add(nozzle)


def _teacher(parts, look):
    """Birrete y anteojos plateados (para cuando enseña)."""
    x0, y0, x1, _ = look.head
    left, top, right, bottom = look.visor_inset
    eye_width, eye_height = look.eye_size
    visor_left = x0 + left
    visor_width = (x1 - right) - visor_left + 1
    eyes_left = visor_left + (visor_width - (2 * eye_width + look.eye_gap)) // 2
    glasses = parts.new()
    eye_top = y0 + top + 3
    for eye_left in (eyes_left, eyes_left + eye_width + look.eye_gap):
        box = (eye_left - 1, eye_top - 1, eye_left + eye_width, eye_top + eye_height)
        _rounded_rect(glasses, box, FRAME, 1)
        _rounded_rect(glasses, (box[0] + 1, box[1] + 1, box[2] - 1, box[3] - 1), TRANSPARENT)
    for x in range(eyes_left + eye_width + 1, eyes_left + eye_width + look.eye_gap - 1):
        _set(glasses, x, eye_top, FRAME)
    parts.add(glasses, outlined=False)
    cap = parts.new()
    middle = (x0 + x1) // 2
    half = (x1 - x0) // 2 + 2
    for row in range(3):
        for x in range(middle - half + row * 2, middle + half - row * 2 + 1):
            _set(cap, x, y0 - 3 + row, CAP)
    _rounded_rect(cap, (middle - half // 2, y0 - 1, middle + half // 2, y0 + 1), CAP)
    for row in range(4):
        _set(cap, middle + half - 1, y0 - 2 + row, GOLD)
    _set(cap, middle, y0 - 2, GOLD)
    parts.add(cap)


# ---------------------------------------------------------------- vestuarios de fechas

def _stamp(grid, shape, left, top, color, light=None):
    """Pinta una figura de texto («#» pinta) con la esquina de arriba a la izquierda en (left, top). light: el
    brillo, en el primer píxel pintado de la segunda fila."""
    for row, line in enumerate(shape):
        for column, cell in enumerate(line):
            if cell == "#":
                _set(grid, left + column, top + row, color)
    if light is not None and len(shape) > 1:
        _set(grid, left + shape[1].index("#"), top + 1, light)


def _santa_hat(parts, look):
    """Gorro de Papá Noel: ala de piel blanca sobre la frente, gorro rojo que se va angostando hacia la derecha,
    punta que cae al costado y pompón blanco."""
    x0, y0, x1, _ = look.head
    hat = parts.new()
    for rise, left_offset, right_offset in SANTA_HAT_ROWS:
        for x in range(x0 + left_offset, x1 + right_offset + 1):
            _set(hat, x, y0 - rise, SANTA_RED)
    tip_x0, tip_x1 = x1 + SANTA_TIP_COLUMNS[0], x1 + SANTA_TIP_COLUMNS[1]
    for y in range(y0 - SANTA_TIP_ROWS[0], y0 - SANTA_TIP_ROWS[1] + 1):
        for x in range(tip_x0, tip_x1 + 1):
            _set(hat, x, y, SANTA_RED)
    parts.add(hat)
    fur = parts.new()
    _rounded_rect(fur, (x0 - 1, y0 - 2, x1 + 1, y0), FUR, 1)
    pompom_left, pompom_top = x1 + SANTA_POMPOM_OFFSET[0], y0 + SANTA_POMPOM_OFFSET[1]
    _rounded_rect(fur, (pompom_left, pompom_top, pompom_left + 2, pompom_top + 2), FUR, 1)
    parts.add(fur)


def _christmas_scarf(parts, look):
    """Bufanda verde con rayas blancas alrededor del cuello, con una punta que cae sobre el saco."""
    neck_x0, neck_y0, neck_x1, _ = look.neck
    body_x0, body_y0, body_x1, body_y1 = look.body
    scarf = parts.new()
    band = (body_x0 + 2, neck_y0, body_x1 - 2, body_y0)
    _rounded_rect(scarf, band, SCARF, 1)
    tail_left = neck_x1 + 1
    tail = (tail_left, body_y0 + 1, tail_left + 2, body_y0 + (body_y1 - body_y0) // 2)
    _rounded_rect(scarf, tail, SCARF, 0)
    for x in range(band[0] + 1, band[2], 3):
        for y in range(band[1], band[3] + 1):
            _set(scarf, x, y, FUR)
    for y in range(tail[1] + 1, tail[3], 3):
        for x in range(tail[0], tail[2] + 1):
            _set(scarf, x, y, FUR)
    parts.add(scarf)


def _christmas(parts, look):
    _santa_hat(parts, look)


def _heart_eyes(head, look, pose, visor_box):
    """Ojos de corazón rosas (San Valentín), con un brillo claro; siguen la mirada como los ojos de siempre."""
    eye_width = len(HEART_SHAPE[0])
    visor_width = visor_box[2] - visor_box[0] + 1
    gap = max(1, look.eye_gap // 2)
    shift = int(round(pose.look * max(1, look.eye_size[0] // 2)))
    left = visor_box[0] + (visor_width - (2 * eye_width + gap)) // 2 + shift
    top = visor_box[1] + 2
    for eye_left in (left, left + eye_width + gap):
        _stamp(head, HEART_SHAPE, eye_left, top, HEART, HEART_LIGHT)
        _set(head, eye_left + eye_width // 2, top + len(HEART_SHAPE) - 1, HEART_SHADE)


def _floating_hearts(parts, look):
    """Corazoncitos que flotan alrededor de la cabeza."""
    x0, y0, x1, _ = look.head
    hearts = parts.new()
    big_width = len(HEART_SHAPE[0])
    _stamp(hearts, HEART_SHAPE, max(0, x0 - big_width - 4), max(0, y0 - 5), HEART, HEART_LIGHT)
    _stamp(hearts, SMALL_HEART_SHAPE, x1 + 5, max(0, y0 - 6), HEART)
    _stamp(hearts, SMALL_HEART_SHAPE, x1 + 7, y0 + 1, HEART)
    parts.add(hearts)


def _bunny_ears(parts, look):
    """Orejas de conejo blancas con el centro rosa, largas y un poco abiertas, por delante de la vincha (como una
    vincha de orejas puesta arriba de la cabeza)."""
    x0, y0, x1, _ = look.head
    ears = parts.new()
    bottom = y0 + 1
    for base_left, lean in ((x0 + BUNNY_EAR_INSET, -1), (x1 - BUNNY_EAR_INSET - BUNNY_EAR_WIDTH + 1, 1)):
        for y in range(0, bottom + 1):
            # La punta se abre hacia afuera: un píxel cada BUNNY_EAR_LEAN_ROWS filas desde la base
            left = base_left + lean * ((bottom - y) // BUNNY_EAR_LEAN_ROWS)
            round_top = 1 if y == 0 else 0
            for x in range(left + round_top, left + BUNNY_EAR_WIDTH - round_top):
                _set(ears, x, y, SHELL)
            if 1 <= y <= bottom - 2:
                for x in range(left + 1, left + BUNNY_EAR_WIDTH - 1):
                    _set(ears, x, y, BUNNY_PINK)
    parts.add(ears)


def _easter_egg(parts, look):
    """Huevo de Pascua celeste con un zigzag amarillo, al lado de la mano izquierda."""
    body_x0, _, _, body_y1 = look.body
    egg = parts.new()
    width, height = 6, 8
    right = body_x0 - 5
    bottom = min(look.canvas[1] - 2, body_y1 + 2)
    box = (right - width + 1, bottom - height + 1, right, bottom)
    _rounded_rect(egg, box, EGG, 2)
    middle_y = (box[1] + box[3]) // 2
    for index, x in enumerate(range(box[0], box[2] + 1)):
        _set(egg, x, middle_y - (index % 2), GOLD)
    parts.add(egg)


@dataclass(frozen=True)
class PixelOutfit:
    """Lo que cambia en cada vestuario: si se ve el pelo, algo detrás de la cabeza (antes de los auriculares),
    ojos de corazón, algo sobre el cuerpo (antes de los brazos) y algo encima de todo."""
    hair: bool = True
    behind_head: object = None
    heart_eyes: bool = False
    on_body: object = None
    on_top: object = None


PIXEL_OUTFITS = {
    "traje": PixelOutfit(),
    "profesor": PixelOutfit(on_top=_teacher),
    "navidad": PixelOutfit(hair=False, on_body=_christmas_scarf, on_top=_christmas),
    "san_valentin": PixelOutfit(heart_eyes=True, on_top=_floating_hearts),
    "pascuas": PixelOutfit(on_body=_easter_egg, on_top=_bunny_ears),
}


@lru_cache(maxsize=256)
def pixel_robot_grid(look_name, pose=RobotPose(), outfit=DEFAULT_OUTFIT):
    """La grilla de colores (índices de la paleta) del robotito en esa pose y con ese vestuario."""
    if look_name not in PIXEL_LOOKS:
        raise ValueError(f"pixel_robot: versión «{look_name}» desconocida; usá una de {sorted(PIXEL_LOOKS)}")
    if outfit not in PIXEL_OUTFITS:
        raise ValueError(f"pixel_robot: vestuario «{outfit}» desconocido; usá uno de {sorted(PIXEL_OUTFITS)}")
    look = PIXEL_LOOKS[look_name]
    costume = PIXEL_OUTFITS[outfit]
    parts = _Parts(look)
    if look.legs or pose.legs_deg:
        _legs(parts, look, pose)
    else:
        _thruster(parts, look, pose)
    _head(parts, look, pose, costume)
    _mic(parts, look)
    joint = parts.new()
    _rounded_rect(joint, look.neck, JOINT)
    parts.add(joint)
    _suit(parts, look)
    if costume.on_body:
        costume.on_body(parts, look)
    _arms(parts, look, pose)
    if costume.on_top:
        costume.on_top(parts, look)
    return parts.grid


def grid_to_image(grid, palette, pixel_size):
    """Re-ink a pose on the fine grid. Keep the original centers for pointing and contacts."""
    colors = np.zeros((max(palette) + 1, 4), np.uint8)
    for index, color in palette.items():
        colors[index] = color
    fine = refine_grid(grid)
    # Narrow highlights on the headset, visor and cloth follow the pose in every costume.
    above = np.pad(fine, ((1, 0), (0, 0)))[:-1]
    left = np.pad(fine, ((0, 0), (1, 0)))[:, :-1]
    pixels = colors[fine]
    for material, shine in ((HEADSET, (254, 109, 104, 255)), (SHELL, (255, 255, 255, 255)),
                            (SUIT, (77, 96, 150, 255)), (EYE, (255, 249, 174, 255))):
        if palette.get(material) == BASE_PALETTE[material]:
            edge = (fine == material) & ((above == OUTLINE) | (above == VISOR) | (left == OUTLINE))
            pixels[edge] = shine
    return display_size(Image.fromarray(pixels), pixel_size)


@lru_cache(maxsize=2)
def speaker_head(*, looking_at_reply=False):
    """Use exactly the same face, hair, headphones and microphone as the standing mascot."""
    look = PIXEL_LOOKS[DEFAULT_LOOK]
    parts = _Parts(look)
    _head(parts, look, RobotPose(look=1 if looking_at_reply else 0), PIXEL_OUTFITS[DEFAULT_OUTFIT])
    _mic(parts, look)
    head = grid_to_image(parts.grid, palette_for(DEFAULT_LOOK), DETAIL)
    return head.crop(head.getbbox())


def pixel_size_for(look_name, height_px):
    """Tamaño de cada píxel del dibujo para que el robotito mida unos height_px de alto."""
    return max(1, round(height_px / PIXEL_LOOKS[look_name].canvas[1]))


def palette_for(look_name):
    palette = dict(BASE_PALETTE)
    palette.update(PIXEL_LOOKS[look_name].palette)
    return palette


@lru_cache(maxsize=256)
def render_pixel_robot(pose=RobotPose(), height_px=400, look_name=DEFAULT_LOOK, outfit=DEFAULT_OUTFIT):
    """El robotito en pixel art, agrandado sin suavizar (cada píxel un cuadrado) hasta unos height_px de alto."""
    grid = pixel_robot_grid(look_name, pose, outfit)
    return grid_to_image(grid, palette_for(look_name), pixel_size_for(look_name, height_px))


def shoulder_cell(look_name, side):
    """Celda del hombro (izquierdo o derecho de la pantalla) en la grilla del robotito."""
    x0, y0, x1, _ = PIXEL_LOOKS[look_name].body
    return (x0 if side == "left" else x1) + 0.5, y0 + 2.5
