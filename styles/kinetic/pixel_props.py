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
# Kitchen palette («La cocina», 2026-11-30)
TRANSPARENT = (0, 0, 0, 0)
FLAME_ORANGE = (255, 128, 24, 255)
OVEN_WINDOW = (52, 58, 76, 255)
CARROT_ORANGE = (240, 128, 32, 255)
CARROT_DARK = (196, 92, 20, 255)
EGG_SHELL = (246, 234, 210, 255)
EGG_SHADE = (222, 204, 172, 255)
TOMATO_SHINE = (255, 160, 160, 255)
WALL_TILE = (176, 214, 206, 255)
WALL_TILE_LINE = (150, 192, 184, 255)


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
    draw.polygon([(16, 0), (21, 5), (16, 5)], fill=PAPER_SHADE)        # the folded corner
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
    draw.rectangle((4, 4, 6, 6), fill=GLASS_LIGHT)                      # the highlight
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
    draw.rectangle((8, 5, 18, 7), fill=PIXEL_YELLOW)                    # the label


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


PIXEL_GLYPHS = {   # 3×5 cells per letter, for the few labels a prop carries («PDF»)
    "P": ("111", "101", "111", "100", "100"),
    "D": ("110", "101", "101", "101", "110"),
    "F": ("111", "100", "110", "100", "100"),
}


def _pixel_label(draw, text, left, top, color):
    """Write text with PIXEL_GLYPHS: one cell per lit square and one empty column between letters."""
    for index, letter in enumerate(text):
        for row, bits in enumerate(PIXEL_GLYPHS[letter]):
            for column, bit in enumerate(bits):
                if bit == "1":
                    draw.point((left + index * 4 + column, top + row), fill=color)


def _traffic_ticket(draw):
    """A traffic ticket (Multitas, 2026-12-14): the slip with a red band, a small car and a barcode; what arrives
    before the appeal is written."""
    draw.rectangle((0, 0, 19, 29), fill=PAPER)
    draw.rectangle((0, 0, 19, 5), fill=PIXEL_RED)                        # the ticket band
    draw.rectangle((3, 2, 12, 3), fill=PIXEL_WHITE)                      # the heading
    draw.rectangle((4, 10, 15, 12), fill=PIXEL_INK)                      # the car body
    draw.rectangle((6, 8, 13, 9), fill=PIXEL_INK)                        # the roof
    draw.rectangle((7, 9, 12, 9), fill=GLASS)                            # the window
    draw.rectangle((5, 13, 6, 14), fill=STEEL_DARK)                      # the wheels
    draw.rectangle((13, 13, 14, 14), fill=STEEL_DARK)
    for index in range(3):
        y = 17 + 3 * index
        draw.rectangle((3, y, 16 - (index % 2) * 4, y), fill=LINE_GREY)
    for column in range(3, 17, 2):                                       # the barcode
        draw.rectangle((column, 26, column, 28 - (column // 2) % 2), fill=PIXEL_INK)


def _pdf_file(draw, checked=False):
    """A PDF (Multitas, 2026-12-14): a sheet with a folded corner, a red «PDF» label and lines; checked adds the green
    ready-to-file seal."""
    draw.rectangle((0, 0, 21, 29), fill=PAPER)
    draw.polygon([(16, 0), (21, 5), (16, 5)], fill=PAPER_SHADE)          # la esquina doblada
    draw.rectangle((2, 3, 14, 9), fill=PIXEL_RED)                        # la etiqueta
    _pixel_label(draw, "PDF", 3, 4, PIXEL_WHITE)
    for index in range(4):
        y = 13 + 3 * index
        draw.rectangle((3, y, 18 - (index % 2) * 5, y), fill=LINE_GREY)
    if checked:
        draw.ellipse((11, 19, 21, 29), fill=GREEN)                       # the ready seal
        draw.line([(13, 24), (15, 26), (19, 21)], fill=PIXEL_WHITE, width=2)


def _arrow_down(draw):
    """A thick yellow arrow pointing down (Multitas, 2026-12-14): it points to the button Instagram shows under an
    ad. No button is drawn: the one to tap is the ad's own, not part of the video (Guido)."""
    draw.rectangle((6, 0, 13, 12), fill=PIXEL_YELLOW)                    # the shaft
    draw.rectangle((7, 0, 8, 11), fill=PIXEL_YELLOW_LIGHT)               # el brillo
    draw.polygon([(0, 12), (19, 12), (10, 22)], fill=PIXEL_YELLOW)       # the tip
    draw.line([(11, 21), (19, 13)], fill=FOLDER_BACK)                    # the tip shadow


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
    # The columns, centered under the pediment (cell 15) with the same gap between them all: the dark portico goes
    # behind. The gaps used to come from the outline, which left a wide one on the right (feedback on #4 · gancho 3 · v9).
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


# Kitchen props for «La cocina» (Guido, 2026-11-30: the AI is a chef and you set up its kitchen). Each piece is drawn
# inside a box (left, top, right, bottom, in cells, both ends included), so the same drawing works on its own and,
# smaller, inside the whole kitchen (_kitchen).
KITCHEN_CELLS = (48, 32)
KITCHEN_WALL_TILE_CELLS = 4
KITCHEN_FLOOR_BOARD_CELLS = 8
COMPACT_STOVE_ROWS = 20         # a stove shorter than this (the one in the whole kitchen) gets a thinner panel and feet
NOTEPAD_TICKS_MIN_WIDTH = 10    # narrower notepads only get the lines, without the green ticks
ROOMY_NOTEPAD_MIN_WIDTH = 13    # from this width the notepad leaves more margin around its ticks and lines
SERRATED_MIN_BLADE_WIDTH = 3    # teeth on a thinner blade look like a ladder
SMALL_RECIPE_MAX_WIDTH = 13     # a recipe card this narrow (the one on the kitchen wall) has no pot and no bullets
# Small shapes painted cell by cell: one string per row, «.» is left empty
FLAME_TALL = ("..O..",
              "..OO.",
              ".OOO.",
              ".OYOO",
              "OOYYO",
              "OYYYO")
FLAME_SHORT = ("..O..",
               ".OO..",
               ".OYO.",
               "OYYYO")
FLAME_COLORS = {"O": FLAME_ORANGE, "Y": PIXEL_YELLOW}
POT_ICON = ("....##....",
            ".########.",
            "..........",
            "##########",
            ".########.",
            ".########.",
            "..######..")


def _paint_rows(draw, rows, left, top, colors):
    """Paints a small shape given as rows of characters (colors: character → color; «.» stays empty)."""
    for row_index, row in enumerate(rows):
        for column_index, character in enumerate(row):
            if character in colors:
                draw.point((left + column_index, top + row_index), fill=colors[character])


def _cut_out(draw, box):
    """Clears a one-cell ring around box: outline_cells turns it into the dark line between a piece and what is
    behind it."""
    left, top, right, bottom = box
    draw.rectangle((left - 1, top - 1, right + 1, bottom + 1), fill=TRANSPARENT)


def _round_corners(draw, box):
    """Clears the four corner cells of box, so a big rectangle does not look like a sharp block."""
    left, top, right, bottom = box
    for corner in ((left, top), (right, top), (left, bottom), (right, bottom)):
        draw.point(corner, fill=TRANSPARENT)


def _fridge_at(draw, box):
    """A tall two-door fridge: freezer on top, a handle on each door, a sticky note and two feet."""
    left, top, right, bottom = box
    body_bottom = bottom - 2
    freezer_bottom = top + (body_bottom - top) // 3
    draw.rectangle((left, top, right, body_bottom), fill=PIXEL_WHITE)
    draw.rectangle((right - max(1, (right - left) // 7), top, right, body_bottom), fill=PAPER_SHADE)   # side in shadow
    _round_corners(draw, (left, top, right, body_bottom))
    draw.rectangle((left, freezer_bottom, right, freezer_bottom), fill=TRANSPARENT)   # the gap between the doors
    handle_left = left + 2
    draw.rectangle((handle_left, top + 2, handle_left + 1, freezer_bottom - 2), fill=STEEL_DARK)
    fridge_handle_bottom = freezer_bottom + 2 + (body_bottom - freezer_bottom) // 3
    draw.rectangle((handle_left, freezer_bottom + 2, handle_left + 1, fridge_handle_bottom), fill=STEEL_DARK)
    note_size = max(3, (right - left) // 4)
    note_left = right - note_size - max(2, (right - left) // 5)
    note_top = freezer_bottom + 3
    draw.rectangle((note_left, note_top, note_left + note_size - 1, note_top + note_size - 1), fill=PIXEL_YELLOW)
    draw.rectangle((note_left + note_size // 2 - 1, note_top, note_left + note_size // 2, note_top), fill=PIXEL_RED)
    for foot_left in (left + 1, right - 3):
        draw.rectangle((foot_left, body_bottom + 1, foot_left + 2, bottom), fill=STEEL_DARK)


def _fridge(draw):
    _fridge_at(draw, (0, 0, 21, 31))


def _stove_at(draw, box, tall_flames=True):
    """A stove: two lit burners on the cooktop, a panel with knobs and the oven door with its window."""
    left, top, right, bottom = box
    width = right - left
    flame = FLAME_TALL if tall_flames else FLAME_SHORT
    cooktop_top = top + len(flame)
    burners = (left + width // 4, right - width // 4)
    for center in burners:
        _paint_rows(draw, flame, center - len(flame[0]) // 2, top, FLAME_COLORS)
    draw.rectangle((left, cooktop_top, right, cooktop_top + 1), fill=PIXEL_GREY)          # the cooktop
    for center in burners:
        draw.rectangle((center - 3, cooktop_top, center + 3, cooktop_top), fill=PIXEL_INK)   # the burner grates
    compact = bottom - top < COMPACT_STOVE_ROWS
    panel_top = cooktop_top + 2
    panel_rows = 2 if compact else 3
    draw.rectangle((left, panel_top, right, panel_top + panel_rows - 1), fill=PAPER_SHADE)  # the knob panel
    knob_count = 4 if width >= 20 else 2
    knob_y = panel_top + panel_rows - 2
    for index in range(knob_count):
        knob_x = left + 2 + index * (width - 5) // (knob_count - 1)
        draw.rectangle((knob_x, knob_y, knob_x + 1, knob_y), fill=PIXEL_INK)
    oven_top = panel_top + panel_rows + (0 if compact else 1)                               # a gap: a dark line
    oven_bottom = bottom - (1 if compact else 2)
    draw.rectangle((left, oven_top, right, oven_bottom), fill=STEEL)
    draw.rectangle((right - max(1, width // 9), oven_top, right, oven_bottom), fill=STEEL_DARK)
    handle_y = oven_top if compact else oven_top + 1
    draw.rectangle((left + 2, handle_y, right - 3, handle_y), fill=PIXEL_WHITE)            # the door handle
    window = (left + 3, handle_y + 2, right - 4, oven_bottom - (1 if compact else 2))
    draw.rectangle(window, fill=OVEN_WINDOW)
    if window[3] - window[1] >= 3:
        draw.line([(window[0] + 1, window[3] - 1), (window[0] + 1 + window[3] - window[1] - 2, window[1] + 1)],
                  fill=GLASS_LIGHT)                                                         # the glass shine
    for foot_left in (left + 1, right - 3):
        draw.rectangle((foot_left, oven_bottom + 1, foot_left + 2, bottom), fill=PIXEL_GREY)


def _stove(draw):
    _stove_at(draw, (0, 0, 27, 29))


def _hanging_knife(draw, left, top, handle_color, handle_size, blade_size, serrated=False):
    """A knife hanging tip down: handle on top, a steel bolster, then the blade (spine on the left, edge on the right
    curving to the tip)."""
    handle_width, handle_height = handle_size
    blade_width, blade_length = blade_size
    _cut_out(draw, (left, top, left + max(handle_width, blade_width) - 1, top + handle_height + blade_length))
    draw.rectangle((left, top, left + handle_width - 1, top + handle_height - 1), fill=handle_color)
    if handle_height >= 6:
        for rivet_y in (top + 1, top + handle_height - 2):
            draw.point((left + handle_width // 2, rivet_y), fill=STEEL)
    bolster_y = top + handle_height
    draw.rectangle((left, bolster_y, left + max(handle_width, blade_width) - 1, bolster_y), fill=STEEL_DARK)
    blade_top = bolster_y + 1
    edge_x = left + blade_width - 1
    tip_y = blade_top + blade_length - 1
    curve = min(blade_width - 1, 3)
    draw.polygon([(left, blade_top), (edge_x, blade_top), (edge_x, tip_y - curve), (left, tip_y)], fill=STEEL)
    draw.line([(edge_x, blade_top), (edge_x, tip_y - curve)], fill=GLASS_LIGHT)            # the sharp edge
    if serrated and blade_width >= SERRATED_MIN_BLADE_WIDTH:
        for tooth_y in range(blade_top + 1, tip_y - curve, 2):
            draw.point((edge_x, tooth_y), fill=TRANSPARENT)                                 # the teeth


def _knives_at(draw, box):
    """A magnetic bar with three knives: a chef's knife, a serrated bread knife and a small paring knife."""
    left, top, right, bottom = box
    height = bottom - top + 1
    handle_height = max(3, height * 3 // 10)
    bar_top = top + handle_height
    draw.rectangle((left, bar_top, right, bar_top + max(1, height // 12)), fill=PIXEL_GREY)
    width = right - left + 1
    blade_width = max(2, width // 6)
    handle_width = max(2, blade_width - 1)
    slot = width // 3
    knives = ((PIXEL_WOOD, blade_width + 1, height - handle_height - 1, False),
              (PIXEL_RED, blade_width, height - handle_height - 1, True),
              (PIXEL_WOOD_DARK, blade_width, (height - handle_height) * 3 // 5, False))
    for index, (handle_color, knife_blade_width, blade_length, serrated) in enumerate(knives):
        knife_left = left + index * slot + (slot - knife_blade_width) // 2
        _hanging_knife(draw, knife_left, top, handle_color, (handle_width, handle_height),
                       (knife_blade_width, blade_length), serrated)


def _knives(draw):
    _knives_at(draw, (0, 0, 27, 29))


def _notepad_at(draw, box):
    """A spiral notepad whose lines are ticked off: where the AI writes down what it already did."""
    left, top, right, bottom = box
    draw.rectangle((left, top + 1, right, bottom), fill=PAPER)
    for ring_x in range(left + 1, right, 2):
        draw.rectangle((ring_x, top, ring_x, top + 1), fill=STEEL_DARK)                    # the spiral
    width = right - left + 1
    with_ticks = width >= NOTEPAD_TICKS_MIN_WIDTH
    roomy = width >= ROOMY_NOTEPAD_MIN_WIDTH
    first_line = top + (4 if roomy else 3)
    tick_left = left + (2 if roomy else 1)
    for index, y in enumerate(range(first_line, bottom, 3)):
        if with_ticks:
            draw.line([(tick_left, y), (tick_left + 1, y + 1), (tick_left + 3, y - 1)], fill=GREEN_DARK)
        line_left = tick_left + 5 if with_ticks else left + 2
        draw.rectangle((line_left, y, max(line_left, right - 2 - (index % 2) * 2), y), fill=LINE_GREY)


def _pencil_at(draw, left, top, right):
    """A yellow pencil lying down, two cells thick: eraser on the left, the lead on the right."""
    draw.rectangle((left, top, left, top + 1), fill=TOMATO_SHINE)                          # the eraser
    draw.rectangle((left + 1, top, right - 2, top + 1), fill=PIXEL_YELLOW)
    draw.rectangle((right - 1, top, right - 1, top + 1), fill=LEATHER_LIGHT)
    draw.point((right, top + 1), fill=PIXEL_INK)                                           # the lead


def _counter_at(draw, box):
    """A kitchen counter: the wooden worktop (from the top of box) and two cabinet doors under it."""
    left, top, right, bottom = box
    draw.rectangle((left, top, right, top + 1), fill=LEATHER_LIGHT)                        # the wooden top
    draw.rectangle((left, top + 2, right, top + 2), fill=PIXEL_WOOD)
    cabinet = (left + 1, top + 3, right - 1, bottom)
    draw.rectangle(cabinet, fill=PIXEL_WHITE)
    middle = (cabinet[0] + cabinet[2]) // 2
    draw.rectangle((middle, cabinet[1], middle, bottom), fill=TRANSPARENT)                 # between the doors
    knob_y = cabinet[1] + 2
    for knob_x in (middle - 3, middle + 2):
        draw.rectangle((knob_x, knob_y, knob_x + 1, knob_y), fill=STEEL_DARK)


def _counter(draw):
    """The counter with the notepad and a pencil on it («la mesada», where the AI writes down what it did)."""
    _notepad_at(draw, (7, 0, 20, 13))
    _pencil_at(draw, 22, 12, 30)
    _counter_at(draw, (0, 14, 31, 25))


def _recipe_at(draw, box, pinned=False):
    """A recipe card: a red header (with a pot when there is room), the title and the ingredient lines."""
    left, top, right, bottom = box
    small = right - left + 1 <= SMALL_RECIPE_MAX_WIDTH
    draw.rectangle(box, fill=PAPER)
    header_bottom = top + (2 if small else 8)
    draw.rectangle((left, top, right, header_bottom), fill=PIXEL_RED)
    if not small:
        _paint_rows(draw, POT_ICON, (left + right + 1) // 2 - len(POT_ICON[0]) // 2, top + 1, {"#": PIXEL_WHITE})
    title_y = header_bottom + 2
    draw.rectangle((left + 1 if small else left + 2, title_y, right - (2 if small else 5),
                    title_y + (0 if small else 1)), fill=PIXEL_INK)
    bullets = (PIXEL_RED, CARROT_ORANGE, GREEN)
    step = 2 if small else 4
    for index, bullet in enumerate(bullets):
        y = title_y + (3 if small else 5) + step * index
        if y > bottom - 1:
            break
        if not small:
            draw.rectangle((left + 2, y - 1, left + 3, y), fill=bullet)
        draw.rectangle((left + (1 if small else 6), y, right - (1 if small else 2) - (index % 2) * 2, y),
                       fill=LINE_GREY)
    if pinned:
        center_x = (left + right) // 2
        draw.rectangle((center_x, top - 1, center_x + 1, top), fill=PIXEL_YELLOW)           # the pin
    else:
        draw.polygon([(right - 4, bottom), (right, bottom - 4), (right, bottom)], fill=PAPER_SHADE)   # a curled corner


def _recipe(draw):
    _recipe_at(draw, (0, 0, 23, 29))


def _chef_hat(draw):
    """A white chef's hat: three puffs on top and a pleated band."""
    for puff in ((0, 5, 11, 16), (7, 0, 18, 12), (14, 5, 25, 16)):
        draw.ellipse(puff, fill=PIXEL_WHITE)
    draw.rectangle((3, 9, 22, 17), fill=PIXEL_WHITE)
    for crease_x in (8, 17):
        draw.line([(crease_x, 9), (crease_x, 16)], fill=PAPER_SHADE)                        # where the puffs meet
    draw.arc((14, 5, 25, 16), 300, 60, fill=PAPER_SHADE)                                    # shade on the right puff
    draw.rectangle((4, 19, 21, 25), fill=PIXEL_WHITE)                                       # the band
    draw.rectangle((4, 19, 21, 19), fill=PAPER_SHADE)
    for pleat_x in (8, 12, 16):
        draw.line([(pleat_x, 20), (pleat_x, 25)], fill=PAPER_SHADE)
    draw.rectangle((19, 20, 21, 25), fill=PAPER_SHADE)


def _plate(draw):
    """A plate of pasta with tomato sauce and a spoon tasting it (quality control: taste before serving)."""
    draw.ellipse((0, 12, 31, 23), fill=PIXEL_WHITE)                                         # the rim
    draw.ellipse((4, 14, 27, 21), fill=PAPER_SHADE)                                         # the well
    draw.ellipse((7, 9, 24, 19), fill=PIXEL_YELLOW_LIGHT)                                   # the pasta
    for strand in (((9, 15), (13, 12)), ((14, 17), (19, 12)), ((18, 17), (22, 14))):
        draw.line(strand, fill=PIXEL_YELLOW)
    draw.ellipse((11, 9, 19, 14), fill=PIXEL_RED)                                           # the sauce
    draw.rectangle((13, 10, 14, 10), fill=TOMATO_SHINE)
    draw.rectangle((17, 8, 19, 9), fill=GREEN)                                              # a basil leaf
    _cut_out(draw, (20, 0, 31, 8))
    draw.line([(30, 1), (25, 6)], fill=STEEL, width=2)                                      # the spoon handle
    draw.ellipse((20, 3, 26, 8), fill=STEEL)                                                # its bowl, with a taste
    draw.rectangle((22, 5, 24, 6), fill=PIXEL_RED)


def _ingredients(draw):
    """Loose ingredients: a carrot lying at the back, a tomato and an egg in front."""
    draw.polygon([(6, 2), (27, 5), (6, 8)], fill=CARROT_ORANGE)                             # the carrot
    for ridge_x in (11, 16, 21):
        draw.line([(ridge_x, 4), (ridge_x, 5)], fill=CARROT_DARK)
    for leaf in (((5, 5), (0, 1)), ((5, 5), (1, 6)), ((5, 5), (2, 9))):
        draw.line(leaf, fill=GREEN, width=2)                                                # its leaves
    tomato = (1, 10, 15, 23)
    _cut_out(draw, tomato)
    draw.ellipse(tomato, fill=PIXEL_RED)
    draw.chord(tomato, 20, 110, fill=RED_DARK)                                              # shade
    draw.rectangle((4, 13, 5, 14), fill=TOMATO_SHINE)
    draw.polygon([(5, 10), (8, 9), (11, 10), (8, 12)], fill=GREEN)                          # the stem leaves
    draw.rectangle((8, 7, 8, 9), fill=GREEN_DARK)
    egg = (19, 9, 30, 23)
    _cut_out(draw, egg)
    draw.ellipse(egg, fill=EGG_SHELL)
    draw.chord(egg, 300, 90, fill=EGG_SHADE)
    draw.ellipse((21, 13, 22, 15), fill=PIXEL_WHITE)


def _paint_cells(draw, layer):
    """Paints every non-transparent cell of layer onto draw, in place (ImageDraw has no paste)."""
    pixels = np.asarray(layer)
    for y, x in zip(*np.nonzero(pixels[:, :, 3])):
        draw.point((int(x), int(y)), fill=tuple(int(channel) for channel in pixels[y, x]))


def _kitchen(draw):
    """The whole kitchen at once: tiled wall, fridge, counter with the notepad, the recipe pinned on the wall, the
    stove and the knives hanging above it. The pieces get their own dark outline over the wall."""
    width, height = KITCHEN_CELLS
    floor_top = height - 3
    draw.rectangle((0, 0, width - 1, floor_top - 1), fill=WALL_TILE)
    for tile_x in range(KITCHEN_WALL_TILE_CELLS - 1, width - 1, KITCHEN_WALL_TILE_CELLS):
        draw.line([(tile_x, 0), (tile_x, floor_top - 1)], fill=WALL_TILE_LINE)
    for tile_y in range(KITCHEN_WALL_TILE_CELLS - 1, floor_top - 1, KITCHEN_WALL_TILE_CELLS):
        draw.line([(0, tile_y), (width - 1, tile_y)], fill=WALL_TILE_LINE)
    draw.rectangle((0, floor_top, width - 1, height - 1), fill=PIXEL_WOOD)                   # the floor
    for board_x in range(KITCHEN_FLOOR_BOARD_CELLS // 2 + 1, width, KITCHEN_FLOOR_BOARD_CELLS):
        draw.line([(board_x, floor_top + 1), (board_x, height - 1)], fill=PIXEL_WOOD_DARK)
    pieces = Image.new("RGBA", KITCHEN_CELLS, TRANSPARENT)
    pieces_draw = ImageDraw.Draw(pieces)
    standing_bottom = floor_top - 1
    worktop_top = 18
    _fridge_at(pieces_draw, (1, 3, 11, standing_bottom))
    _notepad_at(pieces_draw, (15, 10, 26, worktop_top - 1))
    _counter_at(pieces_draw, (14, worktop_top, 32, standing_bottom))
    _recipe_at(pieces_draw, (28, 3, 33, 12), pinned=True)
    _stove_at(pieces_draw, (35, worktop_top - len(FLAME_SHORT), 46, standing_bottom), tall_flames=False)
    _knives_at(pieces_draw, (35, 1, 46, 11))
    _paint_cells(draw, outline_cells(pieces))


# The suitcase that is your week («No sos desorganizado», 2026-12-08). Every state shares cells and base, so it can turn
# from one into the next without moving; the folders are always the same five, fat or thin.
SUITCASE_CELLS = (46, 44)
SUITCASE_BASE_TOP = 29
SUITCASE_INSIDE = (3, 42)           # first and last column where a folder fits
SUITCASE_FOLDERS = 5
SUITCASE_FAT_WIDTH = 8
SUITCASE_THIN_WIDTH = 4
SUITCASE_LID_HEIGHT = 8
SUITCASE_LINING = (36, 48, 92, 255)
SUITCASE_LIGHT = (120, 172, 250, 255)
FOLDER_TAB = PIXEL_YELLOW_LIGHT
FOLDER_EDGE = FOLDER_BACK


def suitcase_folder_lefts(folder_width):
    """The left column of each of the five folders, standing side by side from the left wall of the suitcase."""
    return [SUITCASE_INSIDE[0] + index * folder_width for index in range(SUITCASE_FOLDERS)]


def _standing_folder(draw, left, top, width, bottom, color=PIXEL_YELLOW, edge=FOLDER_EDGE, tab=FOLDER_TAB):
    """A folder seen from its spine: a dark edge on the right separates it from the next one; a fat one shows its papers."""
    right = left + width - 1
    draw.rectangle((left, top, right, bottom), fill=color)
    draw.rectangle((right, top, right, bottom), fill=edge)
    if width >= SUITCASE_FAT_WIDTH:
        draw.rectangle((left + 2, top, right - 2, bottom), fill=PAPER)
        for x in range(left + 3, right - 2, 2):
            draw.line([(x, top + 1), (x, bottom)], fill=LINE_GREY)
    else:
        draw.rectangle((left, top, right - 1, top + 1), fill=tab)


def _suitcase_base(draw):
    width, height = SUITCASE_CELLS
    top, bottom = SUITCASE_BASE_TOP, height - 1
    draw.rectangle((0, top, width - 1, bottom), fill=BLUE)
    draw.rectangle((0, top, width - 1, top + 1), fill=SUITCASE_LIGHT)
    draw.rectangle((0, bottom - 1, width - 1, bottom), fill=BLUE_DARK)
    for left in (8, width - 8 - 3):                                     # the two straps, mirrored
        draw.rectangle((left, top, left + 2, bottom), fill=PIXEL_WOOD)
        draw.rectangle((left, top + 4, left + 2, top + 6), fill=PIXEL_YELLOW)
    draw.rectangle((19, top + 5, 26, top + 6), fill=PIXEL_INK)          # the handle, in the center
    draw.rectangle((19, top + 7, 20, top + 8), fill=PIXEL_INK)
    draw.rectangle((25, top + 7, 26, top + 8), fill=PIXEL_INK)


def _suitcase_open(draw, folder_width=None, new_client=False):
    """Open suitcase: the lid stands behind with its lining, and the folders (if any) stand in front of it."""
    width, _ = SUITCASE_CELLS
    draw.rectangle((0, 4, width - 1, SUITCASE_BASE_TOP - 1), fill=BLUE)
    draw.rectangle((0, 4, width - 1, 5), fill=SUITCASE_LIGHT)
    draw.rectangle((3, 8, width - 4, SUITCASE_BASE_TOP - 1), fill=SUITCASE_LINING)
    if folder_width:
        lefts = suitcase_folder_lefts(folder_width)
        for left in lefts:
            _standing_folder(draw, left, 14, folder_width, SUITCASE_BASE_TOP - 1)
        if new_client:
            _standing_folder(draw, lefts[-1] + folder_width + 2, 14, SUITCASE_THIN_WIDTH + 2, SUITCASE_BASE_TOP - 1,
                             GREEN, GREEN_DARK, PAPER)
    _suitcase_base(draw)


def _suitcase_overfull(draw, lid_top):
    """The lid rests on the fat folders and does not reach the base: lid_top is how far down it was pushed."""
    for left in suitcase_folder_lefts(SUITCASE_FAT_WIDTH):
        _standing_folder(draw, left, lid_top + SUITCASE_LID_HEIGHT, SUITCASE_FAT_WIDTH, SUITCASE_BASE_TOP - 1)
    _suitcase_lid_and_base(draw, lid_top)


def _suitcase_closed(draw):
    """The lid reaches the base: no folder shows."""
    _suitcase_lid_and_base(draw, SUITCASE_BASE_TOP - SUITCASE_LID_HEIGHT)


def _suitcase_lid_and_base(draw, lid_top):
    width, _ = SUITCASE_CELLS
    lid_bottom = lid_top + SUITCASE_LID_HEIGHT - 1
    draw.rectangle((0, lid_top, width - 1, lid_bottom), fill=BLUE)
    draw.rectangle((0, lid_top, width - 1, lid_top + 1), fill=SUITCASE_LIGHT)
    draw.rectangle((0, lid_bottom, width - 1, lid_bottom), fill=BLUE_DARK)
    for left in (8, width - 8 - 3):
        draw.rectangle((left, lid_top, left + 2, lid_bottom), fill=PIXEL_WOOD)
    _suitcase_base(draw)


def _agenda(draw):
    draw.rectangle((2, 0, 23, 29), fill=PIXEL_RED)
    draw.rectangle((21, 1, 23, 28), fill=PAPER)                         # the pages
    draw.rectangle((2, 28, 23, 29), fill=RED_DARK)
    for y in range(3, 27, 5):                                           # the rings
        draw.rectangle((0, y, 4, y + 1), fill=STEEL)
    draw.rectangle((8, 6, 18, 14), fill=PAPER)                          # the label
    draw.rectangle((10, 8, 16, 8), fill=PIXEL_INK)
    draw.rectangle((10, 11, 14, 11), fill=LINE_GREY)


def _alarm_clock(draw):
    draw.ellipse((1, 0, 10, 9), fill=PIXEL_YELLOW)                      # the two bells
    draw.ellipse((17, 0, 26, 9), fill=PIXEL_YELLOW)
    draw.rectangle((12, 1, 15, 4), fill=STEEL_DARK)                     # the hammer
    draw.line([(6, 25), (3, 29)], fill=STEEL_DARK, width=3)
    draw.line([(21, 25), (24, 29)], fill=STEEL_DARK, width=3)
    draw.ellipse((0, 4, 27, 29), fill=PIXEL_RED)
    draw.ellipse((4, 8, 23, 25), fill=PAPER)
    draw.rectangle((13, 11, 14, 17), fill=PIXEL_INK)                    # the hands
    draw.rectangle((13, 16, 18, 17), fill=PIXEL_INK)


def _phone_unread(draw):
    """A phone full of messages without an answer, with the red badge on its corner."""
    draw.rounded_rectangle((0, 3, 19, 33), radius=2, fill=PIXEL_INK)
    draw.rectangle((2, 6, 17, 29), fill=SUITCASE_LINING)
    for index in range(4):
        y = 8 + 6 * index
        draw.rectangle((3, y, 14, y + 3), fill=CHAT_BLUE)
        draw.rectangle((4, y + 1, 11 - (index % 2) * 3, y + 1), fill=LINE_GREY)
    draw.rectangle((8, 31, 11, 31), fill=STEEL_DARK)
    draw.ellipse((13, 0, 23, 10), fill=PIXEL_RED)
    draw.rectangle((17, 2, 18, 6), fill=PIXEL_WHITE)                    # the «!»
    draw.rectangle((17, 8, 18, 8), fill=PIXEL_WHITE)


def _loose_folder(draw, width, color=PIXEL_YELLOW, edge=FOLDER_EDGE, tab=FOLDER_TAB):
    _standing_folder(draw, 0, 0, width, 25, color, edge, tab)


def _hours_table(draw):
    """The table you get when you comment HORAS: a header and rows, with one cell marked."""
    draw.rectangle((0, 0, 30, 28), fill=PAPER)
    draw.rectangle((0, 0, 30, 6), fill=BLUE)
    draw.rectangle((3, 3, 12, 3), fill=PIXEL_WHITE)
    for y in (6, 13, 20):
        draw.rectangle((0, y + 1, 30, y + 1), fill=LINE_GREY)
    for x in (10, 20):
        draw.rectangle((x, 7, x, 28), fill=LINE_GREY)
    for top in (10, 17, 24):
        for left in (3, 13, 23):
            draw.rectangle((left, top, left + 4, top + 1), fill=STEEL_DARK)
    draw.rectangle((21, 15, 30, 20), fill=PIXEL_YELLOW)
    draw.rectangle((23, 17, 27, 18), fill=PIXEL_INK)


def _wallet(draw, funded=False):
    """Stitched leather with a partial banknote and a brass snap."""
    draw.rounded_rectangle((1, 6, 29, 23), 3, fill=PIXEL_WOOD_DARK)
    draw.rectangle((3, 8, 28, 14), fill=PIXEL_INK)
    if funded:
        draw.polygon([(4, 12), (6, 0), (26, 3), (24, 14)], fill=GREEN)
        draw.polygon([(6, 11), (8, 2), (24, 5), (22, 13)], fill=GREEN_DARK)
        draw.ellipse((11, 3, 18, 10), fill=GREEN)
        draw.line((14, 5, 14, 8), fill=PIXEL_YELLOW_LIGHT, width=2)
    draw.rounded_rectangle((0, 10, 29, 26), 2, fill=LEATHER_LIGHT)
    draw.rectangle((2, 24, 27, 26), fill=PIXEL_WOOD_DARK)
    draw.line((1, 11, 27, 11), fill=PIXEL_YELLOW_LIGHT)
    for column in range(3, 28, 4):
        draw.line((column, 22, column+1, 22), fill=PIXEL_YELLOW_LIGHT)
    draw.rounded_rectangle((18, 14, 31, 21), 2, fill=PIXEL_WOOD_DARK)
    draw.rectangle((19, 15, 31, 19), fill=PIXEL_WOOD)
    draw.ellipse((20, 15, 24, 19), fill=PIXEL_YELLOW)
    draw.point((21, 16), fill=PIXEL_WHITE)


def _queue(draw, count):
    """A queue with distinct silhouettes and a ticket counter."""
    draw.rectangle((31, 1, 40, 22), fill=BLUE_DARK)
    draw.rectangle((32, 2, 39, 10), fill=GLASS)
    draw.line((32, 8, 38, 2), fill=GLASS_LIGHT, width=2)
    draw.rectangle((29, 11, 41, 13), fill=LEATHER_LIGHT)
    draw.rectangle((33, 16, 38, 17), fill=BLUE)
    for index, (skin, coat, hair) in enumerate(((PAPER, CARROT_ORANGE, PIXEL_WOOD_DARK),
                                                (LEATHER_LIGHT, GREEN, PIXEL_INK), (PAPER, BLUE, PIXEL_WOOD))[:count]):
        left = 20 - 10*index
        draw.rectangle((left+1, 15, left+7, 22), fill=STEEL_DARK)
        draw.rectangle((left+3, 19, left+5, 22), fill=TRANSPARENT)
        draw.rounded_rectangle((left, 10, left+8, 17), 2, fill=coat)
        draw.rounded_rectangle((left+1, 3, left+8, 10), 2, fill=skin)
        draw.rectangle((left+1, 3, left+7, 5), fill=hair)
        draw.rectangle((left, 5, left+2, 8+index), fill=hair)
        draw.point((left+6, 7), fill=PIXEL_INK)
        draw.line((left+4, 13, left+4, 16), fill=PIXEL_WHITE)


def _processor(draw, active=False):
    for pin in range(6, 24, 4):
        for start, stop in ((0, 4), (23, 27)):
            draw.rectangle((start, pin, stop, pin+1), fill=STEEL)
            draw.rectangle((pin, start, pin+1, stop), fill=STEEL)
    draw.rounded_rectangle((3, 3, 24, 24), 2, fill=BLUE)
    draw.rectangle((5, 5, 22, 22), fill=BLUE_DARK)
    draw.rectangle((7, 7, 20, 20), fill=PIXEL_INK)
    for x, y in ((10, 10), (17, 10), (10, 17), (17, 17)):
        draw.line((x, y, 14, 14), fill=GLASS, width=2)
        draw.rectangle((x-1, y-1, x+1, y+1), fill=PIXEL_YELLOW if active else STEEL_DARK)
    draw.rectangle((12, 12, 15, 15), fill=PIXEL_WHITE if active else BLUE)
    if active:
        draw.polygon([(23, 0), (24, 4), (28, 5), (24, 6), (23, 10), (22, 6), (18, 5), (22, 4)], fill=PIXEL_YELLOW)


def _mood(draw, calm=False):
    draw.ellipse((0, 0, 25, 25), fill=CARROT_ORANGE)
    draw.ellipse((1, 0, 24, 22), fill=PIXEL_YELLOW)
    draw.arc((3, 2, 21, 18), 210, 275, fill=PIXEL_YELLOW_LIGHT, width=2)
    for left in (5, 15):
        if calm:
            draw.arc((left, 6, left+5, 11), 0, 180, fill=PIXEL_INK, width=2)
        else:
            draw.rectangle((left+1, 8, left+3, 12), fill=PIXEL_INK)
        draw.line((left, 14, left+3, 14), fill=CARROT_ORANGE)
    if calm:
        draw.arc((8, 12, 17, 18), 0, 180, fill=PIXEL_INK, width=2)
    else:
        draw.arc((8, 15, 17, 21), 180, 360, fill=PIXEL_INK, width=2)
        draw.polygon([(23, 2), (20, 8), (21, 10), (25, 10), (26, 8)], fill=GLASS)


PROPS = {
    "wallet": PropDrawing((32, 27), _wallet),
    "wallet_cash": PropDrawing((32, 27), lambda draw: _wallet(draw, True)),
    "client": PropDrawing((42, 23), lambda draw: _queue(draw, 1)),
    "queue": PropDrawing((42, 23), lambda draw: _queue(draw, 3)),
    "processor": PropDrawing((29, 28), _processor),
    "processor_active": PropDrawing((29, 28), lambda draw: _processor(draw, True)),
    "worried": PropDrawing((27, 26), _mood),
    "relieved": PropDrawing((27, 26), lambda draw: _mood(draw, True)),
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
    "fridge": PropDrawing((22, 32), _fridge),
    "stove": PropDrawing((28, 30), _stove),
    "knives": PropDrawing((28, 30), _knives),
    "counter": PropDrawing((32, 26), _counter),
    "recipe": PropDrawing((24, 30), _recipe),
    "chef_hat": PropDrawing((26, 26), _chef_hat),
    "plate": PropDrawing((32, 24), _plate),
    "ingredients": PropDrawing((31, 24), _ingredients),
    "kitchen": PropDrawing(KITCHEN_CELLS, _kitchen),
    "suitcase_empty": PropDrawing(SUITCASE_CELLS, _suitcase_open),
    "suitcase_full": PropDrawing(SUITCASE_CELLS, lambda draw: _suitcase_overfull(draw, lid_top=6)),
    "suitcase_squeezed": PropDrawing(SUITCASE_CELLS, lambda draw: _suitcase_overfull(draw, lid_top=14)),
    "suitcase_room": PropDrawing(SUITCASE_CELLS, lambda draw: _suitcase_open(draw, SUITCASE_THIN_WIDTH)),
    "suitcase_new_client": PropDrawing(SUITCASE_CELLS,
                                       lambda draw: _suitcase_open(draw, SUITCASE_THIN_WIDTH, new_client=True)),
    "suitcase_closed": PropDrawing(SUITCASE_CELLS, _suitcase_closed),
    "agenda": PropDrawing((24, 30), _agenda),
    "alarm_clock": PropDrawing((28, 31), _alarm_clock),
    "phone_unread": PropDrawing((24, 34), _phone_unread),
    "folder_fat": PropDrawing((SUITCASE_FAT_WIDTH + 4, 26), lambda draw: _loose_folder(draw, SUITCASE_FAT_WIDTH + 4)),
    "folder_thin": PropDrawing((SUITCASE_THIN_WIDTH, 26), lambda draw: _loose_folder(draw, SUITCASE_THIN_WIDTH)),
    "folder_client": PropDrawing((SUITCASE_THIN_WIDTH + 2, 26),
                                 lambda draw: _loose_folder(draw, SUITCASE_THIN_WIDTH + 2, GREEN, GREEN_DARK, PAPER)),
    "hours_table": PropDrawing((31, 29), _hours_table),
    "traffic_ticket": PropDrawing((20, 30), _traffic_ticket),
    "pdf_file": PropDrawing((22, 30), _pdf_file),
    "pdf_ready": PropDrawing((22, 30), lambda draw: _pdf_file(draw, checked=True)),
    "arrow_down": PropDrawing((20, 23), _arrow_down),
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
