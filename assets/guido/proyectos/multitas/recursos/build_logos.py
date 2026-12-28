"""Builds the official Multitas logos (square and horizontal) from their sources.

The name is «Multitas» with the M drawn as a small black car (a car-shaped M) followed by
«ultitas» in Baloo 2 ExtraBold. Next to it goes the drawing from ``source/drawing.svg``: the
tilted sheet, the clock with speed lines and the green check. Everything sits on the yellow
rounded background. The square version tilts the name 6° and has no speed lines; the
horizontal version keeps the name straight with speed lines before the car.

Run with the kit's Python (needs Pillow and ``rsvg-convert``)::

    ~/ekia/python/bin/python assets/guido/proyectos/multitas/recursos/build_logos.py
"""
from __future__ import annotations

import io
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
FONT_PATH = HERE / "fonts" / "Baloo2.ttf"
DRAWING_PATH = HERE / "source" / "drawing.svg"
SQUARE_OUTPUT = HERE / "logo_icon.png"
HORIZONTAL_OUTPUT = HERE / "logo_horizontal.png"
PROFILE_OUTPUT = HERE / "logo_profile.png"

INK = "#141414"
YELLOW = "#FFC629"
AMBER_SHADOW = "#C98F00"
BALOO_EXTRA_BOLD = 800

SQUARE_SIZE = 1080
HORIZONTAL_SIZE = (1500, 500)
SQUARE_NAME_TILT_DEGREES = 6
# Instagram shows the profile photo as a circle: the profile version shrinks the square content so it fits inside it.
PROFILE_CONTENT_SCALE = 0.8

SHADOW_FILTER = (
    '<defs><filter id="shadow" x="-15%" y="-15%" width="140%" height="140%">'
    f'<feFlood flood-color="{AMBER_SHADOW}"/><feComposite in2="SourceAlpha" operator="in"/>'
    '<feOffset dx="{offset}" dy="{offset}" result="offset"/>'
    '<feMerge><feMergeNode in="offset"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>'
)

# Car-shaped M: black silhouette whose roof dips into the M's V and whose underside has a
# notch between the wheels (the M's inner legs). Yellow pieces are cut-outs on the yellow logo.
CAR_M = (
    f'<path d="M24 138 L24 104 Q24 92 36 88 L66 78 L96 30 Q101 22 110 22 L120 22 Q127 22 130 29 '
    f'L150 98 L170 29 Q173 22 180 22 L190 22 Q199 22 204 30 L236 74 L266 82 Q284 87 284 106 L284 138 Z" '
    f'fill="{INK}" stroke="{INK}" stroke-width="8" stroke-linejoin="round"/>'
    f'<path d="M122 142 L150 114 L178 142 Z" fill="{YELLOW}"/>'
    f'<circle cx="82" cy="140" r="27" fill="{INK}" stroke="{YELLOW}" stroke-width="8"/>'
    f'<circle cx="82" cy="140" r="9" fill="{YELLOW}"/>'
    f'<circle cx="222" cy="140" r="27" fill="{INK}" stroke="{YELLOW}" stroke-width="8"/>'
    f'<circle cx="222" cy="140" r="9" fill="{YELLOW}"/>'
    f'<circle cx="272" cy="100" r="6" fill="{YELLOW}"/>'
)
CAR_M_VIEW = (280, 165)
SPEED_LINES = "".join(
    f'<line x1="{120 - length}" y1="{y}" x2="120" y2="{y}" stroke="{INK}" stroke-width="13" stroke-linecap="round"/>'
    for y, length in ((15, 70), (45, 100), (75, 60))
)
SPEED_LINES_VIEW = (120, 80)


def render_svg(svg: str, width: int) -> Image.Image:
    """Rasterizes an SVG document with rsvg-convert and returns it cropped to its content."""
    try:
        completed = subprocess.run(["rsvg-convert", "-w", str(width)], input=svg.encode(),
                                   capture_output=True, check=True)
    except FileNotFoundError as missing:
        raise SystemExit("build_logos: falta rsvg-convert (paquete librsvg). Instalalo y volvé a correrlo.") from missing
    except subprocess.CalledProcessError as failure:
        raise SystemExit(f"build_logos: rsvg-convert falló: {failure.stderr.decode(errors='replace')[:300]}") from failure
    image = Image.open(io.BytesIO(completed.stdout)).convert("RGBA")
    return image.crop(image.getbbox())


def render_piece(body: str, view: tuple[int, int], width: int, shadow: int) -> Image.Image:
    """Wraps an SVG fragment in a document (with the amber hard shadow) and rasterizes it."""
    view_width, view_height = view
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-10 -10 {view_width + 30} {view_height + 30}" '
           f'width="{view_width + 30}" height="{view_height + 30}">{SHADOW_FILTER.format(offset=shadow)}'
           f'<g filter="url(#shadow)">{body}</g></svg>')
    return render_svg(svg, width)


def baloo(size: int) -> ImageFont.FreeTypeFont:
    typeface = ImageFont.truetype(str(FONT_PATH), size)
    typeface.set_variation_by_axes([BALOO_EXTRA_BOLD])
    return typeface


def wordmark(body_size: int, with_speed_lines: bool) -> Image.Image:
    """Draws the car-shaped M plus «ultitas», sharing the baseline at the bottom of the wheels."""
    body = baloo(body_size)
    ascent, _ = body.getmetrics()
    car_height = round(body_size * 1.3)
    car = render_piece(CAR_M, CAR_M_VIEW, round(car_height * 310 / 175), shadow=8)
    baseline_in_car = car.height - round(car.height * 0.04)
    speed = render_piece(SPEED_LINES, SPEED_LINES_VIEW, round(body_size * 0.5), shadow=0) if with_speed_lines else None
    margin = body_size
    canvas = Image.new("RGBA", (car.width + round(body.getlength("ultitas")) + 3 * margin,
                                car.height + ascent + 2 * margin), (0, 0, 0, 0))
    car_x = margin + (speed.width if speed else 0)
    if speed:
        canvas.alpha_composite(speed, (car_x - speed.width - round(0.04 * body_size),
                                       margin + car.height // 2 - speed.height // 2))
    canvas.alpha_composite(car, (car_x, margin))
    ImageDraw.Draw(canvas).text((car_x + car.width + round(0.02 * body_size), margin + baseline_in_car),
                                "ultitas", font=body, fill=INK, anchor="ls")
    return canvas.crop(canvas.getbbox())


def fitted_wordmark(max_width: int, with_speed_lines: bool) -> Image.Image:
    """Largest wordmark that fits in max_width pixels."""
    body_size = 600
    while body_size > 60:
        layer = wordmark(body_size, with_speed_lines)
        if layer.width <= max_width:
            return layer
        body_size -= 10
    return wordmark(body_size, with_speed_lines)


def yellow_background(width: int, height: int) -> Image.Image:
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    ImageDraw.Draw(image).rounded_rectangle([0, 0, width - 1, height - 1], radius=round(min(width, height) * 0.22),
                                            fill=YELLOW)
    return image


def paste_centered(base: Image.Image, layer: Image.Image, center: tuple[int, int], width: int | None = None,
                   angle: float = 0) -> None:
    if width:
        layer = layer.resize((width, round(layer.height * width / layer.width)), Image.LANCZOS)
    if angle:
        layer = layer.rotate(angle, resample=Image.BICUBIC, expand=True)
    base.alpha_composite(layer, (round(center[0] - layer.width / 2), round(center[1] - layer.height / 2)))


def build_square(drawing: Image.Image) -> Image.Image:
    base = yellow_background(SQUARE_SIZE, SQUARE_SIZE)
    paste_centered(base, fitted_wordmark(760, with_speed_lines=False), (540, 215), angle=SQUARE_NAME_TILT_DEGREES)
    scale = min(800 / drawing.width, 620 / drawing.height)
    paste_centered(base, drawing, (540, 690), width=round(drawing.width * scale))
    return base


def build_profile(square: Image.Image) -> Image.Image:
    """Square logo with its content shrunk so nothing falls outside Instagram's circular crop."""
    flat = yellow_background(SQUARE_SIZE, SQUARE_SIZE)
    drawing_only = Image.new("RGBA", square.size, (0, 0, 0, 0))
    yellow = yellow_background(SQUARE_SIZE, SQUARE_SIZE)
    # Remove the background: keep only pixels that differ from the yellow fill.
    mask = ImageChops.difference(square.convert("RGB"), yellow.convert("RGB")).convert("L").point(lambda value: 255 if value > 8 else 0)
    drawing_only.paste(square, (0, 0), mask)
    size = round(SQUARE_SIZE * PROFILE_CONTENT_SCALE)
    paste_centered(flat, drawing_only.resize((size, size), Image.LANCZOS), (SQUARE_SIZE // 2, SQUARE_SIZE // 2))
    return Image.alpha_composite(Image.new("RGBA", flat.size, YELLOW), flat)


def build_horizontal(drawing: Image.Image) -> Image.Image:
    width, height = HORIZONTAL_SIZE
    base = yellow_background(width, height)
    paste_centered(base, fitted_wordmark(820, with_speed_lines=True), (530, 250))
    scale = min(470 / drawing.width, 400 / drawing.height)
    paste_centered(base, drawing, (1225, 250), width=round(drawing.width * scale))
    return base


def main() -> int:
    if shutil.which("rsvg-convert") is None:
        print("build_logos: falta rsvg-convert (paquete librsvg). Instalalo y volvé a correrlo.", file=sys.stderr)
        return 1
    drawing = render_svg(DRAWING_PATH.read_text(encoding="utf-8"), 1200)
    square = build_square(drawing)
    square.save(SQUARE_OUTPUT)
    build_profile(square).save(PROFILE_OUTPUT)
    build_horizontal(drawing).save(HORIZONTAL_OUTPUT)
    print("✔ " + ", ".join(str(path.relative_to(HERE.parent.parent)) for path in (SQUARE_OUTPUT, PROFILE_OUTPUT, HORIZONTAL_OUTPUT)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
