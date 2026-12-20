"""Match the native line layout with local SVG glyphs for compatible title and caption runs."""
import base64
from html import escape
from pathlib import Path

from constants import (TEXT_GLOW_CORE_OPACITY, TEXT_GLOW_CORE_RADIUS_EM, TEXT_GLOW_OPACITY, TEXT_GLOW_RADIUS_EM,
                       TEXT_SHADOW_RADIUS_EM)
from typography import display_text, is_glowing, load_font, resolve_font


def svg_word(word, fonts):
    style, size = word.web_type
    path = Path(resolve_font(style.font_path))
    family = fonts.setdefault(path, f"Kinetic{len(fonts)}")
    ascent, descent = load_font(style.font_path, size).getmetrics()
    width, height = word.image.size
    baseline = (height + ascent - descent) / 2
    color = ",".join(map(str, word.color))
    shadows = []
    if style.shadow_opacity:
        shadows.append(f"0 0 {size*TEXT_SHADOW_RADIUS_EM}px rgba(0,0,0,{style.shadow_opacity})")
    if is_glowing(word.color):
        for radius, opacity in ((TEXT_GLOW_RADIUS_EM, TEXT_GLOW_OPACITY),
                                (TEXT_GLOW_CORE_RADIUS_EM, TEXT_GLOW_CORE_OPACITY)):
            shadows.append(f"0 0 {size*radius}px rgba({color},{opacity})")
    shadow = ",".join(shadows) or "none"
    return (f'<svg class="kinetic-sprite" width="{width}" height="{height}">'
            f'<text x="{(width-word.width)/2}" y="{baseline}" textLength="{word.width}" '
            f'lengthAdjust="spacingAndGlyphs" font-family="{family}" font-size="{size}" '
            f'letter-spacing="{style.tracking_em*size}" fill="rgb({color})" '
            f'style="font-kerning:none;font-variant-ligatures:none;text-shadow:{shadow}">'
            f'{escape(display_text(word.text, style))}</text></svg>')


def font_faces(fonts):
    return "".join(f'@font-face{{font-family:{family};src:url("data:font/ttf;base64,'
                   f'{base64.b64encode(path.read_bytes()).decode("ascii")}")}}' for path, family in fonts.items())
