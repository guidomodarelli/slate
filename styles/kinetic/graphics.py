"""Gráficos dibujados a mano (sin assets externos): pergamino tipo mapa, tarjetas, etiquetas, celular, carpeta,
cursor y recuadros de seguimiento de ojos."""
import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from constants import (CANVAS_SIZE, FOLDER_BACK, FOLDER_FRONT_BOTTOM, FOLDER_FRONT_TOP, FONT_GROTESK, FONT_UI,
                       FONT_UI_SEMIBOLD, INK, PARCHMENT_DARK, PARCHMENT_INK, PARCHMENT_LAND, PARCHMENT_LIGHT, PHONE_BODY,
                       PHONE_EDGE, UI_BACKGROUND, UI_BACKGROUND_EDGE, UI_META_PILL, UI_SECONDARY_TEXT, UI_TRACKING_EM,
                       YELLOW)
from motion import clamp01, ease_out_cubic, lerp, paste_rgba
from typography import load_font, text_advance

SUPERSAMPLING = 3
CARD_RADIUS_PX = 44
CARD_ROTATION_EPSILON_DEG = 0.05   # con menos giro la tarjeta no se gira
CARD_SHADOW_MARGIN = 70
CARD_SHADOW_BLUR = 24
CARD_SHADOW_OPACITY = 0.55
PILL_FONT_SIZE = 46
PHONE_SCREEN_SIZE = (560, 1212)
PHONE_BEZEL = 20
PHONE_BUTTON_MARGIN = 10
PHONE_BODY_RADIUS = 104
PHONE_SCREEN_RADIUS = 86
PHONE_ISLAND_SIZE = (150, 42)
FOLDER_BODY_SIZE = (620, 470)
FOLDER_MARGIN = 70
# La imagen de cada capa de la carpeta (draw_folder) y dónde pinta adentro: la solapa y el cuerpo, sin el margen
# (x1 e y1 exclusivos: rounded_rectangle pinta también su último píxel)
FOLDER_IMAGE_SIZE = (FOLDER_BODY_SIZE[0] + 2 * FOLDER_MARGIN, FOLDER_BODY_SIZE[1] + 2 * FOLDER_MARGIN)
FOLDER_BODY_BOX = (FOLDER_MARGIN, FOLDER_MARGIN, FOLDER_MARGIN + FOLDER_BODY_SIZE[0] + 1,
                   FOLDER_MARGIN + FOLDER_BODY_SIZE[1] + 1)
FOLDER_LABEL_SIZE = 124
FOLDER_CAPTION_TITLE_SIZE = 64
FOLDER_CAPTION_META_SIZE = 38
FOLDER_CAPTION_PILL_TOP_PX = 92       # la píldora gris con la línea chica, debajo del nombre
FOLDER_CAPTION_PILL_BOTTOM_PX = 150
FOLDER_CAPTION_PILL_PADDING_PX = 22
FOLDER_CAPTION_META_TOP_PX = 96
EYE_BOX_STROKE_PX = 4
EYE_BOX_TICK_PX = 18
SHADOW_CACHE_SIZE = 64


def _value_noise(rng, size, cell):
    width, height = size
    small = rng.random((height // cell + 2, width // cell + 2)).astype(np.float32)
    image = Image.fromarray((small * 255).astype(np.uint8)).resize((width, height), Image.Resampling.BICUBIC)
    return np.asarray(image, np.float32) / 255


def make_parchment(size, seed):
    """Pergamino envejecido con «continentes» de costa marcada y meridianos, para las escenas de tarjetas."""
    width, height = size
    rng = np.random.default_rng(seed)
    tone = 0.6 * _value_noise(rng, size, 340) + 0.25 * _value_noise(rng, size, 110) + 0.15 * _value_noise(rng, size, 28)
    dark, light = (np.array(color, np.float32) / 255 for color in (PARCHMENT_DARK, PARCHMENT_LIGHT))
    color = dark + (light - dark) * np.clip(0.62 + (tone - 0.5) * 0.9, 0, 1)[..., None]
    land = (0.75 * _value_noise(rng, size, 560) + 0.25 * _value_noise(rng, size, 120)) > 0.55
    land_image = Image.fromarray(land.astype(np.uint8) * 255).filter(ImageFilter.MedianFilter(9))
    land_soft = np.asarray(land_image.filter(ImageFilter.GaussianBlur(2)), np.float32)[..., None] / 255
    land_color = np.array(PARCHMENT_LAND, np.float32) / 255
    color = color * (1 - 0.38 * land_soft) + land_color * 0.38 * land_soft
    ink = np.array(PARCHMENT_INK, np.float32) / 255
    coast = land_image.filter(ImageFilter.FIND_EDGES)
    coast_line = np.asarray(coast.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(0.8)), np.float32)[..., None] / 255
    coast_halo = np.asarray(coast.filter(ImageFilter.MaxFilter(13)).filter(ImageFilter.GaussianBlur(4)), np.float32)[..., None] / 255
    color = color * (1 - 0.18 * coast_halo) + ink * 0.18 * coast_halo
    color = color * (1 - 0.75 * coast_line) + ink * 0.75 * coast_line
    color += rng.normal(0, 0.018, (height, width, 1)).astype(np.float32)
    image = Image.fromarray((np.clip(color, 0, 1) * 255).astype(np.uint8))
    grid = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(grid)
    for row in range(140, height, 300):
        points = [(x, row + 26 * math.sin(x / width * math.pi * 1.4 + row)) for x in range(0, width + 40, 40)]
        draw.line(points, fill=PARCHMENT_INK + (46,), width=3)
    for column in range(90, width, 330):
        points = [(column + 34 * math.sin(y / height * math.pi * 3 + column), y) for y in range(0, height + 40, 40)]
        draw.line(points, fill=PARCHMENT_INK + (40,), width=3)
    image = image.convert("RGBA")
    image.alpha_composite(grid)
    return image.convert("RGB")


@lru_cache(maxsize=None)
def vignette_mask(strength=0.55):
    """Multiplicador (alto × ancho × 1) que oscurece los bordes del lienzo."""
    width, height = CANVAS_SIZE
    columns, rows = np.meshgrid(np.linspace(-1, 1, width, dtype=np.float32), np.linspace(-1, 1, height, dtype=np.float32))
    distance = np.clip(np.hypot(columns * 1.05, rows * 0.85) - 0.35, 0, 1)
    return (1 - strength * distance ** 1.6)[..., None]


@lru_cache(maxsize=None)
def vignette_image(strength=0.55):
    """La misma viñeta como imagen RGB (255 = sin oscurecer), para multiplicar con ImageChops sin pasar a float."""
    return Image.fromarray(np.repeat((vignette_mask(strength) * 255 + 0.5).astype(np.uint8), 3, axis=2))


@lru_cache(maxsize=None)
def ui_background():
    """Fondo gris claro de las escenas de interfaz (celular, carpeta)."""
    width, height = CANVAS_SIZE
    columns, rows = np.meshgrid(np.linspace(-1, 1, width, dtype=np.float32), np.linspace(-1, 1, height, dtype=np.float32))
    distance = np.clip(np.hypot(columns, rows * 0.8), 0, 1)[..., None]
    center, edge = (np.array(color, np.float32) for color in (UI_BACKGROUND, UI_BACKGROUND_EDGE))
    return Image.fromarray((center + (edge - center) * distance ** 1.5).astype(np.uint8))


@lru_cache(maxsize=None)
def rounded_mask(size, radius):
    width, height = size
    large = Image.new("L", (width * SUPERSAMPLING, height * SUPERSAMPLING), 0)
    ImageDraw.Draw(large).rounded_rectangle([0, 0, width * SUPERSAMPLING - 1, height * SUPERSAMPLING - 1],
                                            radius=radius * SUPERSAMPLING, fill=255)
    return large.resize(size, Image.Resampling.LANCZOS)


@lru_cache(maxsize=SHADOW_CACHE_SIZE)
def _shadow_layer(size, radius, blur, opacity, offset_y):
    """La sombra sola, sobre transparente. Es igual para todas las tarjetas del mismo tamaño: se calcula una vez
    (el desenfoque de 24 px era la mitad del costo de cada tarjeta)."""
    margin = CARD_SHADOW_MARGIN
    layer = Image.new("RGBA", (size[0] + 2 * margin, size[1] + 2 * margin), (0, 0, 0, 0))
    shadow_alpha = Image.new("L", layer.size, 0)
    shadow_alpha.paste(rounded_mask(size, radius), (margin, margin + offset_y))
    shadow_alpha = shadow_alpha.filter(ImageFilter.GaussianBlur(blur)).point(lambda value: int(value * opacity))
    shadow = Image.new("RGBA", layer.size, (0, 0, 0, 255))
    shadow.putalpha(shadow_alpha)
    layer.alpha_composite(shadow)
    return layer


def with_shadow(image, radius, blur=CARD_SHADOW_BLUR, opacity=CARD_SHADOW_OPACITY, offset_y=16):
    canvas = _shadow_layer(image.size, radius, blur, opacity, offset_y).copy()
    canvas.alpha_composite(image, (CARD_SHADOW_MARGIN, CARD_SHADOW_MARGIN))
    return canvas


def make_card(content, size, radius=CARD_RADIUS_PX, rotation_deg=0.0):
    """Tarjeta redondeada con el video adentro, sombra y un giro leve."""
    card = Image.new("RGBA", size, (0, 0, 0, 0))
    card.paste(content.convert("RGB").resize(size, Image.Resampling.BILINEAR), (0, 0), rounded_mask(size, radius))
    ImageDraw.Draw(card).rounded_rectangle([1, 1, size[0] - 2, size[1] - 2], radius=radius, outline=(255, 255, 255, 46), width=3)
    shadowed = with_shadow(card, radius)
    if abs(rotation_deg) > CARD_ROTATION_EPSILON_DEG:
        shadowed = shadowed.rotate(rotation_deg, Image.Resampling.BICUBIC, expand=True)
    return shadowed


@lru_cache(maxsize=64)
def make_pill(text, font_size=PILL_FONT_SIZE):
    """Etiqueta blanca tipo píldora con texto oscuro (como «Camera Angles» en la referencia)."""
    font = load_font(FONT_UI_SEMIBOLD, font_size)
    advance = text_advance(text, font, UI_TRACKING_EM)
    height = int(font_size * 1.75)
    width = int(advance + font_size * 1.6)
    pill = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    pill.paste(Image.new("RGBA", (width, height), (255, 255, 255, 244)), (0, 0), rounded_mask((width, height), height // 2))
    draw = ImageDraw.Draw(pill)
    ascent, descent = font.getmetrics()
    cursor = (width - advance) / 2
    top = (height - (ascent + descent)) / 2 - font_size * 0.04
    for character in text:
        draw.text((cursor, top), character, font=font, fill=INK)
        cursor += font.getlength(character) + UI_TRACKING_EM * font_size
    return with_shadow(pill, height // 2, blur=12, opacity=0.35, offset_y=6)


class PhoneMockup:
    """Celular genérico (cuerpo oscuro, borde metálico, isla) que muestra una imagen en su pantalla."""

    def __init__(self):
        screen_width, screen_height = PHONE_SCREEN_SIZE
        body_size = (screen_width + 2 * PHONE_BEZEL, screen_height + 2 * PHONE_BEZEL)
        margin = PHONE_BUTTON_MARGIN
        self.size = (body_size[0] + 2 * margin, body_size[1] + 2 * margin)
        self.screen_origin = (margin + PHONE_BEZEL, margin + PHONE_BEZEL)
        body = Image.new("RGBA", self.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(body)
        for button_top, button_height, side in ((260, 70, "left"), (370, 120, "left"), (510, 120, "left"), (330, 180, "right")):
            left = 2 if side == "left" else self.size[0] - margin - 2
            draw.rounded_rectangle([left, button_top, left + margin, button_top + button_height], radius=4, fill=PHONE_EDGE + (255,))
        body.paste(Image.new("RGBA", body_size, PHONE_EDGE + (255,)), (margin, margin), rounded_mask(body_size, PHONE_BODY_RADIUS))
        inner_size = (body_size[0] - 10, body_size[1] - 10)
        body.paste(Image.new("RGBA", inner_size, PHONE_BODY + (255,)), (margin + 5, margin + 5),
                   rounded_mask(inner_size, PHONE_BODY_RADIUS - 5))
        self.body = body
        self.screen_mask = rounded_mask(PHONE_SCREEN_SIZE, PHONE_SCREEN_RADIUS)
        island_width, island_height = PHONE_ISLAND_SIZE
        self.island = Image.new("RGBA", PHONE_ISLAND_SIZE, (0, 0, 0, 0))
        self.island.paste(Image.new("RGBA", PHONE_ISLAND_SIZE, (6, 6, 8, 255)), (0, 0),
                          rounded_mask(PHONE_ISLAND_SIZE, island_height // 2))
        shadow = Image.new("L", (self.size[0] + 160, self.size[1] + 160), 0)
        shadow.paste(rounded_mask(body_size, PHONE_BODY_RADIUS), (80 + margin, 80 + margin + 30))
        self.shadow = shadow.filter(ImageFilter.GaussianBlur(40)).point(lambda value: int(value * 0.38))

    def compose(self, screen):
        phone = self.body.copy()
        phone.paste(screen.convert("RGBA"), self.screen_origin, self.screen_mask)
        island_left = self.screen_origin[0] + (PHONE_SCREEN_SIZE[0] - PHONE_ISLAND_SIZE[0]) // 2
        phone.alpha_composite(self.island, (island_left, self.screen_origin[1] + 20))
        return phone


def _vertical_gradient(size, top_color, bottom_color):
    width, height = size
    weights = np.linspace(0, 1, height, dtype=np.float32)[:, None, None]
    top, bottom = (np.array(color, np.float32) for color in (top_color, bottom_color))
    rows = top + (bottom - top) * weights
    return Image.fromarray(np.repeat(rows, width, axis=1).astype(np.uint8))


def draw_folder(label, open_progress):
    """Carpeta estilo escritorio. Devuelve (fondo, frente) para poder meter papeles entre las dos capas."""
    body_width, body_height = FOLDER_BODY_SIZE
    size = FOLDER_IMAGE_SIZE
    origin_x, origin_y = FOLDER_MARGIN, FOLDER_MARGIN
    back = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(back)
    draw.rounded_rectangle([origin_x, origin_y, origin_x + body_width * 0.42, origin_y + 90], radius=24, fill=FOLDER_BACK + (255,))
    draw.rounded_rectangle([origin_x, origin_y + 40, origin_x + body_width, origin_y + body_height], radius=28,
                           fill=FOLDER_BACK + (255,))
    front = Image.new("RGBA", size, (0, 0, 0, 0))
    front_top = int(origin_y + 96 + 60 * ease_out_cubic(clamp01(open_progress)))
    front_size = (body_width, origin_y + body_height - front_top)
    gradient = _vertical_gradient(front_size, FOLDER_FRONT_TOP, FOLDER_FRONT_BOTTOM).convert("RGBA")
    front.paste(gradient, (origin_x, front_top), rounded_mask(front_size, 28))
    front_draw = ImageDraw.Draw(front)
    front_draw.line([(origin_x + 26, front_top + 4), (origin_x + body_width - 26, front_top + 4)], fill=(255, 255, 255, 110), width=3)
    if label:
        font = load_font(FONT_GROTESK, FOLDER_LABEL_SIZE)
        advance = text_advance(label, font, -0.04)
        ascent, descent = font.getmetrics()
        cursor = origin_x + (body_width - advance) / 2
        top = front_top + (front_size[1] - (ascent + descent)) / 2
        for character in label:
            front_draw.text((cursor, top), character, font=font, fill=INK)
            cursor += font.getlength(character) - 0.04 * FOLDER_LABEL_SIZE
    return back, front


def _folder_caption_geometry(center_x, top_y, title, meta):
    """Dónde van el nombre de la carpeta y su línea chica: ((fuente, x, y) del nombre, (fuente, x, y) de la línea, caja
    de la píldora gris)."""
    title_font = load_font(FONT_UI_SEMIBOLD, FOLDER_CAPTION_TITLE_SIZE)
    meta_font = load_font(FONT_UI, FOLDER_CAPTION_META_SIZE)
    title_width = text_advance(title, title_font, 0)
    meta_width = text_advance(meta, meta_font, 0)
    pill_box = [center_x - meta_width / 2 - FOLDER_CAPTION_PILL_PADDING_PX, top_y + FOLDER_CAPTION_PILL_TOP_PX,
                center_x + meta_width / 2 + FOLDER_CAPTION_PILL_PADDING_PX, top_y + FOLDER_CAPTION_PILL_BOTTOM_PX]
    return ((title_font, center_x - title_width / 2, top_y),
            (meta_font, center_x - meta_width / 2, top_y + FOLDER_CAPTION_META_TOP_PX), pill_box)


def draw_folder_caption(canvas, center_x, top_y, title, meta):
    """Nombre de la carpeta y una línea gris chica debajo, como en el escritorio."""
    draw = ImageDraw.Draw(canvas)
    (title_font, title_x, title_y), (meta_font, meta_x, meta_y), pill_box = _folder_caption_geometry(center_x, top_y,
                                                                                                     title, meta)
    draw.text((title_x, title_y), title, font=title_font, fill=INK)
    draw.rounded_rectangle(pill_box, radius=29, fill=UI_META_PILL)
    draw.text((meta_x, meta_y), meta, font=meta_font, fill=UI_SECONDARY_TEXT)


def folder_caption_box(center_x, top_y, title, meta):
    """La caja (x0, y0, x1, y1) de lo que pinta draw_folder_caption: la tinta del nombre y la píldora con su línea."""
    (title_font, title_x, title_y), _, pill_box = _folder_caption_geometry(center_x, top_y, title, meta)
    left, top, right, _ = title_font.getbbox(title)
    return (min(title_x + left, pill_box[0]), title_y + top, max(title_x + right, pill_box[2]), pill_box[3])


@lru_cache(maxsize=8)
def make_cursor(scale=2.8):
    """Flecha de mouse blanca con borde negro y sombra."""
    points = [(0, 0), (0, 30), (7, 23), (12, 34), (17, 32), (12, 21), (21, 21)]
    margin = 12
    size = (int(24 * scale) + 2 * margin, int(36 * scale) + 2 * margin)
    large = Image.new("RGBA", (size[0] * SUPERSAMPLING, size[1] * SUPERSAMPLING), (0, 0, 0, 0))
    draw = ImageDraw.Draw(large)
    scaled = [((x * scale + margin) * SUPERSAMPLING, (y * scale + margin) * SUPERSAMPLING) for x, y in points]
    draw.polygon(scaled, fill=(255, 255, 255, 255), outline=(0, 0, 0, 255), width=int(2.2 * SUPERSAMPLING))
    cursor = large.resize(size, Image.Resampling.LANCZOS)
    shadow = Image.new("RGBA", size, (0, 0, 0, 255))
    shadow.putalpha(cursor.getchannel("A").filter(ImageFilter.GaussianBlur(5)).point(lambda value: int(value * 0.4)))
    result = Image.new("RGBA", size, (0, 0, 0, 0))
    result.alpha_composite(shadow, (0, 0))
    result.alpha_composite(cursor, (0, 0))
    return result, (margin, margin)


def _rotated_rectangle(center, width, height, angle_deg):
    radians = math.radians(angle_deg)
    cosine, sine = math.cos(radians), math.sin(radians)
    corners = []
    for corner_x, corner_y in ((-width / 2, -height / 2), (width / 2, -height / 2), (width / 2, height / 2), (-width / 2, height / 2)):
        corners.append((center[0] + corner_x * cosine - corner_y * sine, center[1] + corner_x * sine + corner_y * cosine))
    return corners


def _draw_box_with_ticks(draw, corners, color):
    for index in range(4):
        start, end = corners[index], corners[(index + 1) % 4]
        length = math.hypot(end[0] - start[0], end[1] - start[1])
        unit = ((end[0] - start[0]) / length, (end[1] - start[1]) / length)
        extended_start = (start[0] - unit[0] * EYE_BOX_TICK_PX, start[1] - unit[1] * EYE_BOX_TICK_PX)
        extended_end = (end[0] + unit[0] * EYE_BOX_TICK_PX, end[1] + unit[1] * EYE_BOX_TICK_PX)
        draw.line([extended_start, extended_end], fill=color, width=EYE_BOX_STROKE_PX)


def draw_eye_boxes(canvas, center, eye_span, angle_deg, progress):
    """Dos recuadros amarillos superpuestos sobre los ojos, con líneas que sobresalen (seguimiento de cara)."""
    if progress <= 0:
        return
    eased = ease_out_cubic(clamp01(progress))
    grow = lerp(1.45, 1.0, eased)
    opacity = clamp01(progress * 2.5)
    width = eye_span * 2.05 * grow
    height = width * 0.34
    margin = int(width * 0.7) + 40
    local = Image.new("RGBA", (2 * margin, 2 * margin), (0, 0, 0, 0))
    draw = ImageDraw.Draw(local)
    color = YELLOW + (int(255 * opacity),)
    _draw_box_with_ticks(draw, _rotated_rectangle((margin, margin), width, height, angle_deg), color)
    _draw_box_with_ticks(draw, _rotated_rectangle((margin + 10, margin - 8), width * 1.05, height * 1.08, angle_deg + 4), color)
    glow = local.filter(ImageFilter.GaussianBlur(6))
    paste_rgba(canvas, glow, center[0] - margin, center[1] - margin)
    paste_rgba(canvas, local, center[0] - margin, center[1] - margin)
