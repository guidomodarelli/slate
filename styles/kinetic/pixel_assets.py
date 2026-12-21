"""Assets en pixel art (el estilo de Guido): manito que toca, cronómetro, textos de juego («LEVEL UP!», «+XP»),
estrellitas, puntero de maestro y efectos (anillos, polvo, rayitas).

Todo se dibuja en baja resolución, sin suavizar, y se agranda con cada píxel como un cuadrado.
"""
import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw

from constants import YELLOW
from pixel_detail import DETAIL, display_size, refine_grid
from pixel_robot import BASE_PALETTE, OUTLINE, outline_grid

PIXEL_INK = BASE_PALETTE[OUTLINE]
PIXEL_WHITE = (250, 250, 252, 255)
PIXEL_SHADOW = (0, 0, 0, 90)
PIXEL_YELLOW = YELLOW + (255,)
PIXEL_YELLOW_LIGHT = (255, 238, 140, 255)
PIXEL_RED = (214, 40, 54, 255)
PIXEL_GREY = (110, 116, 132, 255)
PIXEL_FACE = (250, 250, 246, 255)
PIXEL_WOOD = (164, 104, 52, 255)
PIXEL_WOOD_DARK = (112, 66, 30, 255)

# Manito que toca: índice estirado, los otros tres dedos doblados (separados por rayitas) y el pulgar.
HAND_ROWS = (
    "...WW.........",
    "...WW.........",
    "...WW.........",
    "...WW.........",
    "...WW.........",
    "...WWKWW......",
    "...WWKWWKWW...",
    "...WWKWWKWWKWW",
    ".W.WWKWWKWWKWW",
    "WWWWWKWWKWWKWW",
    "WWWWWWWWWWWWWW",
    ".WWWWWWWWWWWWW",
    "..WWWWWWWWWWWW",
    "...WWWWWWWWWWW",
    "...WWWWWWWWWWW",
    "....WWWWWWWWWW",
    "....WWWWWWWWW.",
    ".....WWWWWWWW.",
)
HAND_TIP_CELL = (4.0, 0.3)
STAR_ROWS = (
    "...X...",
    "...X...",
    "..XXX..",
    "XXXXXXX",
    "..XXX..",
    ".XX.XX.",
    ".X...X.",
)
# Letras de 5×7 para los textos de juego.
PIXEL_FONT = {
    "L": ("X....", "X....", "X....", "X....", "X....", "X....", "XXXXX"),
    "E": ("XXXXX", "X....", "X....", "XXXX.", "X....", "X....", "XXXXX"),
    "V": ("X...X", "X...X", "X...X", "X...X", ".X.X.", ".X.X.", "..X.."),
    "U": ("X...X", "X...X", "X...X", "X...X", "X...X", "X...X", ".XXX."),
    "P": ("XXXX.", "X...X", "X...X", "XXXX.", "X....", "X....", "X...."),
    "X": ("X...X", "X...X", ".X.X.", "..X..", ".X.X.", "X...X", "X...X"),
    "+": (".....", "..X..", "..X..", "XXXXX", "..X..", "..X..", "....."),
    "!": ("..X..", "..X..", "..X..", "..X..", "..X..", ".....", "..X.."),
    " ": ("...", "...", "...", "...", "...", "...", "..."),
}
STOPWATCH_CELLS = (40, 46)
STOPWATCH_CENTER_CELL = (20, 25)
STOPWATCH_FACE_RADIUS = 11


def _grid_from_rows(rows, mapping, margin=1):
    grid = np.zeros((len(rows) + 2 * margin, len(rows[0]) + 2 * margin), np.uint8)
    for y, row in enumerate(rows):
        for x, character in enumerate(row):
            grid[y + margin, x + margin] = mapping.get(character, 0)
    return grid


def _paint(grid, colors, pixel_size):
    dots = refine_grid(grid)
    ink = np.array(colors, np.uint8)[dots]
    # Bevels inside the ink leave the original pointing coordinates untouched.
    below = np.pad(dots, ((0, 1), (0, 0)))[1:]
    shadow = (dots == 2) & (below == 1)
    ink[shadow, :3] = ink[shadow, :3] * (.75, .78, .86)
    return display_size(Image.fromarray(ink), pixel_size)


def _with_hard_shadow(image, pixel_size):
    """Sombra dura de un píxel abajo a la derecha (como en los juegos)."""
    result = Image.new("RGBA", (image.width + pixel_size, image.height + pixel_size), (0, 0, 0, 0))
    shadow = Image.new("RGBA", image.size, PIXEL_SHADOW)
    shadow.putalpha(image.getchannel("A").point(lambda value: PIXEL_SHADOW[3] if value else 0))
    result.alpha_composite(shadow, (pixel_size, pixel_size))
    result.alpha_composite(image, (0, 0))
    return result


@lru_cache(maxsize=16)
def make_pixel_hand(height=230):
    """Manito pixel blanca con borde oscuro, como el cursor de un link. Devuelve (imagen, punta del dedo)."""
    grid = outline_grid(_grid_from_rows(HAND_ROWS, {"W": 2, "K": 1}))
    pixel_size = max(1, round(height / grid.shape[0]))
    image = _paint(grid, [(0, 0, 0, 0), PIXEL_INK, PIXEL_WHITE], pixel_size)
    tip = ((HAND_TIP_CELL[0] + 1) * pixel_size, (HAND_TIP_CELL[1] + 1) * pixel_size)
    return _with_hard_shadow(image, pixel_size), tip


@lru_cache(maxsize=32)
def make_pixel_star(pixel_size, color=PIXEL_YELLOW):
    grid = outline_grid(_grid_from_rows(STAR_ROWS, {"X": 2}))
    return _paint(grid, [(0, 0, 0, 0), PIXEL_INK, color], pixel_size)


@lru_cache(maxsize=32)
def make_pixel_text(text, pixel_size, color=PIXEL_YELLOW):
    """Texto en letras de 5×7 con contorno oscuro y sombra dura (solo las letras de PIXEL_FONT)."""
    missing = sorted({character for character in text.upper() if character not in PIXEL_FONT})
    if missing:
        raise ValueError(f"pixel_assets.make_pixel_text: faltan las letras {missing} en PIXEL_FONT")
    rows = ["" for _ in range(7)]
    for index, character in enumerate(text.upper()):
        glyph = PIXEL_FONT[character]
        for row in range(7):
            rows[row] += glyph[row] + ("." if index < len(text) - 1 else "")
    grid = outline_grid(_grid_from_rows(rows, {"X": 2}))
    return _with_hard_shadow(_paint(grid, [(0, 0, 0, 0), PIXEL_INK, color], pixel_size), pixel_size)


def make_pixel_stopwatch(angle_deg, sweep_deg, pixel_size):
    """Cronómetro pixel con la aguja en angle_deg (0 = las 12, en el sentido del reloj) y una estela de sweep_deg
    grados detrás. Devuelve (imagen, centro de la esfera en píxeles de la imagen)."""
    small = Image.new("RGBA", tuple(size * DETAIL for size in STOPWATCH_CELLS))
    draw = ImageDraw.Draw(small)
    center_x, center_y = (coordinate * DETAIL + DETAIL // 2 for coordinate in STOPWATCH_CENTER_CELL)

    def dial(radius):
        return center_x-radius, center_y-radius, center_x+radius, center_y+radius

    def point(angle, radius):
        return round(center_x + radius*math.sin(angle)), round(center_y - radius*math.cos(angle))

    draw.rounded_rectangle((44, 9, 78, 18), 3, fill=PIXEL_INK)
    draw.rectangle((46, 10, 76, 15), fill=PIXEL_GREY)
    draw.line((47, 11, 71, 11), PIXEL_WHITE)
    draw.rectangle((55, 17, 67, 30), fill=PIXEL_INK)
    draw.polygon([(88, 38), (96, 28), (106, 37), (96, 47)], PIXEL_INK)
    for radius, color in ((46, PIXEL_INK), (43, PIXEL_YELLOW), (38, PIXEL_GREY), (36, PIXEL_FACE)):
        draw.ellipse(dial(radius), fill=color)
    draw.arc(dial(42), 190, 275, PIXEL_YELLOW_LIGHT, width=2)
    for index in range(60):
        angle = 2 * math.pi * index / 60
        major = index % 5 == 0
        radius = STOPWATCH_FACE_RADIUS * DETAIL
        draw.line([point(angle, radius), point(angle, radius-(5 if major else 1))],
                  fill=PIXEL_INK if major else PIXEL_GREY, width=3 if major else 1)
    if sweep_deg > 1:
        slices = 6
        for index in range(slices):
            end = angle_deg - sweep_deg * index / slices
            start = angle_deg - sweep_deg * (index + 1) / slices
            alpha = int(170 * (1 - index / slices))
            draw.pieslice(dial(27), start - 90, end - 90, fill=PIXEL_YELLOW[:3] + (alpha,))
    draw.line([(center_x, center_y), point(math.radians(angle_deg), 27)], fill=PIXEL_RED, width=4)
    draw.ellipse(dial(5), fill=PIXEL_INK)
    draw.ellipse(dial(2), fill=PIXEL_WHITE)
    center = tuple((coordinate + .5) * pixel_size for coordinate in STOPWATCH_CENTER_CELL)
    return display_size(small, pixel_size), center


def _cells_on_line(start, end):
    """Celdas de una línea entre dos celdas (Bresenham)."""
    x0, y0 = start
    x1, y1 = end
    cells = []
    delta_x, delta_y = abs(x1 - x0), -abs(y1 - y0)
    step_x, step_y = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
    error = delta_x + delta_y
    while True:
        cells.append((x0, y0))
        if (x0, y0) == (x1, y1):
            return cells
        double = 2 * error
        if double >= delta_y:
            error += delta_y
            x0 += step_x
        if double <= delta_x:
            error += delta_x
            y0 += step_y


def draw_pixel_stick(canvas, start, end, pixel_size, origin, tip_cells=2):
    """Puntero de maestro en pixel art de start a end (en píxeles del lienzo), alineado a la grilla que empieza en
    origin (la del robotito), con contorno oscuro y punta roja."""
    def to_cell(point):
        return (int(math.floor((point[0] - origin[0]) / pixel_size)), int(math.floor((point[1] - origin[1]) / pixel_size)))

    cells = _cells_on_line(to_cell(start), to_cell(end))
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    def square(cell, color, grow=0):
        left = origin[0] + cell[0] * pixel_size - grow
        top = origin[1] + cell[1] * pixel_size - grow
        draw.rectangle((left, top, left + pixel_size - 1 + 2 * grow, top + pixel_size - 1 + 2 * grow), fill=color)

    for cell in cells:
        square(cell, PIXEL_INK, pixel_size)
    for index, cell in enumerate(cells):
        color = PIXEL_RED if index >= len(cells) - tip_cells else (PIXEL_WOOD if index % 3 else PIXEL_WOOD_DARK)
        square(cell, color)
    canvas.alpha_composite(layer)
    last = cells[-1]
    return origin[0] + (last[0] + 0.5) * pixel_size, origin[1] + (last[1] + 0.5) * pixel_size


def pixel_layer(canvas_size, pixel_size):
    """Lienzo chico (1 celda = pixel_size) para dibujar efectos que después se agrandan con upscale_layer."""
    return Image.new("RGBA", (canvas_size[0] // pixel_size + 1, canvas_size[1] // pixel_size + 1), (0, 0, 0, 0))


def upscale_layer(layer, pixel_size, canvas_size):
    if pixel_size < DETAIL:
        big = layer.resize((layer.width * pixel_size, layer.height * pixel_size), Image.Resampling.NEAREST)
    else:
        # Compare RGBA tuples as packed values so translucent particles keep their color.
        packed = np.asarray(layer).view(np.uint32).reshape(layer.height, layer.width)
        fine = refine_grid(packed).view(np.uint8).reshape(layer.height*DETAIL, layer.width*DETAIL, 4)
        big = display_size(Image.fromarray(fine), pixel_size)
    return big.crop((0, 0, canvas_size[0], canvas_size[1]))
