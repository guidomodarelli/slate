"""Tipografía: carga de fuentes, medidas con tracking y sprites de palabras con sombra y brillo."""
from io import BytesIO
import itertools
from pathlib import Path
import math
from dataclasses import dataclass
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from constants import (FONT_EMOJI, FONT_GROTESK, FONT_HEAVY, FONT_SERIF, FONT_UI_SEMIBOLD, GROTESK_TRACKING_EM,
                       HEAVY_TRACKING_EM,
                       SERIF_TRACKING_EM, SPRITE_PADDING_EM, TEXT_GLOW_CORE_OPACITY, TEXT_GLOW_CORE_RADIUS_EM,
                       TEXT_GLOW_OPACITY, TEXT_GLOW_RADIUS_EM, TEXT_SHADOW_OPACITY, TEXT_SHADOW_RADIUS_EM, UI_TRACKING_EM,
                       YELLOW)
from fonts import font_identity, resolve as resolve_font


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
# Sobre fondos claros la sombra negra ensucia: mismas letras, sin sombra.
GROTESK_ON_LIGHT = TextStyle(FONT_GROTESK, GROTESK_TRACKING_EM, shadow_opacity=0.0)
HEAVY_ON_LIGHT = TextStyle(FONT_HEAVY, HEAVY_TRACKING_EM, uppercase=True, shadow_opacity=0.0)
SERIF_ON_LIGHT = TextStyle(FONT_SERIF, SERIF_TRACKING_EM, shadow_opacity=0.0)
MARKER_HEIGHT_EM = 0.42
MARKER_BASELINE_OVERLAP_EM = 0.12
MARKER_SIDE_PADDING_EM = 0.08


@dataclass
class TextSprite:
    """Palabra ya dibujada. La caja del texto (width × height) queda centrada en la imagen."""
    image: Image.Image
    width: float
    height: float
    size: int = None


def load_font(font, size, *, layout_engine=None):
    """Resolve roles before caching so the same role can serve different brands."""
    return _load_font(font_identity(font), size, layout_engine)


@lru_cache(maxsize=256)
def _load_font(identity, size, layout_engine):
    # ImageFont.truetype tries other system files with the same basename on any failure, even an invalid size.
    path, custom = identity
    try:
        # FreeType can lock files on Windows until the cached face is evicted.
        source = BytesIO(Path(path).read_bytes()) if custom is not None else path
        return ImageFont.FreeTypeFont(source, size, layout_engine=layout_engine)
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


def render_sprite(text, style, size, color, glow=False, marker=None):
    """Keep the public style role for layout, but cache pixel data by actual font."""
    return _render_sprite(text, style, size, color, glow, marker, font_identity(style.font_path))


@lru_cache(maxsize=512)
def _render_sprite(text, style, size, color, glow, marker, identity):
    """Dibuja una palabra con sombra suave y, si se pide, brillo de su color (cacheado).

    marker: color de un resaltador detrás de la mitad de abajo de la palabra, centrado en la línea de base (como
    la línea de color de los ganchos del estilo ekia). Sirve para destacar palabras sobre fondos claros.
    """
    text = display_text(text, style)
    font = _load_font(identity, size, None)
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
    if marker:
        baseline = padding + ascent
        marker_bottom = baseline + size * MARKER_BASELINE_OVERLAP_EM
        ImageDraw.Draw(sprite).rectangle([padding - size * MARKER_SIDE_PADDING_EM, marker_bottom - size * MARKER_HEIGHT_EM,
                                          padding + advance + size * MARKER_SIDE_PADDING_EM, marker_bottom],
                                         fill=marker + (255,))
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
    return TextSprite(sprite, advance, box_height, size)


def is_glowing(color):
    """El amarillo brilla; el blanco y el rojo no."""
    return color == YELLOW


# ---------------------------------------------------------------- texto con emojis a color
# Sin raqm, Pillow no mezcla fuentes en una línea: se parte el texto en tramos (texto común / emojis) y cada tramo
# se escribe con su fuente, sobre la misma línea de base.
EMOJI_CODEPOINT_RANGES = ((0x1F000, 0x1FAFF), (0x2600, 0x27BF), (0x2B00, 0x2BFF))
EMOJI_JOINERS = ("️", "‍")
EMOJI_SIZE_RATIO = 0.92
# Las fuentes de emojis de mapa de bits (NotoColorEmoji.ttf en Linux, Apple Color Emoji en Mac) traen el dibujo en
# tamaños fijos (Noto, 109 px; Apple, de 20 a 160) y FreeType no las abre en otro: «invalid pixel size» (Pillow #6166).
# Se busca el tamaño que traen hasta este máximo.
MAX_BITMAP_STRIKE_PX = 256


def is_emoji(character):
    code = ord(character)
    return character in EMOJI_JOINERS or any(low <= code <= high for low, high in EMOJI_CODEPOINT_RANGES)


def emoji_runs(text):
    """Parte el texto en tramos seguidos de texto común o de emojis: [(tramo, es_emoji), ...]."""
    runs = []
    for character in text:
        emoji = is_emoji(character)
        if runs and runs[-1][1] == emoji:
            runs[-1] = (runs[-1][0] + character, emoji)
        else:
            runs.append((character, emoji))
    return runs


@dataclass(frozen=True)
class ScaledBitmapFont:
    """Una fuente de mapa de bits usada a un tamaño que no trae: se dibuja en el tamaño que tiene (font) y el glifo se
    escala a size. Tiene lo que usan los textos con emojis: size, getlength y getmetrics."""
    font: ImageFont.FreeTypeFont
    size: int

    @property
    def scale(self):
        return self.size / self.font.size

    def getlength(self, text):
        return self.font.getlength(text) * self.scale

    def getmetrics(self):
        ascent, descent = self.font.getmetrics()
        return round(ascent * self.scale), round(descent * self.scale)


def _bitmap_strike(path, size):
    """El tamaño que trae una fuente de mapa de bits para dibujar a size: el más chico desde size (achicar el glifo se
    ve mejor que agrandarlo) o, si no hay, el más grande por debajo. None si no abre en ninguno."""
    for candidate in itertools.chain(range(size + 1, MAX_BITMAP_STRIKE_PX + 1), range(size - 1, 0, -1)):
        try:
            ImageFont.FreeTypeFont(path, candidate)
        except OSError:
            continue
        return candidate
    return None


@lru_cache(maxsize=None)
def load_emoji_font(size):
    """La fuente de emojis a ese tamaño. Si es de mapa de bits y no trae ese tamaño (NotoColorEmoji, Apple Color
    Emoji), la del tamaño que trae, escalada (ScaledBitmapFont)."""
    path = resolve_font(FONT_EMOJI)
    try:
        return ImageFont.FreeTypeFont(path, size)
    except OSError as error:
        strike = _bitmap_strike(path, size)
        if strike is None:
            raise RuntimeError(f"typography.load_emoji_font: no se pudo abrir la fuente de emojis «{path}» a {size}px "
                               f"ni en otro tamaño hasta {MAX_BITMAP_STRIKE_PX}px") from error
        return ScaledBitmapFont(ImageFont.FreeTypeFont(path, strike), size)


def emoji_font_for(font):
    """Fuente de emojis del tamaño que acompaña a font."""
    return load_emoji_font(max(8, round(font.size * EMOJI_SIZE_RATIO)))


def _draw_run(image, x, baseline, run, font, fill, embedded_color):
    """Escribe un tramo apoyado en la línea de base. Con una fuente de mapa de bits escalada, lo dibuja en su tamaño y
    pega el glifo escalado."""
    if not isinstance(font, ScaledBitmapFont):
        ImageDraw.Draw(image).text((x, baseline), run, font=font, fill=fill, anchor="ls", embedded_color=embedded_color)
        return
    ascent, descent = font.font.getmetrics()
    width = max(1, math.ceil(font.font.getlength(run)))
    sprite = Image.new("RGBA", (width, ascent + descent), (0, 0, 0, 0))
    ImageDraw.Draw(sprite).text((0, ascent), run, font=font.font, fill=fill, anchor="ls", embedded_color=embedded_color)
    scaled = sprite.resize((max(1, round(sprite.width * font.scale)), max(1, round(sprite.height * font.scale))),
                           Image.Resampling.LANCZOS)
    image.paste(scaled, (round(x), round(baseline - ascent * font.scale)), scaled)


def text_length_with_emoji(text, font):
    emoji_font = emoji_font_for(font)
    return sum((emoji_font if emoji else font).getlength(run) for run, emoji in emoji_runs(text))


def draw_text_with_emoji(image, position, text, font, fill):
    """Escribe text con los emojis a color, alineados a la línea de base del texto.

    position es la esquina de arriba a la izquierda, como en ImageDraw.text. Devuelve la x donde terminó.
    """
    emoji_font = emoji_font_for(font)
    x, top = position
    baseline = top + font.getmetrics()[0]
    for run, emoji in emoji_runs(text):
        run_font = emoji_font if emoji else font
        _draw_run(image, x, baseline, run, run_font, fill, emoji)
        x += run_font.getlength(run)
    return x


def wrap_text_with_emoji(text, font, max_width):
    """Corta text en renglones que entran en max_width (por palabras), como hace Instagram con la bio."""
    lines = []
    current = ""
    for word_text in text.split(" "):
        candidate = f"{current} {word_text}" if current else word_text
        if current and text_length_with_emoji(candidate, font) > max_width:
            lines.append(current)
            current = word_text
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines
