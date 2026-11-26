"""Robotito de Guido: mascota original que flota, con rasgos de Guido para que sea propia y no genérica:
mechón de pelo oscuro arriba (su peinado), auriculares con micrófono rojos (es asesor), remera roja con estampado
(la del video), una «G» amarilla en el pecho, cejas de luz (las suyas son marcadas) y ojos amarillos (el color
de sus textos). Dibujado con formas, sin assets externos.

Se dibuja en poses (brazos, piernitas para correr, hacia dónde mira, ojos, brillo) y se usa para saludar, para
señalar a quien mira o para cruzar corriendo. Los ángulos de brazos y piernas van en grados de pantalla:
0 = derecha, 90 = abajo, -90 = arriba.
"""
import math
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from constants import FONT_HEAVY, YELLOW
from typography import load_font

ROBOT_BASE_SIZE = (400, 560)
ROBOT_SUPERSAMPLING = 3

SHELL_COLORS = ((252, 253, 255), (206, 212, 222), (168, 176, 190))
SHIRT_COLORS = ((214, 62, 74), (150, 28, 40), (112, 20, 32))
HEADSET_RED = (190, 40, 54)
HEADSET_EDGE = (112, 20, 32)
HAIR = (44, 38, 40)
SHIRT_PRINT = (250, 238, 234)
VISOR = (12, 14, 20)
VISOR_SHINE = (255, 255, 255, 42)
JOINT = (60, 66, 78)
BADGE = (28, 30, 38)
EYE_GLOW = YELLOW
HOVER_GLOW = (255, 220, 90)

HEAD_BOX = (100, 78, 300, 238)
HEAD_RADIUS = 58
BODY_BOX = (116, 262, 284, 470)
BODY_RADIUS = 80
VISOR_BOX = (124, 108, 276, 210)
LEFT_SHOULDER = (126, 312)
RIGHT_SHOULDER = (274, 312)
ARM_LENGTH = 96
ARM_WIDTH = 34
SLEEVE_LENGTH = 26
EDGE_WIDTH = 4
BADGE_LETTER = "G"
HIP_POINTS = ((178, 452), (222, 452))
LEG_LENGTH = 74
LEG_WIDTH = 28
LOOK_OFFSET_PX = 14
CAP_COLOR = (30, 32, 42)
CAP_EDGE = (10, 10, 16)
CAP_HIGHLIGHT = (78, 82, 100)
GLASSES_FRAME = (226, 230, 238)
BOW_TIE = (34, 46, 96)
BOW_TIE_KNOT = (58, 74, 140)
TASSEL_SHADE = (214, 168, 0)


@dataclass(frozen=True)
class RobotPose:
    """Pose del robotito. right_arm_reach < 1 acorta el brazo derecho (cuando apunta hacia la cámara); legs_deg
    (dos ángulos) le saca piernitas para correr; look mueve los ojos (-1 izquierda, 1 derecha)."""
    left_arm_deg: float = 112.0
    right_arm_deg: float = 68.0
    happy_eyes: bool = False
    glow: float = 1.0
    right_arm_reach: float = 1.0
    legs_deg: tuple = None
    look: float = 0.0


IDLE = RobotPose()


def _scaled(box, scale):
    return [value * scale for value in box]


def _shell(size, box, scale, radius, colors):
    """Cáscara con degradé vertical (luz arriba), borde y un brillo suave, recortada a una forma redondeada."""
    top_color, bottom_color, edge_color = colors
    x0, y0, x1, y1 = _scaled(box, scale)
    rows = np.linspace(0, 1, int(y1 - y0), dtype=np.float32)[:, None, None]
    top, bottom = (np.array(color, np.float32) for color in (top_color, bottom_color))
    gradient = (top + (bottom - top) * rows ** 1.4).astype(np.uint8)
    fill = Image.fromarray(np.repeat(gradient, int(x1 - x0), axis=1)).convert("RGBA")
    mask = Image.new("L", (int(x1 - x0), int(y1 - y0)), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, x1 - x0 - 1, y1 - y0 - 1], radius=radius * scale, fill=255)
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    layer.paste(fill, (int(x0), int(y0)), mask)
    ImageDraw.Draw(layer).rounded_rectangle([x0, y0, x1, y1], radius=radius * scale, outline=edge_color,
                                            width=EDGE_WIDTH * scale)
    shine = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(shine).ellipse([x0 + (x1 - x0) * 0.14, y0 + (y1 - y0) * 0.07, x0 + (x1 - x0) * 0.46,
                                   y0 + (y1 - y0) * 0.26], fill=(255, 255, 255, 110))
    layer.alpha_composite(shine.filter(ImageFilter.GaussianBlur(6 * scale)))
    return layer


def _capsule(draw, start, end, width, color, scale):
    draw.line([(start[0] * scale, start[1] * scale), (end[0] * scale, end[1] * scale)], fill=color, width=int(width * scale))
    for x, y in (start, end):
        draw.ellipse(_scaled((x - width / 2, y - width / 2, x + width / 2, y + width / 2), scale), fill=color)


def _arm_end(shoulder, angle_deg, reach=1.0):
    radians = math.radians(angle_deg)
    length = ARM_LENGTH * reach
    return shoulder[0] + math.cos(radians) * length, shoulder[1] + math.sin(radians) * length


def _arm(image, shoulder, angle_deg, scale, reach=1.0):
    """Brazo blanco con manga corta roja (la remera). reach < 1: el brazo viene hacia la cámara y se ve corto."""
    radians = math.radians(angle_deg)
    direction = (math.cos(radians), math.sin(radians))
    hand = _arm_end(shoulder, angle_deg, reach)
    sleeve_length = min(SLEEVE_LENGTH, ARM_LENGTH * reach)
    sleeve_end = (shoulder[0] + direction[0] * sleeve_length, shoulder[1] + direction[1] * sleeve_length)
    draw = ImageDraw.Draw(image)
    shell_top, shell_bottom, shell_edge = SHELL_COLORS
    _capsule(draw, shoulder, hand, ARM_WIDTH + 2 * EDGE_WIDTH, shell_edge, scale)
    _capsule(draw, shoulder, hand, ARM_WIDTH, shell_bottom, scale)
    _capsule(draw, shoulder, hand, ARM_WIDTH - 12, shell_top, scale)
    _capsule(draw, shoulder, sleeve_end, ARM_WIDTH + 2 * EDGE_WIDTH + 4, SHIRT_COLORS[2], scale)
    _capsule(draw, shoulder, sleeve_end, ARM_WIDTH + 4, SHIRT_COLORS[0], scale)


def _legs(image, legs_deg, scale):
    """Piernitas blancas como los brazos, con zapatillas rojas que apuntan hacia adelante (a la derecha)."""
    draw = ImageDraw.Draw(image)
    shell_top, shell_bottom, shell_edge = SHELL_COLORS
    for hip, angle in zip(HIP_POINTS, legs_deg):
        radians = math.radians(angle)
        foot = (hip[0] + math.cos(radians) * LEG_LENGTH, hip[1] + math.sin(radians) * LEG_LENGTH)
        _capsule(draw, hip, foot, LEG_WIDTH + 2 * EDGE_WIDTH, shell_edge, scale)
        _capsule(draw, hip, foot, LEG_WIDTH, shell_bottom, scale)
        _capsule(draw, hip, foot, LEG_WIDTH - 10, shell_top, scale)
        shoe = (foot[0] - 16, foot[1] - 9, foot[0] + 30, foot[1] + 15)
        draw.rounded_rectangle(_scaled(shoe, scale), radius=11 * scale, fill=HEADSET_RED, outline=HEADSET_EDGE,
                               width=EDGE_WIDTH * scale)
        draw.line(_scaled_points([(shoe[0] + 6, shoe[3] - 5), (shoe[2] - 4, shoe[3] - 5)], scale), fill=SHIRT_PRINT,
                  width=3 * scale)


def _hair_tuft(draw, scale):
    """Mechón corto y oscuro arriba de la cabeza, como el peinado de Guido."""
    spikes = [(132, 98), (140, 64), (156, 84), (168, 54), (184, 80), (198, 50), (212, 78), (228, 54), (240, 82),
              (256, 62), (266, 98)]
    draw.polygon(_scaled_points(spikes, scale), fill=HAIR)


def _scaled_points(points, scale):
    return [(x * scale, y * scale) for x, y in points]


def _headset(image, scale):
    """Auriculares rojos con micrófono (el robot es asesor)."""
    draw = ImageDraw.Draw(image)
    draw.arc(_scaled((88, 64, 312, 250), scale), 196, 344, fill=HEADSET_EDGE, width=22 * scale)
    draw.arc(_scaled((88, 64, 312, 250), scale), 196, 344, fill=HEADSET_RED, width=14 * scale)
    for box in ((80, 124, 110, 204), (290, 124, 320, 204)):
        draw.rounded_rectangle(_scaled(box, scale), radius=12 * scale, fill=HEADSET_RED, outline=HEADSET_EDGE,
                               width=EDGE_WIDTH * scale)
    draw.line(_scaled_points([(306, 200), (300, 226), (262, 238)], scale), fill=JOINT, width=6 * scale, joint="curve")
    mic = Image.new("RGBA", image.size, (0, 0, 0, 0))
    ImageDraw.Draw(mic).ellipse(_scaled((246, 229, 266, 247), scale), fill=EYE_GLOW + (255,))
    image.alpha_composite(mic.filter(ImageFilter.GaussianBlur(4 * scale)))
    image.alpha_composite(mic)


def _eyes(image, pose, scale):
    """Ojos de luz amarilla con cejas de luz encima (o arcos felices), con brillo alrededor."""
    glow_layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(glow_layer)
    color = EYE_GLOW + (255,)
    look_offset = LOOK_OFFSET_PX * pose.look
    for base_x, brow_tilt in ((168, 1), (232, -1)):
        center_x = base_x + look_offset
        brow_lift = 8 if pose.happy_eyes else 0
        draw.line(_scaled_points([(center_x - 18, 130 - brow_lift + 3 * brow_tilt),
                                  (center_x + 18, 130 - brow_lift - 3 * brow_tilt)], scale), fill=color, width=7 * scale)
        if pose.happy_eyes:
            draw.arc(_scaled((center_x - 22, 146, center_x + 22, 188), scale), 200, 340, fill=color, width=9 * scale)
        else:
            draw.rounded_rectangle(_scaled((center_x - 17, 142, center_x + 17, 184), scale), radius=15 * scale, fill=color)
    halo = glow_layer.filter(ImageFilter.GaussianBlur(10 * scale))
    halo.putalpha(halo.getchannel("A").point(lambda value: int(min(255, value * 1.6 * pose.glow))))
    image.alpha_composite(halo)
    image.alpha_composite(glow_layer)


def _chest(image, scale):
    """Estampado blanco de la remera y la «G» amarilla en el pecho."""
    draw = ImageDraw.Draw(image)
    for box in ((214, 384, 252, 389), (208, 396, 258, 401), (218, 408, 248, 412)):
        draw.rounded_rectangle(_scaled(box, scale), radius=2 * scale, fill=SHIRT_PRINT)
    draw.ellipse(_scaled((128, 330, 178, 380), scale), fill=BADGE)
    letter = Image.new("RGBA", image.size, (0, 0, 0, 0))
    font = load_font(FONT_HEAVY, 34 * scale)
    letter_width = font.getlength(BADGE_LETTER)
    ascent, descent = font.getmetrics()
    ImageDraw.Draw(letter).text((153 * scale - letter_width / 2, 355 * scale - (ascent + descent) / 2 - 2 * scale),
                                BADGE_LETTER, font=font, fill=EYE_GLOW + (255,))
    image.alpha_composite(letter.filter(ImageFilter.GaussianBlur(3 * scale)))
    image.alpha_composite(letter)


# ---------------------------------------------------------------- estilos (disfraces por fecha u ocasión)

def _mortarboard(image, scale):
    """Birrete de profesor, apoyado arriba de la vincha de los auriculares, con borla amarilla."""
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(_scaled((144, 56, 256, 102), scale), radius=12 * scale, fill=CAP_COLOR, outline=CAP_EDGE,
                           width=3 * scale)
    board = [(76, 58), (200, 20), (324, 58), (200, 96)]
    draw.polygon(_scaled_points(board, scale), fill=CAP_COLOR)
    draw.line(_scaled_points(board + [board[0]], scale), fill=CAP_EDGE, width=3 * scale, joint="curve")
    draw.line(_scaled_points([(84, 57), (200, 23), (316, 57)], scale), fill=CAP_HIGHLIGHT, width=3 * scale)
    draw.line(_scaled_points([(200, 58), (290, 72), (296, 122)], scale), fill=YELLOW, width=4 * scale, joint="curve")
    draw.ellipse(_scaled((192, 50, 208, 66), scale), fill=YELLOW)
    draw.rounded_rectangle(_scaled((287, 116, 305, 150), scale), radius=6 * scale, fill=YELLOW)
    for x in (291, 296, 301):
        draw.line(_scaled_points([(x, 136), (x, 149)], scale), fill=TASSEL_SHADE, width=2 * scale)


def _teacher_glasses(image, scale):
    """Anteojos redondos plateados sobre el visor (los ojos de luz amarilla se ven adentro)."""
    draw = ImageDraw.Draw(image)
    for center_x in (168, 232):
        draw.ellipse(_scaled((center_x - 30, 133, center_x + 30, 193), scale), outline=GLASSES_FRAME, width=5 * scale)
    draw.arc(_scaled((190, 150, 210, 170), scale), 200, 340, fill=GLASSES_FRAME, width=4 * scale)
    draw.line(_scaled_points([(138, 158), (124, 150)], scale), fill=GLASSES_FRAME, width=4 * scale)
    draw.line(_scaled_points([(262, 158), (276, 150)], scale), fill=GLASSES_FRAME, width=4 * scale)


def _bow_tie(image, scale):
    """Moño de profesor en el cuello."""
    draw = ImageDraw.Draw(image)
    draw.polygon(_scaled_points([(200, 262), (164, 245), (164, 279)], scale), fill=BOW_TIE)
    draw.polygon(_scaled_points([(200, 262), (236, 245), (236, 279)], scale), fill=BOW_TIE)
    draw.rounded_rectangle(_scaled((189, 252, 211, 272), scale), radius=6 * scale, fill=BOW_TIE_KNOT)


def _teacher_outfit(image, scale):
    _mortarboard(image, scale)
    _teacher_glasses(image, scale)
    _bow_tie(image, scale)


def _santa_hat(image, scale):
    draw = ImageDraw.Draw(image)
    draw.polygon(_scaled_points([(120, 104), (200, 6), (284, 104)], scale), fill=(206, 32, 44), outline=(120, 16, 24))
    draw.rounded_rectangle(_scaled((108, 92, 292, 122), scale), radius=14 * scale, fill=(250, 250, 252),
                           outline=(200, 204, 212), width=3 * scale)
    draw.ellipse(_scaled((186, -6, 214, 22), scale), fill=(250, 250, 252), outline=(200, 204, 212), width=3 * scale)


def _christmas_scarf(image, scale):
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(_scaled((150, 240, 250, 266), scale), radius=12 * scale, fill=(30, 130, 70))
    for x in range(156, 246, 18):
        draw.rectangle(_scaled((x, 242, x + 8, 264), scale), fill=(240, 240, 240))
    draw.rounded_rectangle(_scaled((220, 252, 244, 320), scale), radius=8 * scale, fill=(30, 130, 70))


def _heart_points(center_x, center_y, size):
    return [(center_x + size * 16 * math.sin(t) ** 3 / 17,
             center_y - size * (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)) / 17)
            for t in np.linspace(0, 2 * math.pi, 48)]


def _heart_eyes(image, pose, scale):
    glow_layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(glow_layer)
    for center_x in (168, 232):
        draw.polygon(_scaled_points(_heart_points(center_x, 164, 22), scale), fill=(255, 92, 140, 255))
    halo = glow_layer.filter(ImageFilter.GaussianBlur(10 * scale))
    image.alpha_composite(halo)
    image.alpha_composite(glow_layer)


def _floating_hearts(image, scale):
    draw = ImageDraw.Draw(image)
    for center_x, center_y, size in ((70, 90, 16), (334, 60, 12), (350, 150, 9)):
        draw.polygon(_scaled_points(_heart_points(center_x, center_y, size), scale), fill=(255, 92, 140))


def _bunny_ears(image, scale):
    draw = ImageDraw.Draw(image)
    for box, inner in (((128, -40, 176, 110), (140, -22, 164, 96)), ((224, -40, 272, 110), (236, -22, 260, 96))):
        draw.ellipse(_scaled(box, scale), fill=(250, 250, 252), outline=(200, 204, 212), width=3 * scale)
        draw.ellipse(_scaled(inner, scale), fill=(250, 170, 190))


def _easter_egg(image, scale):
    draw = ImageDraw.Draw(image)
    draw.ellipse(_scaled((22, 382, 70, 444), scale), fill=(140, 200, 255), outline=(70, 120, 190), width=3 * scale)
    draw.line(_scaled_points([(24, 410), (36, 402), (46, 414), (56, 402), (68, 410)], scale), fill=(255, 208, 0),
              width=5 * scale)


@dataclass(frozen=True)
class RobotOutfit:
    """Lo que cambia en cada estilo: algo detrás de la cabeza, otros ojos y algo encima."""
    behind_head: object = None
    eyes: object = None
    on_top: object = None


ROBOT_STYLES = {
    "clasico": RobotOutfit(),
    "navidad": RobotOutfit(on_top=lambda image, scale: (_santa_hat(image, scale), _christmas_scarf(image, scale))),
    "san_valentin": RobotOutfit(eyes=_heart_eyes, on_top=_floating_hearts),
    "pascuas": RobotOutfit(behind_head=_bunny_ears, on_top=_easter_egg),
    "profesor": RobotOutfit(on_top=_teacher_outfit),
}


@lru_cache(maxsize=128)
def render_robot(pose, height_px, style="clasico"):
    """Robotito en RGBA de alto height_px (incluye el brillo de abajo), centrado horizontalmente.

    style elige el disfraz: «clasico», «navidad», «san_valentin», «pascuas» o «profesor» (ver ROBOT_STYLES).
    """
    if style not in ROBOT_STYLES:
        raise ValueError(f"robot.render_robot: estilo «{style}» desconocido; usá uno de {sorted(ROBOT_STYLES)}")
    scale = ROBOT_SUPERSAMPLING
    width, height = ROBOT_BASE_SIZE
    size = (width * scale, height * scale)
    image = Image.new("RGBA", size, (0, 0, 0, 0))
    if pose.legs_deg:
        _legs(image, pose.legs_deg, scale)
    else:
        hover = Image.new("RGBA", size, (0, 0, 0, 0))
        ImageDraw.Draw(hover).ellipse(_scaled((150, 482, 250, 514), scale), fill=HOVER_GLOW + (int(200 * pose.glow),))
        image.alpha_composite(hover.filter(ImageFilter.GaussianBlur(9 * scale)))
        ImageDraw.Draw(image).rounded_rectangle(_scaled((182, 458, 218, 484), scale), radius=8 * scale, fill=JOINT)
    _arm(image, LEFT_SHOULDER, pose.left_arm_deg, scale)
    _arm(image, RIGHT_SHOULDER, pose.right_arm_deg, scale, pose.right_arm_reach)
    image.alpha_composite(_shell(size, BODY_BOX, scale, BODY_RADIUS, SHIRT_COLORS))
    _chest(image, scale)
    ImageDraw.Draw(image).rounded_rectangle(_scaled((176, 236, 224, 266), scale), radius=10 * scale, fill=JOINT)
    _hair_tuft(ImageDraw.Draw(image), scale)
    image.alpha_composite(_shell(size, HEAD_BOX, scale, HEAD_RADIUS, SHELL_COLORS))
    visor = Image.new("RGBA", size, (0, 0, 0, 0))
    visor_draw = ImageDraw.Draw(visor)
    visor_draw.rounded_rectangle(_scaled(VISOR_BOX, scale), radius=40 * scale, fill=VISOR + (255,))
    visor_draw.ellipse(_scaled((132, 188, 176, 202), scale), fill=VISOR_SHINE)
    image.alpha_composite(visor)
    outfit = ROBOT_STYLES[style]
    if outfit.behind_head:
        outfit.behind_head(image, scale)
    _headset(image, scale)
    if outfit.eyes:
        outfit.eyes(image, pose, scale)
    else:
        _eyes(image, pose, scale)
    if outfit.on_top:
        outfit.on_top(image, scale)
    result_scale = height_px / height
    return image.resize((max(1, int(width * result_scale)), max(1, int(height_px))), Image.Resampling.LANCZOS)


def right_hand_position(pose, height_px):
    """Dónde queda la punta del brazo derecho en la imagen de render_robot(pose, height_px), en píxeles."""
    x, y = _arm_end(RIGHT_SHOULDER, pose.right_arm_deg, pose.right_arm_reach)
    ratio = height_px / ROBOT_BASE_SIZE[1]
    return x * ratio, y * ratio


def squash(image, amount):
    """Aplasta (amount < 1) o estira (amount > 1) manteniendo el área, para saltos con rebote."""
    if abs(amount - 1) < 0.01:
        return image
    new_size = (max(1, int(image.width / math.sqrt(amount))), max(1, int(image.height * amount)))
    return image.resize(new_size, Image.Resampling.BILINEAR)
