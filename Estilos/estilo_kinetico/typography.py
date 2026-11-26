"""Tipografía: carga de fuentes, medidas con tracking y sprites de palabras con sombra y brillo."""
import math
from dataclasses import dataclass
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from constants import (FONT_GROTESK, FONT_HEAVY, FONT_SERIF, FONT_UI_SEMIBOLD, GROTESK_TRACKING_EM, HEAVY_TRACKING_EM,
                       SERIF_TRACKING_EM, SPRITE_PADDING_EM, TEXT_GLOW_CORE_OPACITY, TEXT_GLOW_CORE_RADIUS_EM,
                       TEXT_GLOW_OPACITY, TEXT_GLOW_RADIUS_EM, TEXT_SHADOW_OPACITY, TEXT_SHADOW_RADIUS_EM, UI_TRACKING_EM,
                       YELLOW)


@dataclass(frozen=True)
class TextStyle:
    """Cómo se dibuja un tipo de texto."""
    font_path: str
    tracking_em: float
    uppercase: bool = False
    shadow_opacity: float = TEXT_SHADOW_OPACITY


GROTESK = TextStyle(FONT_GROTESK, GROTESK_TRACKING_EM)
HEAVY = TextStyle(FONT_HEAVY, HEAVY_TRACKING_EM, uppercase=True)
SERIF = TextStyle(FONT_SERIF, SERIF_TRACKING_EM)
UI_LABEL = TextStyle(FONT_UI_SEMIBOLD, UI_TRACKING_EM, shadow_opacity=0.0)


@dataclass
class TextSprite:
    """Palabra ya dibujada. La caja del texto (width × height) queda centrada en la imagen."""
    image: Image.Image
    width: float
    height: float


@lru_cache(maxsize=None)
def load_font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except OSError as error:
        raise RuntimeError(f"typography.load_font: no se pudo abrir la fuente «{path}» ({size}px)") from error


def display_text(text, style):
    return text.upper() if style.uppercase else text


def text_advance(text, font, tracking_em):
    """Ancho del texto con tracking (letra por letra, como en Premiere)."""
    if not text:
        return 0.0
    letters = sum(font.getlength(character) for character in text)
    return letters + tracking_em * font.size * (len(text) - 1)


def measure(text, style, size):
    return text_advance(display_text(text, style), load_font(style.font_path, size), style.tracking_em)


def ink_extent(text, style, size):
    """Dónde empieza y termina la tinta de las letras (tildes y descendentes incluidos), medido desde arriba
    de la caja del texto. Sirve para separar líneas por lo que se ve y no por la caja."""
    _, top, _, bottom = load_font(style.font_path, size).getbbox(display_text(text, style))
    return top, bottom


def fit_size(texts, style, max_width, max_size, min_size=24):
    """Tamaño más grande (≤ max_size) en el que la línea más ancha entra en max_width."""
    reference = 100
    widest = max(measure(text, style, reference) for text in texts)
    if widest <= 0:
        return max_size
    return int(max(min_size, min(max_size, reference * max_width / widest)))


@lru_cache(maxsize=512)
def render_sprite(text, style, size, color, glow=False):
    """Dibuja una palabra con sombra suave y, si se pide, brillo de su color (cacheado)."""
    text = display_text(text, style)
    font = load_font(style.font_path, size)
    advance = text_advance(text, font, style.tracking_em)
    ascent, descent = font.getmetrics()
    box_height = ascent + descent
    padding = int(size * SPRITE_PADDING_EM) + 8
    width = int(math.ceil(advance)) + 2 * padding
    height = box_height + 2 * padding
    mask = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(mask)
    cursor = padding
    for character in text:
        draw.text((cursor, padding), character, font=font, fill=255)
        cursor += font.getlength(character) + style.tracking_em * size
    sprite = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    if style.shadow_opacity > 0:
        shadow_alpha = mask.filter(ImageFilter.GaussianBlur(size * TEXT_SHADOW_RADIUS_EM))
        shadow = Image.new("RGBA", (width, height), (0, 0, 0, 255))
        shadow.putalpha(shadow_alpha.point(lambda value: int(min(255, value * style.shadow_opacity * 1.6))))
        sprite.alpha_composite(shadow)
    if glow:
        for radius_em, strength in ((TEXT_GLOW_RADIUS_EM, TEXT_GLOW_OPACITY), (TEXT_GLOW_CORE_RADIUS_EM, TEXT_GLOW_CORE_OPACITY)):
            glow_alpha = mask.filter(ImageFilter.GaussianBlur(size * radius_em))
            layer = Image.new("RGBA", (width, height), color + (255,))
            layer.putalpha(glow_alpha.point(lambda value, factor=strength: int(min(255, value * factor))))
            sprite.alpha_composite(layer)
    fill = Image.new("RGBA", (width, height), color + (255,))
    fill.putalpha(mask)
    sprite.alpha_composite(fill)
    return TextSprite(sprite, advance, box_height)


def is_glowing(color):
    """El amarillo brilla; el blanco y el rojo no."""
    return color == YELLOW
