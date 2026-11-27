"""Interfaz y objetos dibujados a mano (genéricos, sin logos de ninguna red): manitos, documentos, botón «Seguir»,
cronómetro y lo que se ve en la pantalla del celular: se busca la cuenta, se entra al perfil (con los datos reales
de Instagram si se los pasás), se toca el reel y se reproduce."""
import json
import math
import os
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from constants import (FOLLOW_BLUE, FOLLOW_BLUE_PRESSED, FONT_HEAVY, FONT_UI, FONT_UI_BOLD, FONT_UI_SEMIBOLD, INK, RED,
                       SOCIAL_DARK_BACKGROUND, SOCIAL_DARK_DIVIDER, SOCIAL_DARK_FIELD, SOCIAL_DARK_GREY_TEXT,
                       SOCIAL_DARK_TEXT, SOCIAL_DIVIDER, SOCIAL_GREY_TEXT, SOCIAL_LIGHT_GREY, WHITE, YELLOW)
from framing import crop_center
from graphics import PHONE_SCREEN_SIZE, rounded_mask, with_shadow
from motion import clamp01, ease_in_out_cubic, ease_out_cubic, lerp
from pixel_assets import make_pixel_hand
from typography import draw_text_with_emoji, load_font, wrap_text_with_emoji

SUPERSAMPLING = 3

# ---------------------------------------------------------------- manitos (guante blanco con borde negro)
HAND_SUPERSAMPLING = 4
HAND_MARGIN = 14
HAND_STROKE_UNITS = 0.85
HAND_SHADOW_OFFSET = (7, 9)
HAND_SHADOW_OPACITY = 0.35

# Manito que toca: índice estirado, los otros tres dedos doblados (cada uno con su borde) y el pulgar.
# Medidas en unidades de dibujo: (x0, y0, x1, y1, radio).
POINTER_GRID = (29, 34)
POINTER_PALM = (6.0, 15.5, 27.6, 31.6, 5.0)
POINTER_INDEX = (8.6, 0.0, 14.2, 20.5, 2.8)
POINTER_FOLDED_FINGERS = ((14.2, 8.2, 19.2, 21.0, 2.5), (19.2, 10.0, 23.8, 21.5, 2.3), (23.8, 12.6, 27.6, 22.0, 1.9))
POINTER_FINGER_BASE_Y = 17.6
POINTER_THUMB = ((8.4, 24.6), (3.0, 18.2), 5.2)

# Manito que te señala (el índice viene hacia la cámara, como «¡vos!»): puño de frente, tres dedos doblados
# apilados, el pulgar cruzado y la yema del índice adelante de todo.
VIEWER_GRID = (30, 33)
VIEWER_FIST = (5.0, 8.6, 27.6, 30.2, 8.0)
VIEWER_CURLED_FINGERS = ((11.2, 23.4, 26.2, 29.0, 2.8), (10.6, 18.6, 27.2, 24.4, 2.9), (10.2, 13.8, 27.8, 19.8, 3.0))
VIEWER_THUMB = ((3.6, 15.2), (12.6, 18.8), 6.0)
VIEWER_FINGER_BASE = (7.4, 6.0, 20.6, 17.2)
VIEWER_FINGERTIP = (5.2, 0.4, 19.2, 14.4)
VIEWER_FINGERTIP_SHADE = (226, 230, 238)
VIEWER_FINGERTIP_HIGHLIGHT = (238, 241, 246)

DOCUMENT_STYLES = {"doc": ("DOC", (43, 111, 224)), "pdf": ("PDF", (222, 64, 46)), "xls": ("XLS", (24, 150, 86)),
                   "ppt": ("PPT", (232, 118, 30))}
DOCUMENT_LINE = (206, 210, 218)
DOCUMENT_TITLE = (64, 68, 78)
DOCUMENT_FOLD = (222, 226, 232)
DOCUMENT_LINE_WIDTHS = (0.84, 0.76, 0.88, 0.68, 0.82, 0.58, 0.74)

STOPWATCH_FACE = (252, 252, 250)
STOPWATCH_TICK = (70, 74, 84)
STOPWATCH_BUTTON = (92, 96, 108)
STOPWATCH_SHADOW_OPACITY = 0.35

# ---------------------------------------------------------------- pantalla del celular
STATUS_TIME = "9:41"
PROFILE_SLIDE_SECONDS = 0.18
TAP_APPROACH_SECONDS = 0.32
TAP_LEAVE_SECONDS = 0.24
TAP_RIPPLE_SECONDS = 0.30
HAND_HEIGHT_ON_SCREEN = 120
RESULT_ROW_TARGET = (300, 196)
GRID_GAP = 3
GRID_COLUMNS = 3
GRID_TILE_HEIGHT_RATIO = 4 / 3
PROFILE_PHOTO_SIZE = 240
REEL_PROGRESS_SECONDS = 4.0
TILE_BACKGROUNDS = ((26, 30, 44), (44, 22, 30), (20, 40, 36), (38, 32, 20), (30, 24, 48), (16, 34, 52),
                    (48, 28, 18), (22, 22, 26))
SCREEN_SIDE_MARGIN = 24
AVATAR_POSITION = (24, 126)
AVATAR_DIAMETER = 150
STATS_CENTERS_X = (262, 378, 494)
STATS_NUMBER_TOP = 154
STATS_LABEL_TOP = 194
STAT_LABELS = (("publicación", "publicaciones"), ("seguidor", "seguidores"), ("seguido", "seguidos"))
NAME_TOP = 296
BIO_TOP = 328
BIO_LINE_HEIGHT = 29
BIO_FONT_SIZE = 21
BUTTON_HEIGHT = 50
BUTTONS_GAP_ABOVE = 20
TABS_GAP_ABOVE = 22
TABS_HEIGHT = 48
PROFILE_REQUIRED_KEYS = ("usuario", "nombre", "bio")


# ---------------------------------------------------------------- manitos

class _GlovePainter:
    """Dibuja una manito por partes en alta resolución: cada parte lleva su propio borde negro, así los dedos se
    ven separados (y no como una sola mancha)."""

    def __init__(self, grid, height):
        self.unit = height / grid[1]
        self.scale = HAND_SUPERSAMPLING
        self.size = (int(grid[0] * self.unit + 2 * HAND_MARGIN), int(grid[1] * self.unit + 2 * HAND_MARGIN))
        self.image = Image.new("RGBA", (self.size[0] * self.scale, self.size[1] * self.scale), (0, 0, 0, 0))
        self.draw = ImageDraw.Draw(self.image)
        self.stroke = HAND_STROKE_UNITS * self.unit * self.scale

    def to_pixels(self, x, y):
        """Punto en unidades de dibujo → píxeles de la imagen final (sin la sombra)."""
        return HAND_MARGIN + x * self.unit, HAND_MARGIN + y * self.unit

    def _point(self, x, y):
        pixel_x, pixel_y = self.to_pixels(x, y)
        return pixel_x * self.scale, pixel_y * self.scale

    def _box(self, x0, y0, x1, y1, grow=0.0):
        left, top = self._point(x0, y0)
        right, bottom = self._point(x1, y1)
        return [left - grow, top - grow, right + grow, bottom + grow]

    def rounded(self, x0, y0, x1, y1, radius, fill=WHITE):
        radius_px = radius * self.unit * self.scale
        self.draw.rounded_rectangle(self._box(x0, y0, x1, y1, self.stroke), radius=radius_px + self.stroke, fill=INK)
        self.draw.rounded_rectangle(self._box(x0, y0, x1, y1), radius=radius_px, fill=fill)

    def ellipse(self, box, fill=WHITE):
        self.draw.ellipse(self._box(*box, self.stroke), fill=INK)
        self.draw.ellipse(self._box(*box), fill=fill)

    def capsule(self, start, end, width, fill=WHITE):
        for color, extra in ((INK, 2 * self.stroke), (fill, 0.0)):
            line_width = width * self.unit * self.scale + extra
            self.draw.line([self._point(*start), self._point(*end)], fill=color, width=int(line_width))
            for x, y in (start, end):
                center_x, center_y = self._point(x, y)
                self.draw.ellipse([center_x - line_width / 2, center_y - line_width / 2, center_x + line_width / 2,
                                   center_y + line_width / 2], fill=color)

    def patch(self, x0, y0, x1, y1, bottom_radius, fill=WHITE):
        """Relleno sin borde: tapa los bordes de las partes que quedan adentro de la palma."""
        box = self._box(x0, y0, x1, y1)
        radius_px = bottom_radius * self.unit * self.scale
        self.draw.rounded_rectangle(box, radius=radius_px, fill=fill)
        self.draw.rectangle([box[0], box[1], box[2], box[3] - radius_px], fill=fill)

    def arc(self, box, start_deg, end_deg, width_units, fill=INK):
        self.draw.arc(self._box(*box), start_deg, end_deg, fill=fill, width=max(1, int(width_units * self.unit * self.scale)))

    def finish(self):
        hand = self.image.resize(self.size, Image.Resampling.LANCZOS)
        result = Image.new("RGBA", (self.size[0] + 12, self.size[1] + 12), (0, 0, 0, 0))
        shadow = Image.new("RGBA", self.size, (0, 0, 0, 255))
        shadow.putalpha(hand.getchannel("A").filter(ImageFilter.GaussianBlur(6))
                        .point(lambda value: int(value * HAND_SHADOW_OPACITY)))
        result.alpha_composite(shadow, HAND_SHADOW_OFFSET)
        result.alpha_composite(hand, (0, 0))
        return result


@lru_cache(maxsize=8)
def make_hand_pointer(height=170):
    """Manito blanca con borde negro y el índice estirado (como al tocar un link), con los otros tres dedos
    doblados y el pulgar bien separados. Devuelve (imagen, punta del dedo)."""
    painter = _GlovePainter(POINTER_GRID, height)
    painter.rounded(*POINTER_PALM)
    for finger in reversed(POINTER_FOLDED_FINGERS):
        painter.rounded(*finger)
    painter.rounded(*POINTER_INDEX)
    palm_left, _, palm_right, palm_bottom, palm_radius = POINTER_PALM
    painter.patch(palm_left, POINTER_FINGER_BASE_Y, palm_right, palm_bottom, palm_radius)
    painter.capsule(*POINTER_THUMB)
    tip = painter.to_pixels((POINTER_INDEX[0] + POINTER_INDEX[2]) / 2, POINTER_INDEX[1] + 0.6)
    return painter.finish(), tip


@lru_cache(maxsize=16)
def make_hand_pointing_at_viewer(height=200):
    """Manito blanca que te señala a vos (el índice viene hacia la cámara). Devuelve (imagen, centro de la yema)."""
    painter = _GlovePainter(VIEWER_GRID, height)
    painter.rounded(*VIEWER_FIST)
    for finger in VIEWER_CURLED_FINGERS:
        painter.rounded(*finger)
    painter.capsule(*VIEWER_THUMB)
    painter.ellipse(VIEWER_FINGER_BASE)
    painter.ellipse(VIEWER_FINGERTIP)
    tip_left, tip_top, tip_right, tip_bottom = VIEWER_FINGERTIP
    shade = (tip_left + (tip_right - tip_left) * 0.34, tip_top + (tip_bottom - tip_top) * 0.40, tip_right - 0.9,
             tip_bottom - 0.9)
    painter.draw.ellipse(painter._box(*shade), fill=VIEWER_FINGERTIP_SHADE)
    painter.draw.ellipse(painter._box(tip_left + 0.9, tip_top + 0.9, tip_right - 2.2, tip_bottom - 2.2), fill=WHITE)
    highlight_left, highlight_top = tip_left + 2.2, tip_top + 2.0
    painter.draw.ellipse(painter._box(highlight_left, highlight_top, highlight_left + 2.6, highlight_top + 1.8),
                         fill=VIEWER_FINGERTIP_HIGHLIGHT)
    tip = painter.to_pixels((tip_left + tip_right) / 2, (tip_top + tip_bottom) / 2)
    return painter.finish(), tip


# ---------------------------------------------------------------- documentos, botón «Seguir» y cronómetro

@lru_cache(maxsize=16)
def make_document(kind, width=250):
    """Hoja de un documento (DOC, PDF, XLS o PPT) con renglones, tabla o gráfico, sin textos reales."""
    label, color = DOCUMENT_STYLES[kind]
    height = int(width * 1.3)
    fold = int(width * 0.2)
    page = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(page)
    draw.polygon([(0, 0), (width - fold, 0), (width, fold), (width, height), (0, height)], fill=WHITE)
    draw.polygon([(width - fold, 0), (width - fold, fold), (width, fold)], fill=DOCUMENT_FOLD)
    badge = (18, 18, 18 + int(width * 0.34), 18 + int(width * 0.16))
    draw.rounded_rectangle(badge, radius=8, fill=color)
    font = load_font(FONT_UI_BOLD, int(width * 0.1))
    ascent, descent = font.getmetrics()
    draw.text(((badge[0] + badge[2] - font.getlength(label)) / 2, (badge[1] + badge[3] - ascent - descent) / 2), label,
              font=font, fill=WHITE)
    title_top = int(width * 0.42)
    draw.rounded_rectangle((18, title_top, int(width * 0.78), title_top + int(width * 0.06)), radius=4, fill=DOCUMENT_TITLE)
    body_top = title_top + int(width * 0.13)
    if kind == "xls":
        cell_height = int(width * 0.085)
        for row in range(5):
            for column in range(3):
                x0 = 18 + column * (width - 36) / 3
                box = (x0, body_top + row * cell_height, x0 + (width - 36) / 3, body_top + (row + 1) * cell_height)
                fill = tuple(int(channel * 0.25 + 255 * 0.75) for channel in color) if row == 0 else WHITE
                draw.rectangle(box, fill=fill, outline=DOCUMENT_LINE, width=2)
    elif kind == "ppt":
        for index, ratio in enumerate((0.45, 0.7, 0.55, 0.9)):
            bar_width = (width - 60) / 4
            x0 = 24 + index * (bar_width + 6)
            draw.rounded_rectangle((x0, height - 26 - (height - body_top - 40) * ratio, x0 + bar_width, height - 26),
                                   radius=4, fill=color)
    else:
        for index, ratio in enumerate(DOCUMENT_LINE_WIDTHS):
            y = body_top + index * int(width * 0.075)
            draw.rounded_rectangle((18, y, 18 + (width - 36) * ratio, y + int(width * 0.035)), radius=3, fill=DOCUMENT_LINE)
    return with_shadow(page, 10, blur=14, opacity=0.35, offset_y=8)


@lru_cache(maxsize=16)
def make_follow_button(width, height, following=False, pressed=False):
    """Botón azul «Seguir» (o gris «Siguiendo» después de tocarlo), con sombra."""
    background = SOCIAL_LIGHT_GREY if following else (FOLLOW_BLUE_PRESSED if pressed else FOLLOW_BLUE)
    label = "Siguiendo" if following else "Seguir"
    radius = int(height * 0.26)
    button = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    button.paste(Image.new("RGBA", (width, height), background + (255,)), (0, 0), rounded_mask((width, height), radius))
    font = load_font(FONT_UI_SEMIBOLD, int(height * 0.42))
    ascent, descent = font.getmetrics()
    ImageDraw.Draw(button).text(((width - font.getlength(label)) / 2, (height - ascent - descent) / 2 - height * 0.02),
                                label, font=font, fill=INK if following else WHITE)
    return with_shadow(button, radius, blur=16, opacity=0.30, offset_y=8)


@lru_cache(maxsize=4)
def make_stopwatch(diameter=280):
    """Cronómetro sin aguja (la aguja la dibuja la animación): borde negro, aro amarillo, rayitas, botón arriba y
    botoncito al costado. Devuelve (imagen, centro de la esfera, radio de la esfera)."""
    scale = SUPERSAMPLING
    margin = int(diameter * 0.12)
    crown = int(diameter * 0.2)
    size = (diameter + 2 * margin, diameter + 2 * margin + crown)
    center_x, center_y = size[0] / 2, margin + crown + diameter / 2
    radius = diameter / 2

    def scaled(*values):
        return [value * scale for value in values]

    large = Image.new("RGBA", (size[0] * scale, size[1] * scale), (0, 0, 0, 0))
    shadow = Image.new("L", large.size, 0)
    ImageDraw.Draw(shadow).ellipse(scaled(center_x - radius, center_y - radius + diameter * 0.05, center_x + radius,
                                          center_y + radius + diameter * 0.05), fill=int(255 * STOPWATCH_SHADOW_OPACITY))
    large.paste(Image.new("RGBA", large.size, (0, 0, 0, 255)), (0, 0), shadow.filter(ImageFilter.GaussianBlur(10 * scale)))
    draw = ImageDraw.Draw(large)
    side_x, side_y = center_x + radius * 0.80, center_y - radius * 0.80
    draw.ellipse(scaled(side_x - diameter * 0.075, side_y - diameter * 0.075, side_x + diameter * 0.075,
                        side_y + diameter * 0.075), fill=INK)
    draw.rounded_rectangle(scaled(center_x - diameter * 0.06, center_y - radius - crown * 0.62, center_x + diameter * 0.06,
                                  center_y - radius + 6), radius=4 * scale, fill=INK)
    button = (center_x - diameter * 0.14, center_y - radius - crown, center_x + diameter * 0.14,
              center_y - radius - crown * 0.5)
    draw.rounded_rectangle(scaled(*button), radius=diameter * 0.05 * scale, fill=INK)
    draw.rounded_rectangle(scaled(button[0] + 5, button[1] + 5, button[2] - 5, button[3] - 5),
                           radius=diameter * 0.035 * scale, fill=STOPWATCH_BUTTON)
    draw.ellipse(scaled(center_x - radius, center_y - radius, center_x + radius, center_y + radius), fill=INK)
    rim = radius - diameter * 0.045
    draw.ellipse(scaled(center_x - rim, center_y - rim, center_x + rim, center_y + rim), fill=YELLOW)
    face = rim - diameter * 0.05
    draw.ellipse(scaled(center_x - face, center_y - face, center_x + face, center_y + face), fill=STOPWATCH_FACE)
    for index in range(60):
        angle = 2 * math.pi * index / 60
        major = index % 5 == 0
        outer = face - diameter * 0.03
        inner = outer - (diameter * 0.08 if major else diameter * 0.035)
        draw.line([tuple(scaled(center_x + outer * math.sin(angle), center_y - outer * math.cos(angle))),
                   tuple(scaled(center_x + inner * math.sin(angle), center_y - inner * math.cos(angle)))],
                  fill=STOPWATCH_TICK, width=max(1, int(diameter * (0.018 if major else 0.007) * scale)))
    return large.resize(size, Image.Resampling.LANCZOS), (center_x, center_y), face


def draw_stopwatch_hand(image, center, face_radius, angle_deg, sweep_deg=0.0):
    """Aguja roja del cronómetro (0° = las 12, en el sentido del reloj) con una estela amarilla detrás que muestra
    lo rápido que gira."""
    center_x, center_y = center
    if sweep_deg > 1:
        trail = Image.new("RGBA", image.size, (0, 0, 0, 0))
        trail_draw = ImageDraw.Draw(trail)
        slices = 10
        box = (center_x - face_radius * 0.9, center_y - face_radius * 0.9, center_x + face_radius * 0.9,
               center_y + face_radius * 0.9)
        for index in range(slices):
            end = angle_deg - sweep_deg * index / slices
            start = angle_deg - sweep_deg * (index + 1) / slices
            alpha = int(150 * (1 - index / slices) ** 1.6)
            trail_draw.pieslice(box, start - 90, end - 90, fill=YELLOW + (alpha,))
        image.alpha_composite(trail)
    draw = ImageDraw.Draw(image)
    radians = math.radians(angle_deg)
    tip = (center_x + face_radius * 0.82 * math.sin(radians), center_y - face_radius * 0.82 * math.cos(radians))
    tail = (center_x - face_radius * 0.18 * math.sin(radians), center_y + face_radius * 0.18 * math.cos(radians))
    draw.line([tail, tip], fill=RED, width=max(3, int(face_radius * 0.05)))
    cap = face_radius * 0.09
    draw.ellipse((center_x - cap, center_y - cap, center_x + cap, center_y + cap), fill=INK)
    draw.ellipse((center_x - cap * 0.45, center_y - cap * 0.45, center_x + cap * 0.45, center_y + cap * 0.45), fill=RED)


def circle_photo(image, diameter):
    photo = image.convert("RGB").resize((diameter, diameter), Image.Resampling.LANCZOS)
    mask = Image.new("L", (diameter * SUPERSAMPLING, diameter * SUPERSAMPLING), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, diameter * SUPERSAMPLING - 1, diameter * SUPERSAMPLING - 1], fill=255)
    result = Image.new("RGBA", (diameter, diameter), (0, 0, 0, 0))
    result.paste(photo, (0, 0), mask.resize((diameter, diameter), Image.Resampling.LANCZOS))
    return result


def _centered_text(draw, box, text, font, fill):
    ascent, descent = font.getmetrics()
    draw.text(((box[0] + box[2] - font.getlength(text)) / 2, (box[1] + box[3] - ascent - descent) / 2), text,
              font=font, fill=fill)


def _reel_icon(draw, x, y, size, color):
    """Iconito de reel: cuadrado redondeado con un triángulo de «play»."""
    draw.rounded_rectangle((x, y, x + size, y + size), radius=size * 0.28, outline=color, width=3)
    draw.polygon([(x + size * 0.38, y + size * 0.3), (x + size * 0.38, y + size * 0.7), (x + size * 0.72, y + size * 0.5)],
                 fill=color)


def _bell_icon(draw, x, y, size, color):
    """Campanita de notificaciones (solo el contorno)."""
    draw.arc((x + size * 0.2, y, x + size * 0.8, y + size * 0.62), 180, 360, fill=color, width=3)
    draw.line([(x + size * 0.2, y + size * 0.31), (x + size * 0.13, y + size * 0.74)], fill=color, width=3)
    draw.line([(x + size * 0.8, y + size * 0.31), (x + size * 0.87, y + size * 0.74)], fill=color, width=3)
    draw.line([(x + size * 0.04, y + size * 0.76), (x + size * 0.96, y + size * 0.76)], fill=color, width=3)
    draw.arc((x + size * 0.38, y + size * 0.72, x + size * 0.62, y + size * 0.96), 0, 180, fill=color, width=3)


def _add_person_icon(draw, box, color):
    """Persona con un «+» (el botón chiquito al lado de «Mensaje»)."""
    center_x, center_y = (box[0] + box[2]) / 2 - 3, (box[1] + box[3]) / 2
    draw.ellipse((center_x - 8, center_y - 13, center_x + 2, center_y - 3), outline=color, width=2)
    draw.arc((center_x - 14, center_y - 1, center_x + 8, center_y + 21), 180, 360, fill=color, width=2)
    draw.line([(center_x + 9, center_y - 6), (center_x + 17, center_y - 6)], fill=color, width=2)
    draw.line([(center_x + 13, center_y - 10), (center_x + 13, center_y - 2)], fill=color, width=2)


def _fit_heavy(text, max_width, max_size):
    size = max_size
    while size > 12 and load_font(FONT_HEAVY, size).getlength(text) > max_width:
        size -= 2
    return load_font(FONT_HEAVY, size)


def format_count(value):
    """Un número como lo muestra Instagram en castellano: 7, 1.234, 12,5 mil, 1,2 M."""
    if value < 10_000:
        return f"{value:,}".replace(",", ".")
    if value < 1_000_000:
        return f"{value / 1000:.1f}".rstrip("0").rstrip(".").replace(".", ",") + " mil"
    return f"{value / 1_000_000:.1f}".rstrip("0").rstrip(".").replace(".", ",") + " M"


# ---------------------------------------------------------------- perfil de Instagram

@dataclass(frozen=True)
class InstagramProfile:
    """Un perfil de Instagram tal como se ve: usuario, nombre, renglones de la bio, números y foto."""
    handle: str
    name: str
    bio_lines: tuple
    posts: int = 0
    followers: int = 0
    following: int = 0
    photo_path: str = None


def load_instagram_profile(json_path):
    """Lee un perfil guardado (por ejemplo assets/guido/instagram/profile.json, con claves en castellano: usuario,
    nombre, bio, publicaciones, seguidores, seguidos y foto, relativa al json)."""
    try:
        with open(json_path, encoding="utf-8") as profile_file:
            data = json.load(profile_file)
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"ui_elements.load_instagram_profile: no se pudo leer el perfil «{json_path}»") from error
    missing = [key for key in PROFILE_REQUIRED_KEYS if key not in data]
    if missing:
        raise ValueError(f"ui_elements.load_instagram_profile: a «{json_path}» le faltan las claves {missing}")
    photo = data.get("foto")
    return InstagramProfile(handle=data["usuario"], name=data["nombre"], bio_lines=tuple(data["bio"]),
                            posts=int(data.get("publicaciones", 0)), followers=int(data.get("seguidores", 0)),
                            following=int(data.get("seguidos", 0)),
                            photo_path=os.path.join(os.path.dirname(os.path.abspath(json_path)), photo) if photo else None)


@dataclass(frozen=True)
class ScreenTheme:
    """Colores de la interfaz del celular."""
    background: tuple
    text: tuple
    secondary_text: tuple
    field: tuple
    divider: tuple


SCREEN_THEMES = {
    "claro": ScreenTheme(WHITE, INK, SOCIAL_GREY_TEXT, SOCIAL_LIGHT_GREY, SOCIAL_DIVIDER),
    "oscuro": ScreenTheme(SOCIAL_DARK_BACKGROUND, SOCIAL_DARK_TEXT, SOCIAL_DARK_GREY_TEXT, SOCIAL_DARK_FIELD,
                          SOCIAL_DARK_DIVIDER),
}


@dataclass(frozen=True)
class ProfileFlowTimes:
    """Momentos del recorrido (en segundos del video)."""
    typing_start: float
    typing_end: float
    result_show: float
    result_tap: float
    profile_in: float
    reel_tap: float
    reel_open_end: float


class ProfileFlowScreen:
    """Pantalla del celular: buscador → perfil → reel abierto con tu video (que sigue sonando y moviéndose).

    profile es un InstagramProfile (los datos reales: ver load_instagram_profile). La grilla muestra este reel
    primero y, si pasás tile_titles, más publicaciones de texto después.
    """

    def __init__(self, profile, cover_lines, caption, times, theme="claro", tile_titles=()):
        if theme not in SCREEN_THEMES:
            raise ValueError(f"ProfileFlowScreen: tema «{theme}» desconocido; usá uno de {sorted(SCREEN_THEMES)}")
        self.profile = profile
        self.cover_lines = cover_lines
        self.caption = caption
        self.times = times
        self.theme = SCREEN_THEMES[theme]
        self.tile_titles = tuple(tile_titles)
        self.size = PHONE_SCREEN_SIZE
        bio_font = load_font(FONT_UI, BIO_FONT_SIZE)
        self.bio_rows = [row for line in profile.bio_lines
                         for row in wrap_text_with_emoji(line, bio_font, self.size[0] - 2 * SCREEN_SIDE_MARGIN)]
        self.buttons_top = BIO_TOP + len(self.bio_rows) * BIO_LINE_HEIGHT + BUTTONS_GAP_ABOVE
        self.tabs_top = self.buttons_top + BUTTON_HEIGHT + TABS_GAP_ABOVE
        self.grid_top = self.tabs_top + TABS_HEIGHT
        tile_width = (self.size[0] - GRID_GAP * (GRID_COLUMNS - 1)) // GRID_COLUMNS
        self.tile_size = (tile_width, int(tile_width * GRID_TILE_HEIGHT_RATIO))
        self.first_tile_box = (0, self.grid_top, tile_width, self.grid_top + self.tile_size[1])
        self._photo = None
        self._thumbnail = None
        self._text_tiles = {}

    def _profile_photo(self, context):
        """La foto de perfil real si hay; si no, un cuadro de tu video alrededor de los ojos."""
        if self._photo is None:
            if self.profile.photo_path:
                try:
                    with Image.open(self.profile.photo_path) as photo:
                        source = photo.convert("RGB")
                except OSError as error:
                    raise RuntimeError("ProfileFlowScreen: no se pudo abrir la foto de perfil "
                                       f"«{self.profile.photo_path}»") from error
                side = min(source.size)
                left, top = (source.width - side) // 2, (source.height - side) // 2
                source = source.crop((left, top, left + side, top + side))
            else:
                eye_x, eye_y = context.eye_center
                side = 440
                source = context.display.crop((int(eye_x - side / 2), int(eye_y - side * 0.42), int(eye_x + side / 2),
                                               int(eye_y + side * 0.58)))
            self._photo = source.resize((PROFILE_PHOTO_SIZE, PROFILE_PHOTO_SIZE), Image.Resampling.LANCZOS)
        return self._photo

    @property
    def thumbnail_time(self):
        """Desde cuándo se ve la grilla del perfil: de ese momento sale la miniatura del reel (ver prime)."""
        return self.times.profile_in

    def prime(self, reel_frame, context=None):
        """Arma la miniatura del reel con la pantalla de thumbnail_time y, si el perfil no trae foto, la foto de
        respaldo con el cuadro y los ojos de context, antes de dibujar: así no dependen de qué cuadro se dibuja primero
        (en el render en paralelo cada proceso empieza por otro)."""
        self._thumbnail = None
        self._reel_thumbnail(reel_frame)
        if context is not None:
            self._photo = None
            self._profile_photo(context)

    def _reel_thumbnail(self, reel_frame):
        """Miniatura del reel en la grilla: un cuadro de tu video con el texto de tapa."""
        if self._thumbnail is None:
            cover = crop_center(reel_frame, self.tile_size[0] / self.tile_size[1], reel_frame.height * 0.42)
            cover = cover.resize(self.tile_size, Image.Resampling.LANCZOS).convert("RGB")
            draw = ImageDraw.Draw(cover)
            for index, (text, color) in enumerate(self.cover_lines):
                font = _fit_heavy(text.upper(), self.tile_size[0] - 20, 34)
                x = (self.tile_size[0] - font.getlength(text.upper())) / 2
                draw.text((x, 30 + index * 38), text.upper(), font=font, fill=color, stroke_width=3, stroke_fill=INK)
            _reel_icon(draw, self.tile_size[0] - 34, 10, 24, WHITE)
            self._thumbnail = cover
        return self._thumbnail

    def _text_tile(self, index):
        if index not in self._text_tiles:
            width, height = self.tile_size
            tile = Image.new("RGB", (width, height), TILE_BACKGROUNDS[index % len(TILE_BACKGROUNDS)])
            draw = ImageDraw.Draw(tile)
            words = self.tile_titles[index % len(self.tile_titles)].upper().split()
            lines = [" ".join(words[:1]), " ".join(words[1:])] if len(words) > 1 else words
            fonts = [_fit_heavy(line, width - 24, 40) for line in lines if line]
            total = sum(font.size * 1.05 for font in fonts)
            y = (height - total) / 2
            for line_index, (line, font) in enumerate(zip([line for line in lines if line], fonts)):
                color = YELLOW if line_index == len(fonts) - 1 else WHITE
                draw.text(((width - font.getlength(line)) / 2, y), line, font=font, fill=color)
                y += font.size * 1.05
            _reel_icon(draw, width - 34, 10, 24, WHITE)
            self._text_tiles[index] = tile
        return self._text_tiles[index]

    def _status_bar(self, draw, color):
        draw.text((40, 16), STATUS_TIME, font=load_font(FONT_UI_SEMIBOLD, 26), fill=color)
        for index, bar_height in enumerate((8, 12, 16, 20)):
            draw.rectangle((418 + index * 8, 40 - bar_height, 423 + index * 8, 40), fill=color)
        draw.rounded_rectangle((462, 22, 506, 42), radius=5, outline=color, width=2)
        draw.rounded_rectangle((466, 26, 496, 38), radius=3, fill=color)

    def _search(self, context, time):
        theme = self.theme
        screen = Image.new("RGB", self.size, theme.background)
        draw = ImageDraw.Draw(screen)
        self._status_bar(draw, theme.text)
        draw.rounded_rectangle((20, 70, 540, 126), radius=12, fill=theme.field)
        draw.ellipse((36, 84, 58, 106), outline=theme.secondary_text, width=3)
        draw.line([(55, 103), (64, 112)], fill=theme.secondary_text, width=3)
        times = self.times
        handle = self.profile.handle
        typed = int(len(handle) * clamp01((time - times.typing_start) / max(1e-6, times.typing_end - times.typing_start)))
        font = load_font(FONT_UI, 30)
        if typed == 0:
            draw.text((76, 78), "Buscar", font=font, fill=theme.secondary_text)
        else:
            draw.text((76, 78), handle[:typed], font=font, fill=theme.text)
        if int(time * 4) % 2 == 0:
            caret_x = 78 + font.getlength(handle[:typed])
            draw.line([(caret_x, 84), (caret_x, 112)], fill=FOLLOW_BLUE, width=2)
        if time >= times.result_show:
            if times.result_tap <= time < times.result_tap + 0.15:
                draw.rectangle((0, 146, self.size[0], 240), fill=theme.field)
            photo = circle_photo(self._profile_photo(context), 76)
            screen.paste(photo, (24, 156), photo)
            draw.text((116, 158), handle, font=load_font(FONT_UI_SEMIBOLD, 28), fill=theme.text)
            draw.text((116, 196), self.profile.name, font=load_font(FONT_UI, 24), fill=theme.secondary_text)
        return screen

    def _header(self, screen, draw, context):
        """Barra de arriba, foto, números, nombre y bio (con los emojis a color)."""
        theme = self.theme
        profile = self.profile
        draw.line([(36, 80), (24, 94), (36, 108)], fill=theme.text, width=4)
        draw.text((58, 72), profile.handle, font=load_font(FONT_UI_BOLD, 30), fill=theme.text)
        _bell_icon(draw, 448, 78, 30, theme.text)
        for offset in (-11, 0, 11):
            draw.ellipse((515 + offset - 3, 91, 515 + offset + 3, 97), fill=theme.text)
        photo = circle_photo(self._profile_photo(context), AVATAR_DIAMETER)
        screen.paste(photo, AVATAR_POSITION, photo)
        number_font, label_font = load_font(FONT_UI_BOLD, 28), load_font(FONT_UI, 20)
        for center_x, value, (singular, plural) in zip(STATS_CENTERS_X, (profile.posts, profile.followers,
                                                                          profile.following), STAT_LABELS):
            number, label = format_count(value), singular if value == 1 else plural
            draw.text((center_x - number_font.getlength(number) / 2, STATS_NUMBER_TOP), number, font=number_font,
                      fill=theme.text)
            draw.text((center_x - label_font.getlength(label) / 2, STATS_LABEL_TOP), label, font=label_font,
                      fill=theme.text)
        draw.text((SCREEN_SIDE_MARGIN, NAME_TOP), profile.name, font=load_font(FONT_UI_SEMIBOLD, 22), fill=theme.text)
        bio_font = load_font(FONT_UI, BIO_FONT_SIZE)
        for index, row in enumerate(self.bio_rows):
            draw_text_with_emoji(screen, (SCREEN_SIDE_MARGIN, BIO_TOP + index * BIO_LINE_HEIGHT), row, bio_font,
                                 theme.text)

    def _buttons_and_tabs(self, draw):
        theme = self.theme
        top, bottom = self.buttons_top, self.buttons_top + BUTTON_HEIGHT
        follow_box, message_box, add_box = (24, top, 254, bottom), (262, top, 486, bottom), (494, top, 536, bottom)
        button_font = load_font(FONT_UI_SEMIBOLD, 22)
        draw.rounded_rectangle(follow_box, radius=10, fill=FOLLOW_BLUE)
        _centered_text(draw, follow_box, "Seguir", button_font, WHITE)
        draw.rounded_rectangle(message_box, radius=10, fill=theme.field)
        _centered_text(draw, message_box, "Mensaje", button_font, theme.text)
        draw.rounded_rectangle(add_box, radius=10, fill=theme.field)
        _add_person_icon(draw, add_box, theme.text)
        icon_top = self.tabs_top + 8
        for column in range(3):
            for row in range(3):
                x, y = 82 + column * 10, icon_top + row * 10
                draw.rectangle((x, y, x + 7, y + 7), fill=theme.text)
        _reel_icon(draw, 266, icon_top - 1, 28, theme.secondary_text)
        draw.rounded_rectangle((452, icon_top - 2, 482, icon_top + 28), radius=7, outline=theme.secondary_text, width=3)
        draw.ellipse((461, icon_top + 4, 473, icon_top + 16), outline=theme.secondary_text, width=2)
        draw.arc((456, icon_top + 16, 478, icon_top + 34), 200, 340, fill=theme.secondary_text, width=2)
        line_y = self.grid_top - 4
        draw.line([(0, line_y), (self.size[0], line_y)], fill=theme.divider, width=1)
        draw.line([(0, line_y), (self.tile_size[0], line_y)], fill=theme.text, width=3)

    def _profile(self, context, time, reel_frame):
        screen = Image.new("RGB", self.size, self.theme.background)
        draw = ImageDraw.Draw(screen)
        self._status_bar(draw, self.theme.text)
        self._header(screen, draw, context)
        self._buttons_and_tabs(draw)
        for index in range(1 + len(self.tile_titles)):
            column, row = index % GRID_COLUMNS, index // GRID_COLUMNS
            x = column * (self.tile_size[0] + GRID_GAP)
            y = self.grid_top + row * (self.tile_size[1] + GRID_GAP)
            if y >= self.size[1]:
                break
            tile = self._reel_thumbnail(reel_frame) if index == 0 else self._text_tile(index - 1)
            screen.paste(tile, (x, y))
        if self.times.reel_tap <= time < self.times.reel_tap + 0.1:
            shade = Image.new("RGBA", self.tile_size, (0, 0, 0, 70))
            screen.paste(shade, self.first_tile_box[:2], shade)
        return screen

    def _opening(self, context, time, reel_frame):
        """El reel tocado crece desde su lugar en la grilla hasta ocupar toda la pantalla."""
        times = self.times
        start = times.reel_tap + 0.04
        progress = ease_in_out_cubic(clamp01((time - start) / max(1e-6, times.reel_open_end - start)))
        screen = self._profile(context, time, reel_frame)
        screen = Image.blend(screen, Image.new("RGB", self.size, (0, 0, 0)), 0.6 * progress)
        target = (0, 0, self.size[0], self.size[1])
        box = [lerp(origin, end, progress) for origin, end in zip(self.first_tile_box, target)]
        width, height = max(1, int(box[2] - box[0])), max(1, int(box[3] - box[1]))
        content = crop_center(reel_frame, width / height, reel_frame.height * 0.45).resize((width, height),
                                                                                         Image.Resampling.BILINEAR)
        screen.paste(content, (int(box[0]), int(box[1])))
        return screen

    def _reel(self, context, time, reel_frame):
        """Tu video reproduciéndose como reel, con los botones de la interfaz encima."""
        screen = reel_frame.convert("RGBA")
        width, height = self.size
        shade = np.zeros((height, width, 4), np.uint8)
        fade = np.clip((np.arange(height) - (height - 360)) / 360, 0, 1) * 170
        shade[..., 3] = fade.astype(np.uint8)[:, None]
        screen.alpha_composite(Image.fromarray(shade, "RGBA"))
        draw = ImageDraw.Draw(screen)
        draw.text((24, 66), "Reels", font=load_font(FONT_UI_BOLD, 32), fill=WHITE, stroke_width=1, stroke_fill=(0, 0, 0))
        icon_x = width - 56
        heart = [(icon_x + 16 * math.sin(t) ** 3 * 1.1, 780 - (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t)
                                                             - math.cos(4 * t)) * 1.1) for t in np.linspace(0, 2 * math.pi, 60)]
        draw.line(heart + [heart[0]], fill=WHITE, width=4)
        draw.ellipse((icon_x - 18, 852, icon_x + 18, 886), outline=WHITE, width=4)
        draw.polygon([(icon_x - 14, 880), (icon_x - 20, 894), (icon_x - 4, 886)], fill=WHITE)
        draw.polygon([(icon_x - 20, 950), (icon_x + 20, 934), (icon_x + 4, 974), (icon_x - 2, 958)], outline=WHITE, width=4)
        for offset in (-12, 0, 12):
            draw.ellipse((icon_x + offset - 4, 1034, icon_x + offset + 4, 1042), fill=WHITE)
        photo = circle_photo(self._profile_photo(context), 56)
        screen.alpha_composite(photo, (24, 1052))
        handle_font = load_font(FONT_UI_SEMIBOLD, 26)
        draw.text((92, 1060), self.profile.handle, font=handle_font, fill=WHITE)
        button_left = 104 + handle_font.getlength(self.profile.handle)
        draw.rounded_rectangle((button_left, 1058, button_left + 96, 1096), radius=8, outline=WHITE, width=2)
        _centered_text(draw, (button_left, 1058, button_left + 96, 1096), "Seguir", load_font(FONT_UI_SEMIBOLD, 22), WHITE)
        draw.text((24, 1118), self.caption, font=load_font(FONT_UI, 23), fill=WHITE)
        progress = clamp01((time - self.times.reel_open_end) / REEL_PROGRESS_SECONDS)
        draw.line([(0, height - 6), (width, height - 6)], fill=(255, 255, 255, 90), width=4)
        draw.line([(0, height - 6), (width * progress, height - 6)], fill=WHITE, width=4)
        return screen.convert("RGB")

    def _hand(self, screen, time, tap_time, target):
        start, end = tap_time - TAP_APPROACH_SECONDS, tap_time + TAP_LEAVE_SECONDS
        if not start <= time <= end:
            return
        if 0 <= time - tap_time < TAP_RIPPLE_SECONDS:
            ripple = Image.new("RGBA", self.size, (0, 0, 0, 0))
            progress = (time - tap_time) / TAP_RIPPLE_SECONDS
            radius = 14 + 70 * ease_out_cubic(progress)
            ImageDraw.Draw(ripple).ellipse((target[0] - radius, target[1] - radius, target[0] + radius, target[1] + radius),
                                           fill=(120, 120, 130, int(90 * (1 - progress))))
            screen.paste(ripple, (0, 0), ripple)
        hand, (tip_x, tip_y) = make_pixel_hand(HAND_HEIGHT_ON_SCREEN)
        if time < tap_time:
            progress = ease_out_cubic((time - start) / TAP_APPROACH_SECONDS)
            x, y = lerp(target[0] + 170, target[0], progress), lerp(target[1] + 420, target[1], progress)
            scale = 1.0
        else:
            progress = (time - tap_time) / TAP_LEAVE_SECONDS
            x, y = target[0] + 50 * progress, target[1] + 80 * progress
            scale = 0.88 if progress < 0.35 else 1.0
        if scale != 1.0:
            hand = hand.resize((int(hand.width * scale), int(hand.height * scale)), Image.Resampling.NEAREST)
            tip_x, tip_y = tip_x * scale, tip_y * scale
        screen.paste(hand, (int(x - tip_x), int(y - tip_y)), hand)

    def render(self, context, time, reel_frame):
        """reel_frame: tu video ya encuadrado al tamaño de la pantalla del celular."""
        times = self.times
        if time < times.profile_in:
            screen = self._search(context, time)
        elif time < times.profile_in + PROFILE_SLIDE_SECONDS:
            progress = ease_in_out_cubic((time - times.profile_in) / PROFILE_SLIDE_SECONDS)
            screen = Image.new("RGB", self.size, self.theme.background)
            screen.paste(self._search(context, time), (int(-progress * self.size[0] * 0.3), 0))
            screen.paste(self._profile(context, time, reel_frame), (int((1 - progress) * self.size[0]), 0))
        elif time < times.reel_tap + 0.04:
            screen = self._profile(context, time, reel_frame)
        elif time < times.reel_open_end:
            screen = self._opening(context, time, reel_frame)
        else:
            screen = self._reel(context, time, reel_frame)
        tile_center = ((self.first_tile_box[0] + self.first_tile_box[2]) / 2, (self.first_tile_box[1] + self.first_tile_box[3]) / 2)
        self._hand(screen, time, times.result_tap, RESULT_ROW_TARGET)
        self._hand(screen, time, times.reel_tap, tile_center)
        return screen
