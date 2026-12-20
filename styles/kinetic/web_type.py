"""Match the native line layout with local SVG glyphs for compatible title and caption runs."""
import base64
from html import escape
from pathlib import Path

from constants import (TEXT_GLOW_CORE_OPACITY, TEXT_GLOW_CORE_RADIUS_EM, TEXT_GLOW_OPACITY, TEXT_GLOW_RADIUS_EM,
                       TEXT_SHADOW_RADIUS_EM)
from typography import display_text, is_glowing, load_font, resolve_font


ORANGE = (255, 108, 8)


def _glass(identifier, width, baseline, size, advance):
    """Keep the translucent plate inside the measured word sprite."""
    left = (width - advance) / 2 - size * .04
    return f"""
    <defs>
      <linearGradient id="metal{identifier}" x2="0" y2="1">
        <stop stop-color="#fff" stop-opacity=".8"/>
        <stop offset=".48" stop-color="#9da8ba" stop-opacity=".25"/>
        <stop offset="1" stop-color="#fff" stop-opacity=".6"/>
      </linearGradient>
      <linearGradient id="glass{identifier}" x2=".15" y2="1">
        <stop stop-color="#d6e0ed" stop-opacity=".3"/>
        <stop offset=".55" stop-color="#333948" stop-opacity=".55"/>
        <stop offset="1" stop-color="#151820" stop-opacity=".65"/>
      </linearGradient>
    </defs>
    <rect x="{left}" y="{baseline-size*.88}" width="{advance+size*.08}" height="{size*1.1}"
          rx="{size*.12}" fill="url(#glass{identifier})" stroke="url(#metal{identifier})" stroke-width="1.5"/>"""


def svg_word(word, fonts, identifier, premium):
    style, size = word.web_type
    path = Path(resolve_font(style.font_path))
    family = fonts.setdefault(path, f"Kinetic{len(fonts)}")
    ascent, descent = load_font(style.font_path, size).getmetrics()
    width, height = word.image.size
    baseline = (height + ascent - descent) / 2
    accent = is_glowing(word.color)
    color = ",".join(map(str, ORANGE if premium and accent else word.color))
    fill = f"rgb({color})"
    decoration = ""
    if accent:
        if premium:
            decoration = _glass(identifier, width, baseline, size, word.width)
        decoration += f"""
        <defs><linearGradient id="shine{identifier}" class="shine" x1="-0.55" x2="-0.15" y1="0" y2=".04">
          <stop stop-color="{fill}"/><stop offset=".5" stop-color="#fff9df"/>
          <stop offset="1" stop-color="{fill}"/>
        </linearGradient></defs>"""
        fill = f"url(#shine{identifier})"
    shadows = []
    if style.shadow_opacity:
        shadows.append(f"0 0 {size*TEXT_SHADOW_RADIUS_EM}px rgba(0,0,0,{style.shadow_opacity})")
    if accent:
        for radius, opacity in ((TEXT_GLOW_RADIUS_EM, TEXT_GLOW_OPACITY),
                                (TEXT_GLOW_CORE_RADIUS_EM, TEXT_GLOW_CORE_OPACITY)):
            shadows.append(f"0 0 {size*radius}px rgba({color},{opacity})")
    shadow = ",".join(shadows) or "none"
    return (f'<svg class="kinetic-sprite" width="{width}" height="{height}">{decoration}'
            f'<text x="{(width-word.width)/2}" y="{baseline}" textLength="{word.width}" '
            f'lengthAdjust="spacingAndGlyphs" font-family="{family}" font-size="{size}" '
            f'letter-spacing="{style.tracking_em*size}" fill="{fill}" '
            f'style="font-kerning:none;font-variant-ligatures:none;text-shadow:{shadow}">'
            f'{escape(display_text(word.text, style))}</text></svg>')


def font_faces(fonts):
    return "".join(f'@font-face{{font-family:{family};src:url("data:font/ttf;base64,'
                   f'{base64.b64encode(path.read_bytes()).decode("ascii")}")}}' for path, family in fonts.items())
