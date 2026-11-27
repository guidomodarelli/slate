"""Hoja de cuadros para revisar un reel a ojo: un cuadro por cada cambio de texto, con las zonas de Instagram.

Antes eran 24 cuadros parejos (uno cada 1,5 s en un reel de 40 s): entre dos cuadros cambiaban varios textos y no se
llegaba a ver un hueco grande o dos líneas encimadas. Ahora hay un cuadro por cada estado de la pantalla:
  · con <reel>.layout.json, cada vez que aparece o desaparece un texto o un gráfico;
  · sin layout, con <reel>.words.json, cada vez que empieza una palabra (los subtítulos cambian palabra por palabra);
  · sin ninguno, cuadros parejos como antes.
El cuadro es el del medio de cada estado (así las entradas ya terminaron). En cada cuadro se pintan de rojo las
zonas que tapa siempre Instagram, de amarillo la zona de precaución de arriba («+ Reels Amigos», solo en el primer
reel: se puede usar con un texto que se distinga), el área segura con una línea verde (instagram_zones.py), las cajas
de los textos del layout en celeste, la cara en magenta con el punto de los ojos que usó el motor (un círculo con una
cruz: si se corrió de los ojos, el seguimiento se perdió y la máscara y el chequeo de la cara mienten) y el segundo del
video. Si hay más de CONTACT_SHEET_COLUMNS × CONTACT_SHEET_ROWS cuadros, la hoja
sigue en <reel>_frames_2.jpg, _3…; con más de CONTACT_SHEET_MAX_TILES se toman estados repartidos parejo.
"""
import os
import subprocess
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from instagram_zones import caution_zones, safe_area, zones
from layout_checks import visibility_runs
from reel_contracts import KIND_FACE, KIND_TEXT
from thresholds import (CONTACT_SHEET_COLUMNS, CONTACT_SHEET_MAX_TILES, CONTACT_SHEET_ROWS, CONTACT_SHEET_SUFFIX,
                      CONTACT_SHEET_TILE, FFMPEG, REVIEW_FOLDER)

ZONE_TINT = (230, 40, 40, 90)
ZONE_OUTLINE = (255, 60, 60, 255)
CAUTION_TINT = (255, 205, 0, 80)          # amarillo: «se puede usar, pero con precaución» (Guido)
CAUTION_OUTLINE = (255, 215, 0, 255)
SAFE_AREA_OUTLINE = (40, 220, 90, 255)
TEXT_BOX_OUTLINE = (0, 200, 255, 255)     # celeste: el amarillo es de la zona de precaución
FACE_OUTLINE = (255, 0, 200, 255)         # magenta: la cara y el punto de los ojos (no se confunde con las zonas)
EYE_MARK_RADIUS_PX = 6                    # en píxeles de la miniatura
EYE_MARK_WIDTH_PX = 2
LABEL_BACKGROUND = (0, 0, 0, 170)
LABEL_TEXT = (255, 255, 255, 255)
LABEL_FONT_PX = 16
LABEL_PADDING_PX = 3
SHEET_BACKGROUND = (20, 20, 20)
JPEG_QUALITY = 88
MIN_STATE_FRAMES = 2
PAGE_SUFFIX_TEMPLATE = "_frames_{page}.jpg"


@dataclass(frozen=True)
class ContactSheet:
    """Las páginas de la hoja (la primera es <reel>_frames.jpg), los cuadros del video que muestra y si marca el punto
    de los ojos que usó el motor en alguno."""
    pages: tuple
    frames: tuple
    marks_eyes: bool = False


def _states(change_frames, frame_count):
    """El cuadro del medio de cada estado entre dos cambios (los estados de menos de MIN_STATE_FRAMES no cuentan)."""
    points = sorted({0, frame_count, *(frame for frame in change_frames if 0 <= frame <= frame_count)})
    return [(start + end - 1) // 2 for start, end in zip(points, points[1:]) if end - start >= MIN_STATE_FRAMES]


def _change_frames(fps, frame_count, layout=None, words=None):
    """Los cuadros donde cambia lo que se lee: aparece o desaparece un elemento del layout, o empieza una palabra."""
    if layout is not None:
        changes = set()
        for element in layout.elements:
            if element.kind != "face" and element.boxes:
                for first, last in visibility_runs(element.boxes):   # cada vez que aparece y se va
                    changes |= {first, last + 1}
        return changes
    if words:
        return {round(word.start * fps) for word in words}
    tiles = CONTACT_SHEET_COLUMNS * CONTACT_SHEET_ROWS
    return {round(frame_count * index / tiles) for index in range(1, tiles)}


def choose_frames(fps, frame_count, layout=None, words=None):
    """Los cuadros que va a mostrar la hoja, en orden (a lo sumo CONTACT_SHEET_MAX_TILES, repartidos parejo)."""
    change_frames = _change_frames(fps, frame_count, layout, words)
    frames = _states(change_frames, frame_count) or [frame_count // 2]
    if len(frames) > CONTACT_SHEET_MAX_TILES:
        frames = [frames[round(index * (len(frames) - 1) / (CONTACT_SHEET_MAX_TILES - 1))]
                  for index in range(CONTACT_SHEET_MAX_TILES)]
    return frames


def _read_frames(reel_path, frames, tile_size):
    """Esos cuadros del video (numerados desde 0), achicados a tile_size, en una sola pasada de ffmpeg."""
    width, height = tile_size
    selection = "+".join(f"eq(n\\,{frame})" for frame in frames)
    result = subprocess.run([FFMPEG, "-v", "error", "-i", reel_path, "-vf", f"select='{selection}',scale={width}:{height}",
                             "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(f"contact_sheet._read_frames: ffmpeg no pudo leer los cuadros de «{reel_path}»: "
                           f"{result.stderr.decode(errors='replace').strip()[:300]}")
    tile_bytes = width * height * 3
    count = len(result.stdout) // tile_bytes
    if count < len(frames):
        raise RuntimeError(f"contact_sheet._read_frames: pedí {len(frames)} cuadros de «{reel_path}» y ffmpeg devolvió "
                           f"{count} (¿el video es más corto que su layout o su transcripción?)")
    pixels = np.frombuffer(result.stdout[:len(frames) * tile_bytes], np.uint8).reshape(len(frames), height, width, 3)
    return [Image.fromarray(tile) for tile in pixels]


def _font():
    try:
        return ImageFont.load_default(size=LABEL_FONT_PX)
    except TypeError:   # Pillow viejo, sin tamaño
        return ImageFont.load_default()


def _draw_face(draw, scaled, face_box, eye_point, scale):
    """La caja de la cara y, encima, el punto de los ojos: un círculo con una cruz."""
    if face_box is not None:
        draw.rectangle(scaled(face_box), outline=FACE_OUTLINE)
    if eye_point is not None:
        x, y = eye_point[0] * scale[0], eye_point[1] * scale[1]
        radius = EYE_MARK_RADIUS_PX
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), outline=FACE_OUTLINE, width=EYE_MARK_WIDTH_PX)
        draw.line((x - 2 * radius, y, x + 2 * radius, y), fill=FACE_OUTLINE, width=EYE_MARK_WIDTH_PX)
        draw.line((x, y - 2 * radius, x, y + 2 * radius), fill=FACE_OUTLINE, width=EYE_MARK_WIDTH_PX)


def _decorate(tile, frame, fps, frame_size, text_boxes, font, face_box=None, eye_point=None):
    """Pinta las zonas de Instagram (rojo, y la de precaución en amarillo), el área segura, las cajas de los textos, la
    cara con el punto de los ojos (magenta) y el segundo del cuadro."""
    scale_x, scale_y = tile.width / frame_size[0], tile.height / frame_size[1]

    def scaled(box):
        # x1/y1 son exclusivos: se resta un píxel de destino, pero una caja de pocos píxeles no puede quedar al revés
        # (Pillow no dibuja un rectángulo con el borde derecho antes que el izquierdo).
        left, top = box[0] * scale_x, box[1] * scale_y
        return (left, top, max(left, box[2] * scale_x - 1), max(top, box[3] * scale_y - 1))

    overlay = Image.new("RGBA", tile.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for zone in zones(*frame_size):
        draw.rectangle(scaled(zone.box), fill=ZONE_TINT, outline=ZONE_OUTLINE)
    for zone in caution_zones(*frame_size):
        draw.rectangle(scaled(zone.box), fill=CAUTION_TINT, outline=CAUTION_OUTLINE)
    draw.rectangle(scaled(safe_area(*frame_size)), outline=SAFE_AREA_OUTLINE)
    for box in text_boxes:
        draw.rectangle(scaled(box), outline=TEXT_BOX_OUTLINE)
    _draw_face(draw, scaled, face_box, eye_point, (scale_x, scale_y))
    label = f"{frame / fps:.2f} s"
    left, top, right, bottom = draw.textbbox((0, 0), label, font=font)
    label_box = (0, tile.height - (bottom - top) - 2 * LABEL_PADDING_PX, right - left + 2 * LABEL_PADDING_PX, tile.height)
    draw.rectangle(label_box, fill=LABEL_BACKGROUND)
    draw.text((LABEL_PADDING_PX - left, label_box[1] + LABEL_PADDING_PX - top), label, font=font, fill=LABEL_TEXT)
    return Image.alpha_composite(tile.convert("RGBA"), overlay).convert("RGB")


def page_path(reel_path, page):
    """review/<reel>_frames.jpg para la primera página y review/<reel>_frames_<n>.jpg para las demás."""
    folder = os.path.join(os.path.dirname(os.path.abspath(reel_path)), REVIEW_FOLDER)
    stem = os.path.splitext(os.path.basename(reel_path))[0]
    suffix = CONTACT_SHEET_SUFFIX if page == 1 else PAGE_SUFFIX_TEMPLATE.format(page=page)
    return os.path.join(folder, stem + suffix)


def make_contact_sheet(reel_path, fps, frame_count, frame_size, layout=None, words=None):
    """Arma la hoja (una o más páginas) en <carpeta del reel>/review/ y devuelve ContactSheet."""
    frames = choose_frames(fps, frame_count, layout, words)
    tiles = _read_frames(reel_path, frames, CONTACT_SHEET_TILE)
    boxes_by_frame, faces, eyes = {}, {}, {}
    if layout is not None:
        for element in layout.elements:
            if element.kind == KIND_TEXT:
                for frame, box in element.boxes.items():
                    boxes_by_frame.setdefault(frame, []).append(box)
            elif element.kind == KIND_FACE:
                faces.update(element.boxes)
                eyes.update(element.eyes or {})
    font = _font()
    decorated = [_decorate(tile, frame, fps, frame_size, boxes_by_frame.get(frame, []), font, faces.get(frame),
                           eyes.get(frame))
                 for tile, frame in zip(tiles, frames)]
    per_page = CONTACT_SHEET_COLUMNS * CONTACT_SHEET_ROWS
    tile_width, tile_height = CONTACT_SHEET_TILE
    os.makedirs(os.path.dirname(page_path(reel_path, 1)), exist_ok=True)
    pages = []
    for page_number, first in enumerate(range(0, len(decorated), per_page), start=1):
        page_tiles = decorated[first:first + per_page]
        rows = -(-len(page_tiles) // CONTACT_SHEET_COLUMNS)
        sheet = Image.new("RGB", (CONTACT_SHEET_COLUMNS * tile_width, rows * tile_height), SHEET_BACKGROUND)
        for index, tile in enumerate(page_tiles):
            sheet.paste(tile, ((index % CONTACT_SHEET_COLUMNS) * tile_width, (index // CONTACT_SHEET_COLUMNS) * tile_height))
        path = page_path(reel_path, page_number)
        sheet.save(path, quality=JPEG_QUALITY)
        pages.append(path)
    return ContactSheet(tuple(pages), tuple(frames), any(frame in eyes for frame in frames))
