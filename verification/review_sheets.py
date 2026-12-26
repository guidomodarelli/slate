"""Hojas para la revisión como director (V10): cómo se ve el reel en el celu y cómo se mueve.

La hoja de cuadros (contact_sheet.py) muestra cada cambio de texto a 180 px de ancho, con las zonas de Instagram y las
cajas encima: sirve para ver si algo se sale o se encima, pero no para juzgar qué se lee en el teléfono ni cómo se
mueve. Estas dos hojas, en <carpeta del reel>/review/, son para eso (AGENTS.md, «Revisión como director»):

  · Hoja a tamaño celu (<reel>_phone.jpg, _phone_2.jpg…): los mismos cuadros que la hoja de cuadros, a 360 px de ancho
    (el ancho de un celular en puntos) y sin marcas encima: lo que se lee de verdad en el teléfono.
  · Tiras de movimiento (<reel>_motion.jpg, _motion_2.jpg…): MOTION_STRIP_FRAMES cuadros seguidos alrededor de cada
    momento de movimiento rápido, para ver si un rebote se pasa, si algo salta o se corta a mitad de camino, o si una
    máscara le come una letra a un título mientras entra. Los momentos salen del layout del motor (cuando entra un
    bloque de texto o un gráfico, cuando un gráfico se mueve rápido, cuando arranca una escena) y de la lista de cortes
    (cada corte del crudo). Si la tira es de lo que entra o se mueve (sin un corte ni una escena), muestra un recorte
    alrededor de eso (los objetos pixel son chicos en el cuadro entero), salvo que ocupe casi todo el cuadro; si no, el
    cuadro entero. El cuadro del momento va con borde amarillo.

Sin layout (un reel del kit) solo hay tiras en los cortes; sin lista de cortes, solo las del layout.
"""
import json
import os
import subprocess
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from layout_checks import graphic_steps, visibility_runs
from reel_contracts import (KIND_FACE, KIND_GRAPHIC, KIND_TEXT, MANIFEST_PIECE_DURATION_KEY, MANIFEST_PIECES_KEY,
                            MANIFEST_SEGMENTS_KEY, MANIFEST_UNVERIFIABLE_KEY, cut_times_in_video,
                            is_multi_source_manifest, text_block_of)
from thresholds import (FAST_MOTION_PX_PER_FRAME, FFMPEG, MOTION_CROP_MARGIN_RATIO, MOTION_CROP_MIN_WIDTH_PX,
                        MOTION_MAX_STRIPS, MOTION_SHEET_SUFFIX, MOTION_STRIP_FRAMES, MOTION_STRIP_LEAD_FRAMES,
                        MOTION_STRIP_TILE, MOTION_STRIPS_PER_PAGE, PHONE_SHEET_COLUMNS, PHONE_SHEET_MAX_TILES,
                        PHONE_SHEET_ROWS, PHONE_SHEET_SUFFIX, PHONE_SHEET_TILE, REVIEW_FOLDER)

SHEET_BACKGROUND = (20, 20, 20)
LABEL_BACKGROUND = (0, 0, 0, 170)
LABEL_TEXT = (255, 255, 255)
MOMENT_OUTLINE = (255, 215, 0)
MOMENT_OUTLINE_PX = 3
STRIP_LABEL_HEIGHT_PX = 22
LABEL_FONT_PX = 15
# Las etiquetas nombran lo que dice el reel («creés», «enseño»): hace falta una letra con tildes y eñes. La de Pillow
# por defecto no las tiene; se busca una del sistema (Windows, Mac o Linux) y, si no hay, queda la de Pillow.
LABEL_FONT_FILES = ("arial.ttf", "Arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf", "DejaVuSans.ttf",
                    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "LiberationSans-Regular.ttf")
LABEL_PADDING_PX = 3
JPEG_QUALITY = 88
READ_SCALE = 2                 # las tiras se leen a la mitad del cuadro (540×960): alcanza para los recortes
MAX_REASONS_PER_STRIP = 3
MAX_LABEL_CHARACTERS = 26
FULL_FRAME_SHARE = 0.6         # un recorte que ocuparía más que esto del cuadro va como cuadro entero
ERROR_PREVIEW_CHARACTERS = 300
# Cuánto pesa cada tipo de momento al elegir las tiras si hay más que MOTION_MAX_STRIPS
WEIGHT_GRAPHIC_MOTION = 3
WEIGHT_SCENE = 3
WEIGHT_GRAPHIC_ENTRANCE = 2
WEIGHT_CUT = 2
WEIGHT_TEXT_ENTRANCE = 1


@dataclass(frozen=True)
class Moment:
    """Un momento de movimiento rápido: el cuadro, qué pasa, cuánto pesa y los elementos del layout que se mueven
    (vacío en un corte o una escena: esos se ven en el cuadro entero)."""
    frame: int
    reason: str
    weight: int
    elements: tuple = ()


@dataclass
class Strip:
    """Una tira: desde qué cuadro arranca, los momentos que muestra y la región del cuadro (None = entero)."""
    first: int
    moments: list = field(default_factory=list)
    region: tuple = None

    @property
    def frames(self):
        return range(self.first, self.first + MOTION_STRIP_FRAMES)

    @property
    def score(self):
        return sum(moment.weight for moment in self.moments)


@dataclass(frozen=True)
class ReviewSheets:
    """Las páginas de la hoja a tamaño celu y de las tiras de movimiento, y cuántas tiras hay."""
    phone_pages: tuple
    motion_pages: tuple
    strips: int


def review_path(reel_path, suffix, page, folder=None):
    """<carpeta>/<reel><suffix> para la primera página y <reel><suffix sin .jpg>_<n>.jpg para las demás."""
    folder = folder or os.path.join(os.path.dirname(os.path.abspath(reel_path)), REVIEW_FOLDER)
    stem = os.path.splitext(os.path.basename(reel_path))[0]
    name = stem + suffix if page == 1 else f"{stem}{os.path.splitext(suffix)[0]}_{page}.jpg"
    return os.path.join(folder, name)


def _font():
    for name in LABEL_FONT_FILES:
        try:
            return ImageFont.truetype(name, LABEL_FONT_PX)
        except OSError:
            continue
    return ImageFont.load_default(size=LABEL_FONT_PX)


def _short(text):
    return text if len(text) <= MAX_LABEL_CHARACTERS else text[:MAX_LABEL_CHARACTERS - 1] + "…"


def _label(tile, text, font, top=False):
    """Una etiqueta chica (fondo negro, letra blanca) abajo a la izquierda del cuadro, o arriba si top."""
    draw = ImageDraw.Draw(tile, "RGBA")
    left, upper, right, lower = draw.textbbox((0, 0), text, font=font)
    height = lower - upper + 2 * LABEL_PADDING_PX
    y = 0 if top else tile.height - height
    draw.rectangle((0, y, right - left + 2 * LABEL_PADDING_PX, y + height), fill=LABEL_BACKGROUND)
    draw.text((LABEL_PADDING_PX - left, y + LABEL_PADDING_PX - upper), text, font=font, fill=LABEL_TEXT)
    return tile


def _save_pages(images, columns, rows, tile_size, path_for):
    """Junta las imágenes en páginas de columns × rows y las guarda; devuelve las rutas."""
    per_page = columns * rows
    pages = []
    for page_number, first in enumerate(range(0, len(images), per_page), start=1):
        page_images = images[first:first + per_page]
        used_rows = -(-len(page_images) // columns)
        sheet = Image.new("RGB", (columns * tile_size[0], used_rows * tile_size[1]), SHEET_BACKGROUND)
        for index, image in enumerate(page_images):
            sheet.paste(image, ((index % columns) * tile_size[0], (index // columns) * tile_size[1]))
        path = path_for(page_number)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        sheet.save(path, quality=JPEG_QUALITY)
        pages.append(path)
    return pages


# ---------------------------------------------------------------- hoja a tamaño celu
def make_phone_sheet(reel_path, frames, fps, folder=None):
    """La hoja a tamaño celu con esos cuadros (los de la hoja de cuadros), sin marcas: solo el segundo. Si son más que
    PHONE_SHEET_MAX_TILES se toman repartidos parejo. Devuelve las rutas de las páginas."""
    from contact_sheet import _read_frames   # la misma lectura de una pasada que la hoja de cuadros
    frames = list(frames)
    if len(frames) > PHONE_SHEET_MAX_TILES:
        frames = [frames[round(index * (len(frames) - 1) / (PHONE_SHEET_MAX_TILES - 1))]
                  for index in range(PHONE_SHEET_MAX_TILES)]
    font = _font()
    tiles = [_label(tile.convert("RGB"), f"{frame / fps:.2f} s", font)
             for tile, frame in zip(_read_frames(reel_path, frames, PHONE_SHEET_TILE), frames)]
    return _save_pages(tiles, PHONE_SHEET_COLUMNS, PHONE_SHEET_ROWS, PHONE_SHEET_TILE,
                       lambda page: review_path(reel_path, PHONE_SHEET_SUFFIX, page, folder))


# ---------------------------------------------------------------- momentos de movimiento
def layout_moments(layout):
    """Los momentos de movimiento rápido que dice el layout: cuando entra cada bloque de texto y cada gráfico, cuando
    un gráfico se mueve más de FAST_MOTION_PX_PER_FRAME por cuadro (el cuadro más rápido de cada tramo) y cuando
    arranca cada escena."""
    moments, block_starts, scene_frames = [], {}, {}
    for element in layout.elements:
        if element.kind == KIND_FACE or not element.boxes:
            continue
        runs = visibility_runs(element.boxes)
        if element.scene:
            scene_frames.setdefault(element.scene, set()).update(element.boxes)
        if element.kind == KIND_TEXT:
            block = text_block_of(element.id) or element.id
            for first, _ in runs:
                block_starts.setdefault(block, {}).setdefault(first, []).append(element)
            continue
        for first, last in runs:
            moments.append(Moment(first, f"entra {_short(element.label)}", WEIGHT_GRAPHIC_ENTRANCE, (element,)))
            fastest, speed = None, 0.0
            for frame, _, step in graphic_steps(element.boxes, first, last):
                if step >= FAST_MOTION_PX_PER_FRAME and step > speed:
                    fastest, speed = frame, step
                elif step < FAST_MOTION_PX_PER_FRAME and fastest is not None:
                    moments.append(Moment(fastest, f"se mueve {_short(element.label)} ({speed:.0f} px/cuadro)",
                                          WEIGHT_GRAPHIC_MOTION, (element,)))
                    fastest, speed = None, 0.0
            if fastest is not None:
                moments.append(Moment(fastest, f"se mueve {_short(element.label)} ({speed:.0f} px/cuadro)",
                                      WEIGHT_GRAPHIC_MOTION, (element,)))
    for block, starts in block_starts.items():
        for first, words in starts.items():
            label = " ".join(word.label for word in words)
            moments.append(Moment(first, f"entra «{_short(label)}»", WEIGHT_TEXT_ENTRANCE, tuple(words)))
    for scene, frames in scene_frames.items():
        for first, _ in visibility_runs(frames):
            moments.append(Moment(first, f"escena «{scene}»", WEIGHT_SCENE))
    return moments


def _segment_seconds(segment):
    """(inicio, fin) de un tramo de la lista de cortes, o None si no es un par de números."""
    if not isinstance(segment, (list, tuple)) or len(segment) != 2:
        return None
    try:
        return float(segment[0]), float(segment[1])
    except (TypeError, ValueError):
        return None


def _pieces_are_readable(manifest):
    """Whether every piece of the multi-source form has segments that are pairs of numbers, and its duration."""
    for piece in manifest[MANIFEST_PIECES_KEY]:
        if not isinstance(piece, dict) or not isinstance(piece.get(MANIFEST_SEGMENTS_KEY), list):
            return False
        if any(_segment_seconds(segment) is None for segment in piece[MANIFEST_SEGMENTS_KEY]):
            return False
        try:
            float(piece.get(MANIFEST_PIECE_DURATION_KEY))
        except (TypeError, ValueError):
            return False
    return True


def cut_moments(cuts_path, fps):
    """One moment per cut of the raw file: where each segment ends in the reel (segments go one after another) and,
    in the multi-source form, also each join between pieces (reel_contracts.cut_times_in_video).
    With a broken cuts list (a segment that is not a pair of numbers) there are no cut strips: the «Cortes» check
    already says what is wrong, and the sheets are optional, so they do not stop the report."""
    if not cuts_path or not os.path.exists(cuts_path):
        return []
    try:
        with open(cuts_path, encoding="utf-8") as cuts_file:
            manifest = json.load(cuts_file)
    except (OSError, json.JSONDecodeError):
        return []   # el chequeo de cortes ya avisa qué tiene mal
    if not isinstance(manifest, dict) or MANIFEST_UNVERIFIABLE_KEY in manifest:
        return []
    if is_multi_source_manifest(manifest):
        if not _pieces_are_readable(manifest):
            return []
        return [Moment(round(time * fps), "corte", WEIGHT_CUT) for time in cut_times_in_video(manifest)]
    segments = manifest.get(MANIFEST_SEGMENTS_KEY)
    if not isinstance(segments, list):
        return []
    seconds = [_segment_seconds(segment) for segment in segments]
    if any(pair is None for pair in seconds):
        return []
    moments, elapsed = [], 0.0
    for start, end in seconds[:-1]:
        elapsed += end - start
        moments.append(Moment(round(elapsed * fps), "corte", WEIGHT_CUT))
    return moments


def _expanded_region(boxes, frame_size):
    """La región alrededor de esas cajas, con margen, de la proporción de las tiras y adentro del cuadro."""
    left, top = min(box[0] for box in boxes), min(box[1] for box in boxes)
    right, bottom = max(box[2] for box in boxes), max(box[3] for box in boxes)
    width = max(MOTION_CROP_MIN_WIDTH_PX, (right - left) * (1 + 2 * MOTION_CROP_MARGIN_RATIO))
    height = max(width * MOTION_STRIP_TILE[1] / MOTION_STRIP_TILE[0], (bottom - top) * (1 + 2 * MOTION_CROP_MARGIN_RATIO))
    width = max(width, height * MOTION_STRIP_TILE[0] / MOTION_STRIP_TILE[1])
    width, height = min(width, frame_size[0]), min(height, frame_size[1])
    center_x, center_y = (left + right) / 2, (top + bottom) / 2
    x0 = int(round(min(max(0, center_x - width / 2), frame_size[0] - width)))
    y0 = int(round(min(max(0, center_y - height / 2), frame_size[1] - height)))
    return x0, y0, x0 + int(round(width)), y0 + int(round(height))


def choose_strips(moments, frame_count, frame_size):
    """Las tiras: los momentos que caen en una misma tira van juntos; si hay más que MOTION_MAX_STRIPS quedan las que
    más pesan. Cada tira arranca MOTION_STRIP_LEAD_FRAMES antes de su primer momento y no se sale del video."""
    strips = []
    last_start = max(0, frame_count - MOTION_STRIP_FRAMES)
    for moment in sorted(moments, key=lambda item: (item.frame, -item.weight)):
        if not 0 <= moment.frame < frame_count:
            continue
        if strips and moment.frame in strips[-1].frames:
            strips[-1].moments.append(moment)
            continue
        strips.append(Strip(min(last_start, max(0, moment.frame - MOTION_STRIP_LEAD_FRAMES)), [moment]))
    if len(strips) > MOTION_MAX_STRIPS:
        kept = sorted(strips, key=lambda strip: (-strip.score, strip.first))[:MOTION_MAX_STRIPS]
        strips = sorted(kept, key=lambda strip: strip.first)
    for strip in strips:
        strip.region = _strip_region(strip, frame_size)
    return strips


def _strip_region(strip, frame_size):
    """El recorte de una tira: alrededor de lo que entra o se mueve en ella, si tiene algún gráfico y ningún corte ni
    escena (esos se ven en el cuadro entero) y si no ocupa casi todo el cuadro. None = el cuadro entero."""
    if any(not moment.elements for moment in strip.moments):
        return None
    elements = {element for moment in strip.moments for element in moment.elements}
    if not any(element.kind == KIND_GRAPHIC for element in elements):
        return None
    boxes = [element.boxes[frame] for element in elements for frame in strip.frames if frame in element.boxes]
    if not boxes:
        return None
    region = _expanded_region(boxes, frame_size)
    area = (region[2] - region[0]) * (region[3] - region[1])
    return None if area > FULL_FRAME_SHARE * frame_size[0] * frame_size[1] else region


# ---------------------------------------------------------------- tiras de movimiento
def _stream_frames(reel_path, frames, size):
    """Los cuadros pedidos (en orden, sin repetir), achicados a size, de a uno y en una sola pasada de ffmpeg."""
    width, height = size
    selection = "+".join(f"eq(n\\,{frame})" for frame in frames)
    process = subprocess.Popen([FFMPEG, "-v", "error", "-i", reel_path, "-vf", f"select='{selection}',scale={width}:{height}",
                                "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    frame_bytes = width * height * 3
    try:
        for frame in frames:
            data = process.stdout.read(frame_bytes)
            if len(data) < frame_bytes:
                messages = process.stderr.read().decode(errors="replace").strip()[:ERROR_PREVIEW_CHARACTERS]
                raise RuntimeError(f"review_sheets: ffmpeg no devolvió el cuadro {frame} de «{reel_path}» para las tiras "
                                   f"de movimiento ({messages or '¿el video es más corto que su layout?'})")
            yield frame, Image.fromarray(np.frombuffer(data, np.uint8).reshape(height, width, 3))
    finally:
        process.stdout.close()
        process.kill()
        process.wait()
        process.stderr.close()


def _strip_tile(image, region, frame_size):
    """El cuadro (leído a 1/READ_SCALE) recortado a region (en píxeles del reel) y llevado al tamaño de la tira."""
    if region is not None:
        image = image.crop(tuple(int(round(value / READ_SCALE)) for value in region))
    else:
        image = image.crop((0, 0, frame_size[0] // READ_SCALE, frame_size[1] // READ_SCALE))
    filter_ = Image.Resampling.NEAREST if image.width < MOTION_STRIP_TILE[0] else Image.Resampling.LANCZOS
    return image.resize(MOTION_STRIP_TILE, filter_)


def make_motion_strips(reel_path, fps, frame_count, frame_size, layout=None, cuts_path=None, folder=None):
    """Las tiras de movimiento (ver el docstring del módulo). Devuelve (rutas de las páginas, tiras)."""
    moments = (layout_moments(layout) if layout is not None else []) + cut_moments(cuts_path, fps)
    strips = choose_strips(moments, frame_count, frame_size)
    if not strips:
        return [], []
    wanted = sorted({frame for strip in strips for frame in strip.frames if frame < frame_count})
    read_size = (frame_size[0] // READ_SCALE, frame_size[1] // READ_SCALE)
    tiles = {}
    for frame, image in _stream_frames(reel_path, wanted, read_size):
        for index, strip in enumerate(strips):
            if frame in strip.frames:
                tiles[(index, frame)] = _strip_tile(image, strip.region, frame_size)
    font = _font()
    rows = []
    row_size = (MOTION_STRIP_FRAMES * MOTION_STRIP_TILE[0], STRIP_LABEL_HEIGHT_PX + MOTION_STRIP_TILE[1])
    for index, strip in enumerate(strips):
        row = Image.new("RGB", row_size, SHEET_BACKGROUND)
        moment_frames = {moment.frame for moment in strip.moments}
        reasons = list(dict.fromkeys(moment.reason for moment in strip.moments))
        extra = f" (+{len(reasons) - MAX_REASONS_PER_STRIP})" if len(reasons) > MAX_REASONS_PER_STRIP else ""
        crop = " · recorte" if strip.region is not None else ""
        title = f"{strip.first / fps:.2f} s · " + "; ".join(reasons[:MAX_REASONS_PER_STRIP]) + extra + crop
        ImageDraw.Draw(row).text((LABEL_PADDING_PX, LABEL_PADDING_PX), title, font=font, fill=LABEL_TEXT)
        for column, frame in enumerate(strip.frames):
            tile = tiles.get((index, frame))
            if tile is None:
                continue
            tile = _label(tile.copy(), f"{frame / fps:.2f}", font)
            if frame in moment_frames:
                ImageDraw.Draw(tile).rectangle((0, 0, tile.width - 1, tile.height - 1), outline=MOMENT_OUTLINE,
                                               width=MOMENT_OUTLINE_PX)
            row.paste(tile, (column * MOTION_STRIP_TILE[0], STRIP_LABEL_HEIGHT_PX))
        rows.append(row)
    pages = _save_pages(rows, 1, MOTION_STRIPS_PER_PAGE, row_size,
                        lambda page: review_path(reel_path, MOTION_SHEET_SUFFIX, page, folder))
    return pages, strips


def complete_caption_frames(frames, layout):
    """Reserve a phone sample with all the words of each highlighted stack on screen."""
    blocks = {}
    for word in layout.elements:
        block = text_block_of(word.id)
        if block and word.kind == KIND_TEXT and word.boxes:
            blocks.setdefault(block, []).append(word)
    required = set()
    transitions = {round(time * layout.fps) for time in layout.transitions}
    for words in blocks.values():
        if len(words) < 2 or not any(word.weight == "heavy" for word in words):
            continue
        shared = sorted(set.intersection(*(set(word.boxes) for word in words)))
        if shared:
            clean = [frame for frame in shared if frame not in transitions] or shared
            required.add(clean[len(clean) // 2])
    # Lists may span multiple text blocks. Preserve each handoff as well as the complete list.
    from editorial_lint.constants import ENUMERATED_CONCEPTS
    ordered = sorted((word for group in blocks.values() for word in group),
                     key=lambda word: (min(word.boxes), word.id))
    labels = [word.label.casefold().strip(".,;:¿?") for word in ordered]
    for concept in ENUMERATED_CONCEPTS:
        tokens = concept.split()
        for index in range(len(ordered) - len(tokens) + 1):
            if labels[index:index + len(tokens)] != tokens:
                continue
            items = [word for word in ordered[index:index + len(tokens)] if word.label.casefold() != "y"]
            for position, word in enumerate(items):
                stop = min(items[position + 1].boxes) if position + 1 < len(items) else layout.frame_count
                active = sorted(frame for frame in word.boxes if frame < stop and frame not in transitions)
                if active:
                    required.add(active[len(active) // 2])
    # Keep the full sequence in the motion strips. Prefer a settled caption on the phone sheet.
    nearby = {frame + delta for frame in required for delta in (-1, 0, 1)}
    samples = set(frames)
    other = sorted(samples - nearby - transitions)
    if not other and not required:
        return sorted(samples)
    available = PHONE_SHEET_MAX_TILES - len(required)
    if available <= 0:
        return sorted(required)
    if len(other) > available:
        other = [other[round(index * (len(other) - 1) / max(1, available - 1))] for index in range(available)]
    return sorted(required.union(other))


def make_review_sheets(reel_path, fps, frame_count, frame_size, phone_frames, layout=None, cuts_path=None,
                       folder=None):
    """La hoja a tamaño celu (con phone_frames, los cuadros de la hoja de cuadros) y las tiras de movimiento."""
    if layout:
        phone_frames = complete_caption_frames(phone_frames, layout)
    phone_pages = make_phone_sheet(reel_path, phone_frames, fps, folder)
    motion_pages, strips = make_motion_strips(reel_path, fps, frame_count, frame_size, layout, cuts_path, folder)
    return ReviewSheets(tuple(phone_pages), tuple(motion_pages), len(strips))
