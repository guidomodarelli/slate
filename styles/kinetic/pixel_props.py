"""Objetos en pixel art para ilustrar lo que se dice (regla de Guido del 2026-11-27: «Crea assets según lo que está
diciendo la persona en el video»): contrato, balanza, martillo de juez, candado, lupa, chat, advertencia, bichito de
error, engranaje, libro, lista con tildes, escudo, maletín, carpeta y diana; desde #4 (27/11/2026), un informe con
gráfico, un enlace de cadena y un edificio oficial con columnas.

Cada objeto se dibuja en una grilla chica (una celda = un píxel del dibujo), con la paleta del robotito, contorno
oscuro de una celda y sombra dura, y se agranda con cada celda como un cuadrado (sin suavizar). make_prop(nombre,
tamaño_de_celda) devuelve la imagen; PROPS lista los nombres.
"""
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw

from pixel_assets import (PIXEL_FACE, PIXEL_GREY, PIXEL_INK, PIXEL_RED, PIXEL_WHITE, PIXEL_WOOD, PIXEL_WOOD_DARK,
                          PIXEL_YELLOW, PIXEL_YELLOW_LIGHT, _with_hard_shadow)

MARGIN_CELLS = 2
PAPER = PIXEL_FACE
PAPER_SHADE = (214, 218, 228, 255)
LINE_GREY = (150, 156, 170, 255)
STEEL = (178, 186, 200, 255)
STEEL_DARK = (118, 126, 142, 255)
GLASS = (150, 210, 255, 255)
GLASS_LIGHT = (220, 242, 255, 255)
GREEN = (60, 190, 90, 255)
GREEN_DARK = (30, 130, 60, 255)
BLUE = (70, 130, 230, 255)
BLUE_DARK = (40, 80, 170, 255)
RED_DARK = (150, 20, 34, 255)
CHAT_BLUE = (225, 236, 255, 255)
LEATHER_LIGHT = (196, 132, 72, 255)
FOLDER_BACK = (222, 160, 30, 255)
BUILDING_COLUMNS = 4


@dataclass(frozen=True)
class PropDrawing:
    """Cómo se dibuja un objeto: su tamaño en celdas (sin el margen del contorno) y la función que lo pinta."""
    cells: tuple
    draw: object


def outline_cells(small):
    """Contorno oscuro de una celda alrededor de lo pintado (también en diagonal), como el del robotito."""
    alpha = np.asarray(small.getchannel("A")) > 0
    padded = np.pad(alpha, 1)
    around = np.zeros_like(alpha)
    for offset_y in (-1, 0, 1):
        for offset_x in (-1, 0, 1):
            if offset_x or offset_y:
                around |= padded[1 + offset_y:1 + offset_y + alpha.shape[0], 1 + offset_x:1 + offset_x + alpha.shape[1]]
    pixels = np.array(small)
    pixels[around & ~alpha] = PIXEL_INK
    return Image.fromarray(pixels, "RGBA")


def _contract(draw, lines=4, signed=True):
    draw.rectangle((0, 0, 21, 29), fill=PAPER)
    draw.polygon([(16, 0), (21, 5), (16, 5)], fill=PAPER_SHADE)        # la esquina doblada
    draw.rectangle((3, 3, 13, 4), fill=PIXEL_INK)                       # el título
    for index in range(lines):
        y = 8 + 3 * index
        draw.rectangle((3, y, 18 - (index % 2) * 4, y), fill=LINE_GREY)
    if signed:
        draw.line([(3, 25), (5, 23), (7, 25), (9, 23), (11, 25)], fill=PIXEL_INK)   # la firma
        draw.ellipse((14, 21, 20, 27), fill=PIXEL_RED)                              # el sello
        draw.rectangle((16, 23, 18, 25), fill=RED_DARK)


def _scales(draw):
    draw.rectangle((15, 2, 16, 26), fill=PIXEL_YELLOW)                  # el poste
    draw.rectangle((14, 0, 17, 2), fill=PIXEL_YELLOW_LIGHT)
    draw.rectangle((3, 4, 28, 5), fill=PIXEL_YELLOW)                    # el brazo
    for center in (6, 25):
        draw.line([(center, 6), (center - 5, 15)], fill=STEEL_DARK)     # las cadenitas
        draw.line([(center, 6), (center + 5, 15)], fill=STEEL_DARK)
        draw.chord((center - 6, 11, center + 6, 20), 0, 180, fill=PIXEL_YELLOW)   # el platillo
    draw.rectangle((9, 26, 22, 28), fill=PIXEL_WOOD)                    # la base
    draw.rectangle((11, 25, 20, 25), fill=PIXEL_WOOD_DARK)


def _gavel(draw):
    draw.rectangle((2, 3, 17, 11), fill=PIXEL_WOOD)                     # la cabeza
    draw.rectangle((5, 3, 6, 11), fill=PIXEL_WOOD_DARK)
    draw.rectangle((13, 3, 14, 11), fill=PIXEL_WOOD_DARK)
    draw.line([(10, 12), (20, 24)], fill=PIXEL_WOOD, width=3)          # el mango
    draw.rectangle((6, 27, 24, 29), fill=PIXEL_WOOD_DARK)               # la base
    draw.rectangle((8, 25, 22, 26), fill=PIXEL_WOOD)


def _padlock(draw):
    draw.arc((5, 0, 18, 16), 180, 360, fill=STEEL, width=3)            # el arco
    draw.rectangle((5, 8, 7, 12), fill=STEEL)
    draw.rectangle((16, 8, 18, 12), fill=STEEL)
    draw.rectangle((2, 12, 21, 27), fill=PIXEL_YELLOW)                  # el cuerpo
    draw.rectangle((2, 12, 21, 13), fill=PIXEL_YELLOW_LIGHT)
    draw.ellipse((9, 16, 14, 21), fill=PIXEL_INK)                       # la cerradura
    draw.rectangle((11, 21, 12, 24), fill=PIXEL_INK)


def _magnifier(draw):
    draw.ellipse((0, 0, 17, 17), fill=STEEL_DARK)                       # el aro
    draw.ellipse((2, 2, 15, 15), fill=GLASS)
    draw.rectangle((4, 4, 6, 6), fill=GLASS_LIGHT)                      # el brillo
    draw.line([(15, 15), (24, 24)], fill=PIXEL_WOOD_DARK, width=4)     # el mango


def _chat(draw, lines=3):
    height = 6 + 3 * lines
    draw.rounded_rectangle((0, 0, 27, height), radius=3, fill=CHAT_BLUE)
    draw.polygon([(4, height), (4, height + 4), (9, height)], fill=CHAT_BLUE)   # la colita
    for index in range(lines):
        y = 4 + 3 * index
        draw.rectangle((3, y, 24 - (5 if index == lines - 1 else 0), y), fill=LINE_GREY)


def _warning(draw):
    draw.polygon([(13, 0), (26, 23), (0, 23)], fill=PIXEL_YELLOW)
    draw.rectangle((12, 7, 14, 15), fill=PIXEL_INK)                     # el signo
    draw.rectangle((12, 18, 14, 20), fill=PIXEL_INK)


def _bug(draw):
    for side in (-1, 1):                                                # las patitas
        for y in (9, 13, 17):
            draw.line([(12 + side * 6, y), (12 + side * 10, y + side * 0 - 2)], fill=PIXEL_INK)
    draw.line([(9, 2), (7, 0)], fill=PIXEL_INK)                         # las antenas
    draw.line([(15, 2), (17, 0)], fill=PIXEL_INK)
    draw.ellipse((8, 2, 16, 8), fill=RED_DARK)                          # la cabeza
    draw.ellipse((5, 6, 19, 22), fill=PIXEL_RED)                        # el cuerpo
    draw.line([(12, 7), (12, 21)], fill=RED_DARK)
    draw.rectangle((8, 11, 9, 12), fill=PIXEL_INK)
    draw.rectangle((15, 15, 16, 16), fill=PIXEL_INK)


def _gear(draw):
    center = 12
    for angle in range(0, 360, 45):                                     # los dientes
        vector = np.array([np.cos(np.radians(angle)), np.sin(np.radians(angle))])
        tooth = center + vector * 10
        draw.rectangle((tooth[0] - 2, tooth[1] - 2, tooth[0] + 2, tooth[1] + 2), fill=STEEL)
    draw.ellipse((center - 9, center - 9, center + 9, center + 9), fill=STEEL)
    draw.ellipse((center - 4, center - 4, center + 4, center + 4), fill=STEEL_DARK)
    draw.ellipse((center - 2, center - 2, center + 2, center + 2), fill=(0, 0, 0, 0))


def _book(draw):
    draw.rectangle((2, 0, 21, 25), fill=BLUE)                           # la tapa
    draw.rectangle((2, 0, 4, 25), fill=BLUE_DARK)                       # el lomo
    draw.rectangle((5, 22, 21, 25), fill=PAPER)                         # las hojas
    draw.rectangle((8, 5, 18, 7), fill=PIXEL_YELLOW)                    # la etiqueta


def _checklist(draw):
    draw.rectangle((1, 2, 21, 29), fill=PIXEL_WOOD)                     # la tablilla
    draw.rectangle((3, 4, 19, 27), fill=PAPER)
    draw.rectangle((7, 0, 15, 3), fill=STEEL_DARK)                      # el broche
    for index in range(3):
        y = 9 + 6 * index
        draw.line([(5, y), (6, y + 1), (9, y - 2)], fill=GREEN_DARK, width=1)   # la tilde
        draw.rectangle((11, y - 1, 17, y - 1), fill=LINE_GREY)


def _shield(draw):
    draw.polygon([(0, 2), (11, 0), (22, 2), (22, 13), (11, 25), (0, 13)], fill=BLUE)
    draw.polygon([(11, 0), (22, 2), (22, 13), (11, 25)], fill=BLUE_DARK)
    draw.line([(5, 12), (9, 16), (17, 7)], fill=PIXEL_WHITE, width=2)  # la tilde


def _briefcase(draw):
    draw.rectangle((9, 0, 18, 1), fill=PIXEL_WOOD_DARK)                 # el asa
    draw.rectangle((9, 0, 10, 4), fill=PIXEL_WOOD_DARK)
    draw.rectangle((17, 0, 18, 4), fill=PIXEL_WOOD_DARK)
    draw.rectangle((0, 4, 27, 21), fill=PIXEL_WOOD)                     # el cuero
    draw.rectangle((0, 4, 27, 5), fill=LEATHER_LIGHT)                   # el brillo de la tapa
    draw.rectangle((0, 11, 27, 12), fill=PIXEL_WOOD_DARK)               # donde abre
    draw.rectangle((11, 9, 16, 14), fill=PIXEL_YELLOW)                  # el broche
    draw.rectangle((13, 11, 14, 12), fill=PIXEL_INK)
    for corner_x in (0, 25):                                            # las esquinas de metal
        draw.rectangle((corner_x, 19, corner_x + 2, 21), fill=STEEL)


def _folder(draw):
    draw.rectangle((0, 0, 10, 3), fill=FOLDER_BACK)                     # la pestaña
    draw.rectangle((0, 2, 29, 23), fill=FOLDER_BACK)                    # la tapa de atrás
    draw.rectangle((6, 3, 27, 14), fill=PAPER_SHADE)                    # la hoja de atrás
    draw.rectangle((3, 5, 24, 16), fill=PAPER)                          # la hoja de adelante, con renglones
    for index in range(2):
        draw.rectangle((6, 8 + 3 * index, 21 - 4 * index, 8 + 3 * index), fill=LINE_GREY)
    draw.rectangle((0, 10, 29, 23), fill=PIXEL_YELLOW)                  # la tapa de adelante
    draw.rectangle((0, 10, 29, 10), fill=PIXEL_YELLOW_LIGHT)


def _report(draw):
    """Un informe: hoja con título, un gráfico de barras y renglones (los «informes profesionales» de #4)."""
    draw.rectangle((0, 0, 21, 29), fill=PAPER)
    draw.polygon([(16, 0), (21, 5), (16, 5)], fill=PAPER_SHADE)        # la esquina doblada
    draw.rectangle((3, 3, 12, 4), fill=PIXEL_INK)                       # el título
    draw.rectangle((3, 8, 18, 18), fill=PAPER_SHADE)                    # el fondo del gráfico
    for left, top, color in ((5, 14, BLUE), (9, 11, GREEN), (13, 9, PIXEL_RED)):
        draw.rectangle((left, top, left + 2, 17), fill=color)          # las barras, cada una más alta
    draw.rectangle((4, 17, 17, 17), fill=STEEL_DARK)                    # el eje
    for index in range(3):
        y = 21 + 3 * index
        draw.rectangle((3, y, 18 - (index % 2) * 5, y), fill=LINE_GREY)


def _report_checked(draw):
    """El informe ya revisado: el mismo gráfico y un tilde verde en cada renglón («verificá vos las referencias»)."""
    _report(draw)
    for index in range(3):
        y = 21 + 3 * index
        draw.rectangle((3, y - 1, 18, y + 1), fill=PAPER)              # tapa el renglón gris
        draw.line([(3, y), (4, y + 1), (6, y - 1)], fill=GREEN_DARK)    # el tilde
        draw.rectangle((8, y, 17 - (index % 2) * 4, y), fill=LINE_GREY)


def _check(draw):
    """Un tilde verde grueso: lo que está bien o es fácil (con la X roja, para contraponer)."""
    draw.line([(1, 8), (6, 13), (16, 2)], fill=GREEN_DARK, width=4)
    draw.line([(1, 7), (6, 12), (16, 1)], fill=GREEN, width=3)


def _cross(draw):
    """Una X roja gruesa: lo que está mal o es difícil (con el tilde verde, para contraponer)."""
    for line in (((2, 2), (13, 13)), ((13, 2), (2, 13))):
        draw.line([(x, y + 1) for x, y in line], fill=RED_DARK, width=4)
        draw.line(line, fill=PIXEL_RED, width=3)


def _link(draw):
    """Un enlace: dos eslabones de cadena cruzados (el «enlace de donde salió»)."""
    draw.rounded_rectangle((0, 7, 17, 17), radius=5, fill=STEEL)        # el eslabón de la izquierda
    draw.rounded_rectangle((3, 10, 14, 14), radius=2, fill=(0, 0, 0, 0))
    draw.rounded_rectangle((11, 0, 28, 10), radius=5, fill=BLUE)        # el de la derecha, que pasa por adentro
    draw.rounded_rectangle((14, 3, 25, 7), radius=2, fill=(0, 0, 0, 0))
    draw.rectangle((11, 9, 14, 10), fill=STEEL)                         # el cruce: el de la izquierda pasa adelante
    draw.rectangle((2, 8, 4, 8), fill=GLASS_LIGHT)                      # los brillos
    draw.rectangle((13, 1, 15, 1), fill=GLASS_LIGHT)


def _building(draw):
    """Un edificio oficial con frontón y columnas (las «fuentes oficiales»)."""
    draw.polygon([(15, 0), (30, 7), (0, 7)], fill=PAPER_SHADE)          # el frontón
    draw.rectangle((13, 3, 17, 5), fill=PIXEL_YELLOW)                   # el escudo del frontón
    draw.rectangle((1, 8, 29, 10), fill=PAPER)                          # el friso
    # Las columnas, centradas bajo el frontón (celda 15) y todas con el mismo hueco entre sí: el pórtico oscuro va
    # detrás. Antes los huecos salían del contorno y a la derecha quedaba uno ancho (feedback de #4 · gancho 3 · v9).
    first_left, column_width, gap = 3, 4, 3
    portico_right = first_left + BUILDING_COLUMNS * column_width + (BUILDING_COLUMNS - 1) * gap - 1
    draw.rectangle((first_left, 11, portico_right, 22), fill=PIXEL_INK)
    for index in range(BUILDING_COLUMNS):
        left = first_left + index * (column_width + gap)
        draw.rectangle((left, 11, left + column_width - 1, 22), fill=PAPER)
        draw.rectangle((left + column_width - 1, 11, left + column_width - 1, 22), fill=PAPER_SHADE)
    draw.rectangle((0, 23, 30, 24), fill=PAPER_SHADE)                   # las escalinatas
    draw.rectangle((0, 25, 30, 26), fill=STEEL)


def _target(draw):
    for inset, color in ((0, PIXEL_RED), (3, PIXEL_WHITE), (6, PIXEL_RED), (9, PIXEL_WHITE), (11, PIXEL_RED)):
        draw.ellipse((inset, 2 + inset, 25 - inset, 27 - inset), fill=color)   # los anillos
    draw.line([(13, 14), (25, 2)], fill=PIXEL_WOOD_DARK, width=2)       # la flecha clavada en el centro
    draw.rectangle((24, 0, 25, 3), fill=PIXEL_YELLOW)                   # las plumas
    draw.rectangle((26, 2, 28, 3), fill=PIXEL_YELLOW)


PROPS = {
    "contract": PropDrawing((22, 30), _contract),
    "contract_blank": PropDrawing((22, 30), lambda draw: _contract(draw, lines=4, signed=False)),
    "scales": PropDrawing((32, 29), _scales),
    "gavel": PropDrawing((26, 30), _gavel),
    "padlock": PropDrawing((24, 28), _padlock),
    "magnifier": PropDrawing((27, 27), _magnifier),
    "chat_short": PropDrawing((28, 14), lambda draw: _chat(draw, lines=1)),
    "chat": PropDrawing((28, 20), lambda draw: _chat(draw, lines=3)),
    "chat_long": PropDrawing((28, 29), lambda draw: _chat(draw, lines=6)),
    "warning": PropDrawing((27, 24), _warning),
    "bug": PropDrawing((25, 23), _bug),
    "gear": PropDrawing((25, 25), _gear),
    "book": PropDrawing((23, 26), _book),
    "checklist": PropDrawing((23, 30), _checklist),
    "shield": PropDrawing((23, 26), _shield),
    "briefcase": PropDrawing((28, 22), _briefcase),
    "folder": PropDrawing((30, 24), _folder),
    "target": PropDrawing((29, 28), _target),
    "report": PropDrawing((22, 30), _report),
    "report_checked": PropDrawing((22, 30), _report_checked),
    "check": PropDrawing((18, 16), _check),
    "cross": PropDrawing((16, 17), _cross),
    "link": PropDrawing((29, 18), _link),
    "building": PropDrawing((31, 27), _building),
}


GEAR_ANGLE_STEPS = 16   # posiciones distintas por vuelta de un diente: alcanza para que gire parejo


def gear_angle_step(angle_deg, teeth):
    """El ángulo redondeado a uno de los GEAR_ANGLE_STEPS pasos entre diente y diente (para cachear los dibujos)."""
    step = 360 / teeth / GEAR_ANGLE_STEPS
    return round(angle_deg / step) % (GEAR_ANGLE_STEPS * teeth) * step


@lru_cache(maxsize=512)
def make_gear(angle_deg, pixel_size, radius_cells=10, teeth=8, color=STEEL, hub_color=STEEL_DARK):
    """Engranaje pixel girado angle_deg (usá gear_angle_step para redondearlo), con contorno y sombra dura. Devuelve
    la imagen; su centro es el centro de la imagen sin la sombra."""
    size = 2 * (radius_cells + 3) + 1
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    center = size // 2
    for index in range(teeth):
        angle = np.radians(angle_deg + 360 * index / teeth)
        tooth_x, tooth_y = center + np.cos(angle) * (radius_cells + 1), center + np.sin(angle) * (radius_cells + 1)
        draw.rectangle((round(tooth_x) - 2, round(tooth_y) - 2, round(tooth_x) + 2, round(tooth_y) + 2), fill=color)
    draw.ellipse((center - radius_cells, center - radius_cells, center + radius_cells, center + radius_cells), fill=color)
    hub = max(2, radius_cells // 2)
    draw.ellipse((center - hub, center - hub, center + hub, center + hub), fill=hub_color)
    draw.ellipse((center - 1, center - 1, center + 1, center + 1), fill=(0, 0, 0, 0))
    small = Image.new("RGBA", (size + 2 * MARGIN_CELLS, size + 2 * MARGIN_CELLS), (0, 0, 0, 0))
    small.alpha_composite(layer, (MARGIN_CELLS, MARGIN_CELLS))
    big = outline_cells(small).resize(((size + 2 * MARGIN_CELLS) * pixel_size,) * 2, Image.Resampling.NEAREST)
    return _with_hard_shadow(big, pixel_size)


@lru_cache(maxsize=128)
def make_prop(name, pixel_size):
    """El objeto pixel name (una clave de PROPS) con celdas de pixel_size píxeles, contorno oscuro y sombra dura."""
    if name not in PROPS:
        raise ValueError(f"pixel_props.make_prop: no conozco «{name}»; los que hay son {sorted(PROPS)}")
    drawing = PROPS[name]
    width, height = drawing.cells
    small = Image.new("RGBA", (width + 2 * MARGIN_CELLS, height + 2 * MARGIN_CELLS), (0, 0, 0, 0))
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    drawing.draw(ImageDraw.Draw(layer))
    small.alpha_composite(layer, (MARGIN_CELLS, MARGIN_CELLS))
    small = outline_cells(small)
    big = small.resize((small.width * pixel_size, small.height * pixel_size), Image.Resampling.NEAREST)
    return _with_hard_shadow(big, pixel_size)
