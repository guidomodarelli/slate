"""Escenas: cada una dibuja la base de un tramo del reel (vos hablando, la ventana de presentación, el celular,
el mapa con tarjetas, la pantalla «analizando» o la carpeta).

Lo que una escena dibuja encima de su fondo (el celular, las tarjetas, la carpeta con sus documentos y el cursor; en
system_scene.py, el robotito y sus objetos) lo dice layout_parts(tiempo): el render lo anota en el layout como un
gráfico más (el verificador lo controla contra las zonas de Instagram) y safe_layout.warn_about_scenes avisa antes de
dibujar. Sale de las mismas cuentas con que la escena lo dibuja. No va lo que es fondo: el video a pantalla completa,
la franja de la ventana de presentación (casi del ancho del cuadro, con los recuadros que siguen los ojos), el
pergamino con su línea roja ni el texto que corre en «analizando». Tampoco lo que está entrando o yéndose con la
cámara: el celular mientras la cámara entra en su pantalla, la carpeta mientras la cámara entra en ella, un documento
mientras cae, el cursor hasta que llega a la carpeta y, en el mapa, una tarjeta que el borde del cuadro corta (la
cámara está pasando).
"""
import bisect
from decimal import Decimal
import math
import random
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

from constants import (ANALYSIS_BACKGROUND_BOTTOM, ANALYSIS_BACKGROUND_TOP, ANALYSIS_SCAN, ANALYSIS_TEXT_BRIGHT,
                       ANALYSIS_TEXT_DIM, CANVAS_HEIGHT, CANVAS_SIZE, CANVAS_WIDTH, EYE_SPAN_SOURCE_PX, FONT_MONO,
                       FRAMES_PER_SECOND, PATH_RED, YELLOW, ZOOM_BLUR_FRAMES, ZOOM_BLUR_STRENGTH)
from disk_cache import cache_key, cached_image, source_fingerprint
from effects import directional_blur_frame, scale_about, zoom_blur
from layout_record import KIND_TEXT, active_recorder, collect_pastes, ink_box, paints_ink, placed_ink_box
from framing import apply_framing, apply_framing_to_size, coverage_zoom, crop_center, map_point
from graphics import (CARD_RADIUS_PX, CARD_ROTATION_EPSILON_DEG, FOLDER_BODY_BOX, FOLDER_IMAGE_SIZE, PHONE_SCREEN_SIZE,
                      PhoneMockup, draw_eye_boxes, draw_folder, draw_folder_caption, folder_caption_box, make_card,
                      make_cursor, make_parchment, make_pill, ui_background, vignette_image, vignette_mask)
from motion import (clamp01, ease_in_cubic, ease_in_out_cubic, ease_out_back, ease_out_cubic, gaussian_blur_rgba,
                    lerp, multiply_alpha, paste_rgba)
from reel_contracts import FACE_ABOVE_EYES_EYE_SPANS, FACE_BELOW_EYES_EYE_SPANS, FACE_HALF_WIDTH_EYE_SPANS
from segmentation import person_mask
from typography import load_font
from ui_elements import DOCUMENT_HEIGHT_RATIO, DOCUMENT_WIDTH_PX, make_document

FRAME_SECONDS = 1 / FRAMES_PER_SECOND
FRAME_TIME_EPSILON = 1e-6


def _kebab_name(name):
    return "".join(f"-{character.lower()}" if character.isupper() and index else character.lower()
                   for index, character in enumerate(name))
CARD_ENTRANCE_SECONDS = 0.32
PILL_ENTRANCE_SECONDS = 0.18
PATH_WIDTH_PX = 10
PATH_SAMPLES_PER_SEGMENT = 24
OFFSCREEN_MARGIN_PX = 900
CAMERA_BLUR_SHUTTER = 0.4
CAMERA_BLUR_MAX_PX = 45
DOCUMENT_HEADROOM_PX = 1100
DOCUMENT_FALL_SECONDS = 0.34
DOCUMENT_FALL_DISTANCE_PX = 1000
FOLDER_BOUNCE_SECONDS = 0.16
FOLDER_BOUNCE_AMOUNT = 0.04
# The layout's approximate face box is measured in eye spans (FACE_*_EYE_SPANS): a contract with the verifier, which
# finds the eyes inside the box with the same numbers (reel_contracts.py).
# Cómo se llaman en el layout los gráficos de las escenas (el verificador los nombra así al avisar)
PHONE_PART_LABEL = "celular"
FOLDER_PART_LABEL = "carpeta «{caption}»"
CURSOR_PART_LABEL = "cursor de la carpeta"
MAP_CARD_PLACE = "del mapa"
ANALYSIS_CARD_PLACE = "de la pantalla «analizando»"
# Una tarjeta aparece desde un poco antes de su momento (MapScene y AnalysisScene la empiezan a dibujar ahí)
CARD_EARLY_SECONDS = 0.02
CARD_SCALE_FROM = 0.72
CARD_ROTATION_FROM = 2.2   # entra con el doble (y un poco más) de su giro
CARD_BLUR_FROM_PX = 10
CARD_FADE_SPEED = 2.5      # llega a opaca en el primer 40 % de la entrada
CARD_RESIZE_EPSILON = 0.01
FOLDER_INTRO_SECONDS = 0.28
FOLDER_OPEN_SECONDS = 0.34
FOLDER_SCALE_FROM = 0.78
FOLDER_FADE_SPEED = 2.5          # como las tarjetas: opaca en el primer 40 % de la entrada
FOLDER_CAPTION_RAISE_PX = 30     # el nombre de la carpeta sube un poco sobre el borde de abajo de su imagen
DOCUMENT_ROTATION_EPSILON_DEG = 0.2
DOCUMENT_RESTING_DEPTH_PX = 278  # el centro de un documento que ya cayó, debajo del borde de arriba de la carpeta
DOCUMENT_FALL_SPIN = 3.0         # cae con el triple de su giro
DOCUMENT_OPEN_SPIN = 0.6         # al abrirse la carpeta, gira un 60 % más
DOCUMENT_RISE_PX = 150           # al abrirse la carpeta, el primero sube esto…
DOCUMENT_RISE_STEP_PX = 30       # … y cada uno de los siguientes, esto más
DOCUMENT_OPEN_SPREAD = 0.4       # y se separan un 40 % más a lo ancho
CURSOR_START_DELAY_SECONDS = 0.1
CURSOR_ARRIVES_BEFORE_CLICK_SECONDS = 0.06
CURSOR_PRESS_SECONDS = 0.1
CURSOR_PRESSED_SCALE = 0.86


@dataclass(frozen=True)
class ScenePart:
    """Un gráfico que una escena dibuja encima de su fondo, con su caja de tinta en el cuadro (x0, y0, x1, y1:
    enteros, x1/y1 exclusivos, sin recortar al cuadro). id es único en el reel; label, cómo se lo nombra al avisar.
    Si son letras (un título o un letrero), look (layout_record.LetterLook) dice su color y su grosor: en la zona de
    precaución de arriba se juzgan como un texto."""
    id: str
    label: str
    box: tuple
    look: object = None


def _whole_pixels(box):
    """La caja llevada a píxeles enteros sin achicarla (para abajo el principio, para arriba el final)."""
    return (math.floor(box[0]), math.floor(box[1]), math.ceil(box[2]), math.ceil(box[3]))


def visible_parts(parts):
    """Las partes que tienen algún píxel adentro del cuadro, en píxeles enteros: lo que queda entero afuera no se ve
    ni se anota (como las etiquetas de las tarjetas)."""
    kept = []
    for part in parts:
        if part.box is None:
            continue
        box = _whole_pixels(part.box)
        if box[0] < box[2] and box[1] < box[3] and _touches_canvas(box):
            kept.append(ScenePart(part.id, part.label, box, part.look))
    return kept


def _inside_canvas(box):
    """¿La caja entera cae adentro del cuadro de salida?"""
    return box[0] >= 0 and box[1] >= 0 and box[2] <= CANVAS_WIDTH and box[3] <= CANVAS_HEIGHT


def _rotated_extent(half_width, half_height, rotation_deg, radius=0.0):
    """La mitad del ancho y del alto de la caja de un rectángulo (con esquinas redondeadas de ese radio) girado."""
    radians = math.radians(rotation_deg)
    cosine, sine = abs(math.cos(radians)), abs(math.sin(radians))
    inner_width, inner_height = half_width - radius, half_height - radius
    return (inner_width * cosine + inner_height * sine + radius, inner_width * sine + inner_height * cosine + radius)


@dataclass
class FrameContext:
    """Todo lo que una escena necesita para dibujar un cuadro. eye_span es la distancia entre los ojos en píxeles del
    crudo (la caja de la cara y los recuadros de los ojos se miden con ella): la que midió el render
    (face_size.py) o, por defecto, la de una cara de cerca."""
    time: float
    display: Image.Image
    analysis: np.ndarray
    eye_center: tuple
    _source_mask: Image.Image = None
    eye_span: float = EYE_SPAN_SOURCE_PX

    def source_mask(self):
        """Máscara de la persona a la resolución del cuadro de análisis (la mitad del crudo): se encuadra con
        source_mask_scale() sin agrandarla antes."""
        if self._source_mask is None:
            self._source_mask = person_mask(self.analysis, self.eye_center)
        return self._source_mask

    def source_mask_scale(self):
        return self.source_mask().width / CANVAS_WIDTH


def scene_frames(scene, frame_count=None):
    """Frames in [start, end). Keep decimal cut times exact, e.g. 0.28 s is frame 7 at 25 fps."""
    first = math.ceil(Decimal(str(scene.start)) * FRAMES_PER_SECOND)
    stop = math.ceil(Decimal(str(scene.end)) * FRAMES_PER_SECOND)
    if frame_count is not None:
        first, stop = max(0, first), min(frame_count, stop)
    return range(first, stop)


class Scene:
    supports_subject_mask = False

    def __init__(self, start, end):
        self.start = start
        self.end = end

    def progress(self, time):
        return clamp01((time - self.start) / max(1e-6, self.end - self.start))

    def render(self, context):
        raise NotImplementedError

    def subject_mask(self, context):
        return None

    def eye_point(self, context):
        """Dónde queda el centro de los ojos en el cuadro (x, y), o None si en esta escena no se ve a cámara."""
        return None

    def face_box(self, context):
        """Dónde queda la cara en el cuadro (x0, y0, x1, y1), o None si en esta escena no se ve a cámara."""
        return None

    def layout_parts(self, time):
        """Los gráficos que la escena dibuja encima de su fondo en ese momento (ScenePart), sin los que quedan enteros
        afuera del cuadro. El render los anota en el layout y el plan avisa antes de dibujar si alguno cae en una zona
        de Instagram. Por defecto, ninguno (la escena es solo fondo)."""
        return []

    def _part_id(self, name):
        """El id en el layout de una parte de esta escena (la escena se nombra por cuándo empieza: es única)."""
        return f"{_kebab_name(type(self).__name__)}-{round(self.start * 100):05d}-{name}"

    def _card_layout_id(self, card_index):
        """El id en el layout de una tarjeta de esta escena; su etiqueta y sus textos lo llevan de prefijo."""
        return self._part_id(f"card-{card_index}")


def _face_box_around(eye_x, eye_y, source_to_canvas, eye_span=EYE_SPAN_SOURCE_PX):
    """Caja aproximada de la cara (de la frente al mentón) alrededor del centro de los ojos, con la escala del crudo
    al cuadro. Las proporciones salen de la distancia entre los ojos en el crudo (eye_span: la del contexto del cuadro,
    FrameContext.eye_span; por defecto, la de una cara de cerca)."""
    span = eye_span * source_to_canvas
    return (eye_x - FACE_HALF_WIDTH_EYE_SPANS * span, eye_y - FACE_ABOVE_EYES_EYE_SPANS * span,
            eye_x + FACE_HALF_WIDTH_EYE_SPANS * span, eye_y + FACE_BELOW_EYES_EYE_SPANS * span)


class GraphicCutaway(Scene):
    """Opt into an optional eye-tracked inset without changing other scene types."""
    speaker_cutaway = True
    speaker_corner = None

    def eye_point(self, context):
        if self.speaker_corner is not None:
            from speaker_window import geometry
            return geometry(context, self.speaker_corner)[1]

    def face_box(self, context):
        if self.speaker_corner is not None:
            from speaker_window import geometry
            _, eyes, scale = geometry(context, self.speaker_corner)
            return _face_box_around(*eyes, scale, context.eye_span)


class TalkingScene(Scene):
    """You talking, with cuts between "angles" (zoom, position and rotation) and a zoom blur on the ZOOM_BLUR_FRAMES
    frames on each side of every cut (Guido, 03/12/2026: the transitions come back)."""
    supports_subject_mask = True

    def __init__(self, start, end, timeline):
        super().__init__(start, end)
        self.timeline = timeline

    def render(self, context):
        framing, zoom, since_change, until_change = self.timeline.at(context.time)
        image = apply_framing(context.display, framing, zoom)
        window = ZOOM_BLUR_FRAMES * FRAME_SECONDS
        strength = 0.0
        if since_change < window and context.time > 0:
            strength = ZOOM_BLUR_STRENGTH * (1 - since_change / window)
        if until_change < window:
            strength = max(strength, ZOOM_BLUR_STRENGTH * (1 - until_change / window))
        if strength > 0:
            image = zoom_blur(image, strength, (framing.face_x, framing.face_y))
        return image

    def subject_mask(self, context):
        framing, zoom, _, _ = self.timeline.at(context.time)
        return apply_framing(context.source_mask(), framing, zoom, source_scale=context.source_mask_scale())

    def eye_point(self, context):
        framing, zoom, _, _ = self.timeline.at(context.time)
        return map_point(framing, zoom, context.eye_center)

    def face_box(self, context):
        _, zoom, _, _ = self.timeline.at(context.time)
        return _face_box_around(*self.eye_point(context), zoom, context.eye_span)


class TakeScene(TalkingScene):
    """A take without a voice. The person can be missing: the face only counts in the frames where it was detected."""

    def __init__(self, start, end, timeline, face_frames=()):
        super().__init__(start, end, timeline)
        self.face_frames = frozenset(face_frames)

    def _shows_face(self, context):
        return round(context.time / FRAME_SECONDS) in self.face_frames

    def eye_point(self, context):
        return super().eye_point(context) if self._shows_face(context) else None

    def face_box(self, context):
        return _face_box_around(*super().eye_point(context), self.timeline.at(context.time)[1], context.eye_span) \
            if self._shows_face(context) else None


class IntroWindowScene(Scene):
    """Presentación: el video en una ventana con barras negras, un círculo oscuro detrás de la cabeza y
    recuadros amarillos que siguen los ojos."""

    def __init__(self, start, end, framing, eye_boxes_start, band_top=285, band_height=1350, scale_from=1.05,
                 scale_to=0.97, drift_from=-36, drift_to=24, backdrop_radius=360):
        super().__init__(start, end)
        self.framing = framing
        # Solo se ve la franja de la ventana, así que no hace falta cubrir el lienzo entero: se respeta el zoom pedido.
        self.base_zoom = framing.zoom
        self.eye_boxes_start = eye_boxes_start
        self.band_top = band_top
        self.band_height = band_height
        self.scale_from, self.scale_to = scale_from, scale_to
        self.drift_from, self.drift_to = drift_from, drift_to
        self.backdrop_radius = backdrop_radius

    def _zoom(self, time):
        return self.base_zoom + self.framing.push_per_second * (time - self.start)

    def _band_placement(self, time):
        """(escala de la franja, izquierda, arriba): dónde queda la ventana en el cuadro en ese momento."""
        scale = lerp(self.scale_from, self.scale_to, ease_out_cubic(self.progress(time)))
        width, height = int(CANVAS_WIDTH * scale), int(self.band_height * scale)
        left = (CANVAS_WIDTH - width) // 2
        top = int((CANVAS_HEIGHT - height) // 2 + lerp(self.drift_from, self.drift_to, self.progress(time)))
        return scale, left, top

    def eye_point(self, context):
        eye_x, eye_y = map_point(self.framing, self._zoom(context.time), context.eye_center)
        scale, left, top = self._band_placement(context.time)
        return left + eye_x * scale, top + (eye_y - self.band_top) * scale

    def face_box(self, context):
        scale, _, _ = self._band_placement(context.time)
        return _face_box_around(*self.eye_point(context), self._zoom(context.time) * scale, context.eye_span)

    def render(self, context):
        time = context.time
        zoom = self._zoom(time)
        content = apply_framing(context.display, self.framing, zoom)
        subject = apply_framing(context.source_mask(), self.framing, zoom, source_scale=context.source_mask_scale())
        eye_x, eye_y = map_point(self.framing, zoom, context.eye_center)
        circle = Image.new("L", CANVAS_SIZE, 0)
        head_y = eye_y + 30 * zoom
        ImageDraw.Draw(circle).ellipse([eye_x - self.backdrop_radius, head_y - self.backdrop_radius,
                                        eye_x + self.backdrop_radius, head_y + self.backdrop_radius], fill=255)
        backdrop = ImageChops.multiply(circle.filter(ImageFilter.GaussianBlur(4)), ImageChops.invert(subject))
        content = Image.composite(ImageEnhance.Brightness(content).enhance(0.45), content, backdrop)
        band = content.crop((0, self.band_top, CANVAS_WIDTH, self.band_top + self.band_height))
        scale, left, top = self._band_placement(time)
        band = band.resize((int(CANVAS_WIDTH * scale), int(self.band_height * scale)), Image.Resampling.BILINEAR)
        canvas = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 255))
        canvas.paste(band, (left, top))
        eye_on_canvas = (left + eye_x * scale, top + (eye_y - self.band_top) * scale)
        draw_eye_boxes(canvas, eye_on_canvas, context.eye_span * zoom * scale, -3 - self.framing.rotation_deg,
                       (time - self.eye_boxes_start) / 0.25)
        return canvas.convert("RGB")


class PhoneScene(Scene):
    """El video adentro de un celular sobre fondo claro: entra chico y desenfocado, crece, y al final la pantalla
    se agranda hasta llenar el cuadro (zoom hacia adentro del celular).

    Con screen_renderer, la pantalla muestra otra cosa (por ejemplo, tu perfil y tu reel); recibe tu video ya
    encuadrado para usarlo adentro.
    """

    def __init__(self, start, end, screen_framing, inner_blocks, center=(540, 980), entrance_seconds=0.45,
                 exit_seconds=0.24, scale_from=0.50, scale_settled=0.84, scale_hold=0.90, scale_fill=2.06,
                 screen_renderer=None):
        super().__init__(start, end)
        self.screen_framing = screen_framing
        self.base_zoom = coverage_zoom(screen_framing, screen_framing.zoom)
        self.inner_blocks = inner_blocks
        self.screen_renderer = screen_renderer
        self.center = center
        self.entrance_seconds = entrance_seconds
        self.exit_seconds = exit_seconds
        self.scale_from, self.scale_settled, self.scale_hold, self.scale_fill = scale_from, scale_settled, scale_hold, scale_fill
        self.mockup = PhoneMockup()
        self.phone_ink = ink_box(self.mockup.body)   # la pantalla y la isla van adentro del cuerpo

    def _exiting(self, time):
        """¿Ya empezó la salida (la pantalla se agranda hasta llenar el cuadro)?"""
        return self.end - time < self.exit_seconds

    def _scale_and_blur(self, time):
        elapsed, remaining = time - self.start, self.end - time
        if self._exiting(time):
            progress = ease_in_cubic(clamp01(1 - remaining / self.exit_seconds))
            return lerp(self.scale_hold, self.scale_fill, progress), 16 * progress
        if elapsed < self.entrance_seconds:
            progress = clamp01(elapsed / self.entrance_seconds)
            return lerp(self.scale_from, self.scale_settled, ease_out_cubic(progress)), 12 * (1 - progress) ** 2
        middle = clamp01((elapsed - self.entrance_seconds) / max(1e-6, self.end - self.start - self.entrance_seconds - self.exit_seconds))
        return lerp(self.scale_settled, self.scale_hold, middle), 0.0

    def _phone_placement(self, scale):
        """(ancho, alto, izquierda, arriba) del celular en el cuadro con esa escala: centrado en self.center."""
        width, height = int(self.mockup.size[0] * scale), int(self.mockup.size[1] * scale)
        return width, height, self.center[0] - width / 2, self.center[1] - height / 2

    def layout_parts(self, time):
        """El celular, salvo en la salida: ahí la cámara entra en su pantalla y deja de ser un gráfico (es la
        transición a pantalla completa)."""
        if self._exiting(time):
            return []
        scale, _ = self._scale_and_blur(time)
        width, height, left, top = self._phone_placement(scale)
        scale_x, scale_y = width / self.mockup.size[0], height / self.mockup.size[1]
        left, top = int(round(left)), int(round(top))
        x0, y0, x1, y1 = self.phone_ink
        box = (left + x0 * scale_x, top + y0 * scale_y, left + x1 * scale_x, top + y1 * scale_y)
        return visible_parts([ScenePart(self._part_id("phone"), PHONE_PART_LABEL, box)])

    def _screen(self, display, time):
        """Tu video encuadrado y recortado al tamaño de la pantalla del celular."""
        zoom = self.base_zoom + self.screen_framing.push_per_second * (time - self.start)
        framed = apply_framing(display, self.screen_framing, zoom)
        return crop_center(framed, PHONE_SCREEN_SIZE[0] / PHONE_SCREEN_SIZE[1]).resize(PHONE_SCREEN_SIZE, Image.Resampling.BILINEAR)

    def prime(self, read_display, eye_center_at):
        """Antes de dibujar: lo que la pantalla guarda de un cuadro fijo (la miniatura del reel y, sin foto de perfil,
        la foto de respaldo) se arma acá, con el cuadro de ese momento (read_display(tiempo) → imagen) y los ojos de ese
        cuadro (eye_center_at(tiempo)), y no con el primero que toque dibujar."""
        renderer = self.screen_renderer
        if renderer is None or not hasattr(renderer, "prime"):
            return
        time = math.ceil(renderer.thumbnail_time * FRAMES_PER_SECOND - FRAME_TIME_EPSILON) / FRAMES_PER_SECOND
        display = read_display(time)
        renderer.prime(self._screen(display, time), FrameContext(time, display, None, eye_center_at(time)))

    def render(self, context):
        time = context.time
        screen = self._screen(context.display, time)
        if self.screen_renderer is not None:
            screen = self.screen_renderer.render(context, time, screen)
        screen = screen.convert("RGBA")
        for block in self.inner_blocks:   # los textos de adentro van adelantados, como todos (moment_at)
            block.draw(screen, block.moment_at(time))
        phone = self.mockup.compose(screen)
        scale, blur = self._scale_and_blur(time)
        canvas = ui_background().convert("RGBA")
        shadow_size = (int(self.mockup.shadow.width * scale), int(self.mockup.shadow.height * scale))
        shadow = Image.new("RGBA", shadow_size, (0, 0, 0, 255))
        shadow.putalpha(self.mockup.shadow.resize(shadow_size, Image.Resampling.BILINEAR))
        paste_rgba(canvas, shadow, self.center[0] - shadow_size[0] / 2, self.center[1] - shadow_size[1] / 2)
        width, height, left, top = self._phone_placement(scale)
        phone = phone.resize((width, height), Image.Resampling.BILINEAR)
        if blur > 0.5:
            phone = gaussian_blur_rgba(phone, blur)
        paste_rgba(canvas, phone, left, top)
        return canvas.convert("RGB")


@dataclass
class MapCard:
    """Tarjeta de video sobre el mapa, con etiqueta opcional y textos propios adentro."""
    world_center: tuple
    size: tuple
    rotation_deg: float
    start: float
    content_framing: object
    label: str = None
    label_start: float = None
    inner_blocks: list = field(default_factory=list)


def _catmull_rom(points, samples):
    """Curva suave que pasa por todos los puntos (para la línea roja del mapa)."""
    padded = [points[0]] + list(points) + [points[-1]]
    curve = []
    for index in range(1, len(padded) - 2):
        p0, p1, p2, p3 = padded[index - 1], padded[index], padded[index + 1], padded[index + 2]
        segment = []
        for step in range(samples + 1):
            t = step / samples
            segment.append(tuple(0.5 * ((2 * p1[axis]) + (-p0[axis] + p2[axis]) * t
                                        + (2 * p0[axis] - 5 * p1[axis] + 4 * p2[axis] - p3[axis]) * t ** 2
                                        + (-p0[axis] + 3 * p1[axis] - 3 * p2[axis] + p3[axis]) * t ** 3) for axis in (0, 1)))
        curve.append(segment)
    return curve


def _card_box_on_frame(box, card_size, rotation_deg, scale, center_x, center_y):
    """Una caja de adentro de la tarjeta (en píxeles de la tarjeta) llevada al cuadro: la tarjeta gira rotation_deg
    (antihorario, como Image.rotate), se escala y queda centrada en (center_x, center_y)."""
    radians = math.radians(rotation_deg)
    cosine, sine = math.cos(radians), math.sin(radians)
    points = []
    for x, y in ((box[0], box[1]), (box[2], box[1]), (box[0], box[3]), (box[2], box[3])):
        offset_x, offset_y = x - card_size[0] / 2, y - card_size[1] / 2
        points.append((center_x + scale * (offset_x * cosine + offset_y * sine),
                       center_y + scale * (-offset_x * sine + offset_y * cosine)))
    return (min(x for x, _ in points), min(y for _, y in points), max(x for x, _ in points), max(y for _, y in points))


def _touches_canvas(box):
    """¿La caja (x0, y0, x1, y1, x1/y1 exclusivos) tiene algún píxel adentro del cuadro de salida?"""
    return box[0] < CANVAS_WIDTH and box[2] > 0 and box[1] < CANVAS_HEIGHT and box[3] > 0


def _visible_in(box, size):
    """La parte de la caja (x0, y0, x1, y1) que cae adentro de una imagen de ese tamaño, o None si queda toda afuera:
    lo que paste_rgba recorta al pegar no se pinta."""
    x0, y0, x1, y1 = max(0, box[0]), max(0, box[1]), min(size[0], box[2]), min(size[1], box[3])
    return (x0, y0, x1, y1) if x0 < x1 and y0 < y1 else None


def _card_on_screen(center_y):
    """¿La tarjeta está lo bastante cerca del cuadro como para dibujarla? (lejos, la cámara del mapa ni la muestra)"""
    return -OFFSCREEN_MARGIN_PX < center_y < CANVAS_HEIGHT + OFFSCREEN_MARGIN_PX


def _card_pose(card, time):
    """(avance de la entrada, giro, escala, opacidad) de la tarjeta en ese momento: entra más girada, más chica, con
    rebote, desenfocada y transparente, y queda con su giro y su tamaño."""
    progress = clamp01((time - card.start) / CARD_ENTRANCE_SECONDS)
    rotation_deg = card.rotation_deg * lerp(CARD_ROTATION_FROM, 1.0, ease_out_cubic(progress))
    scale = lerp(CARD_SCALE_FROM, 1.0, ease_out_back(progress))
    return progress, rotation_deg, scale, clamp01(progress * CARD_FADE_SPEED)


def _card_is_resized(scale):
    """La imagen de la tarjeta se agranda o se achica solo si la escala se aleja de 1 (si no, va como está)."""
    return abs(scale - 1) > CARD_RESIZE_EPSILON


def card_box_on_frame(card, time, center_x, center_y):
    """La caja de tinta de la tarjeta centrada en (center_x, center_y) del cuadro en ese momento: su rectángulo
    redondeado con el giro y la escala de _card_pose (la sombra no llega a pintar tinta). None si todavía es casi
    transparente (al empezar la entrada)."""
    _, rotation_deg, scale, opacity = _card_pose(card, time)
    if not paints_ink(opacity):
        return None
    if not _card_is_resized(scale):
        scale = 1.0
    if abs(rotation_deg) <= CARD_ROTATION_EPSILON_DEG:
        rotation_deg = 0.0
    half_width, half_height = _rotated_extent(card.size[0] / 2, card.size[1] / 2, rotation_deg, CARD_RADIUS_PX)
    return (center_x - half_width * scale, center_y - half_height * scale,
            center_x + half_width * scale, center_y + half_height * scale)


def _card_label(card, card_index, place):
    """Cómo se nombra una tarjeta al avisar: por su etiqueta, o por su número si no tiene."""
    return f"tarjeta «{card.label}» {place}" if card.label else f"tarjeta {card_index} {place}"


def draw_video_card(canvas, card, zoom, context, center_x, center_y, layout_id=None):
    """Tarjeta redondeada con tu video (entra con rebote y desenfoque) y su etiqueta tipo píldora. Si el render está
    registrando el layout, anota el texto de adentro y la etiqueta en coordenadas del cuadro (layout_id los nombra):
    lo que queda entero afuera del cuadro no se anota (no se ve), y lo que se ve en parte va con su caja entera. El
    texto de adentro cuenta solo hasta el borde de la tarjeta: lo que se sale (por ejemplo, mientras entra deslizándose)
    no se pinta, y si queda entero afuera no se anota. La tarjeta misma la anota la escena (layout_parts, con
    card_box_on_frame): la misma cuenta sirve para avisar antes de dibujar."""
    time = context.time
    if not _card_on_screen(center_y):
        return
    progress, rotation_deg, scale, opacity = _card_pose(card, time)
    content = apply_framing_to_size(context.display, card.content_framing, zoom, card.size).convert("RGBA")
    inner_boxes = []
    for block in card.inner_blocks:
        with collect_pastes(content) as boxes:
            block.draw(content, block.moment_at(time))
        inner_boxes.append((block, [part for part in (_visible_in(box, content.size) for box in boxes) if part]))
    image = make_card(content, card.size, rotation_deg=rotation_deg)
    if _card_is_resized(scale):
        image = image.resize((int(image.width * scale), int(image.height * scale)), Image.Resampling.BILINEAR)
    if progress < 1:
        image = multiply_alpha(gaussian_blur_rgba(image, CARD_BLUR_FROM_PX * (1 - progress)), opacity)
    paste_rgba(canvas, image, center_x - image.width / 2, center_y - image.height / 2)
    if card.label and time >= card.label_start:
        pill_progress = clamp01((time - card.label_start) / PILL_ENTRANCE_SECONDS)
        pill = make_pill(card.label)
        pill_scale = lerp(0.6, 1.0, ease_out_back(pill_progress))
        pill = pill.resize((max(1, int(pill.width * pill_scale)), max(1, int(pill.height * pill_scale))), Image.Resampling.BILINEAR)
        pill = multiply_alpha(pill, clamp01(pill_progress * 3))
        pill_center_y = center_y + card.size[1] * scale / 2 + 6
        paste_rgba(canvas, pill, center_x - pill.width / 2, pill_center_y - pill.height / 2)
        pill_box = ink_box(pill)
        recorder = active_recorder()
        if recorder is not None and layout_id and pill_box is not None:
            left, top = round(center_x - pill.width / 2), round(pill_center_y - pill.height / 2)
            label_box = (left + pill_box[0], top + pill_box[1], left + pill_box[2], top + pill_box[3])
            if _touches_canvas(label_box):
                recorder.add_box(f"{layout_id}-label", KIND_TEXT, card.label, label_box)
    recorder = active_recorder()
    if recorder is not None and layout_id:
        for block_index, (block, boxes) in enumerate(inner_boxes, 1):
            if not boxes:
                continue
            union = (min(box[0] for box in boxes), min(box[1] for box in boxes), max(box[2] for box in boxes),
                     max(box[3] for box in boxes))
            text_box = _card_box_on_frame(union, card.size, rotation_deg, scale, center_x, center_y)
            if _touches_canvas(text_box):
                recorder.add_box(f"{layout_id}-text-{block_index:02d}", KIND_TEXT, block.layout_label(), text_box)


class MapScene(Scene):
    """Pergamino tipo mapa que la cámara recorre, con una línea roja que se dibuja y tarjetas con etiquetas."""

    def __init__(self, start, end, parchment_size, seed, cards, camera_keys, path_points, path_reveals):
        super().__init__(start, end)
        # El pergamino tarda casi 5 s en dibujarse y no cambia: sale de la caché en disco (idéntico, en PNG).
        key = cache_key(tuple(parchment_size), seed, source_fingerprint("graphics", "constants"))
        self.parchment = np.asarray(cached_image("parchment", key, lambda: make_parchment(parchment_size, seed)))
        self.cards = cards
        self.card_zooms = [coverage_zoom(card.content_framing, card.content_framing.zoom) for card in cards]
        self.camera_keys = sorted(camera_keys)
        self.path_segments = _catmull_rom(path_points, PATH_SAMPLES_PER_SEGMENT)
        if len(path_reveals) != len(self.path_segments):
            raise ValueError(f"MapScene: hay {len(self.path_segments)} tramos de línea y {len(path_reveals)} tiempos para revelarlos")
        self.path_reveals = path_reveals

    def _camera(self, time):
        times = [key[0] for key in self.camera_keys]
        index = bisect.bisect_right(times, time)
        if index == 0:
            return self.camera_keys[0][1:]
        if index >= len(self.camera_keys):
            return self.camera_keys[-1][1:]
        (start_time, start_x, start_y), (end_time, end_x, end_y) = self.camera_keys[index - 1], self.camera_keys[index]
        eased = ease_in_out_cubic(clamp01((time - start_time) / max(1e-6, end_time - start_time)))
        return lerp(start_x, end_x, eased), lerp(start_y, end_y, eased)

    def _background(self, camera_x, camera_y):
        height, width = self.parchment.shape[:2]
        left = int(np.clip(camera_x, 0, width - CANVAS_WIDTH))
        top = int(np.clip(camera_y, 0, height - CANVAS_HEIGHT))
        recorder = active_recorder()
        if recorder is not None:
            recorder.record_camera((left, top), self._part_id("camera"))
        crop = Image.fromarray(self.parchment[top:top + CANVAS_HEIGHT, left:left + CANVAS_WIDTH])
        return ImageChops.multiply(crop, vignette_image()).convert("RGBA")

    def _draw_path(self, canvas, time, camera_x, camera_y):
        draw = ImageDraw.Draw(canvas)
        for segment, (reveal_start, reveal_end) in zip(self.path_segments, self.path_reveals):
            visible = clamp01((time - reveal_start) / max(1e-6, reveal_end - reveal_start))
            if visible <= 0:
                continue
            count = max(2, int(len(segment) * ease_in_out_cubic(visible)))
            points = [(x - camera_x, y - camera_y) for x, y in segment[:count]]
            draw.line(points, fill=PATH_RED + (255,), width=PATH_WIDTH_PX, joint="curve")

    def layout_parts(self, time):
        """Las tarjetas que se ven enteras. La cámara recorre el mapa: una tarjeta que el borde del cuadro corta está
        entrando o yéndose (o es la anterior, que queda asomada arriba), no es donde se la mira, y no se anota."""
        camera_x, camera_y = self._camera(time)
        parts = []
        for card_index, card in enumerate(self.cards, 1):
            center_x, center_y = card.world_center[0] - camera_x, card.world_center[1] - camera_y
            if time < card.start - CARD_EARLY_SECONDS or not _card_on_screen(center_y):
                continue
            box = card_box_on_frame(card, time, center_x, center_y)
            if box is not None and _inside_canvas(box):
                parts.append(ScenePart(self._card_layout_id(card_index), _card_label(card, card_index, MAP_CARD_PLACE),
                                       box))
        return visible_parts(parts)

    def render(self, context):
        time = context.time
        camera_x, camera_y = self._camera(time)
        previous_x, previous_y = self._camera(time - FRAME_SECONDS)
        canvas = self._background(camera_x, camera_y)
        self._draw_path(canvas, time, camera_x, camera_y)
        for card_index, (card, zoom) in enumerate(zip(self.cards, self.card_zooms), 1):
            if time >= card.start - CARD_EARLY_SECONDS:
                draw_video_card(canvas, card, zoom, context, card.world_center[0] - camera_x, card.world_center[1] - camera_y,
                                layout_id=self._card_layout_id(card_index))
        frame = np.asarray(canvas.convert("RGB"))
        blur_x = float(np.clip((camera_x - previous_x) * CAMERA_BLUR_SHUTTER, -CAMERA_BLUR_MAX_PX, CAMERA_BLUR_MAX_PX))
        blur_y = float(np.clip((camera_y - previous_y) * CAMERA_BLUR_SHUTTER, -CAMERA_BLUR_MAX_PX, CAMERA_BLUR_MAX_PX))
        return Image.fromarray(directional_blur_frame(frame, blur_x, blur_y))


ANALYSIS_TEMPLATES = (
    "> analizando contexto... {percent}%",
    "> detectando tareas repetitivas [{count}]",
    "> procesando ideas... ok",
    "> aplicando IA a tu flujo de trabajo",
    "> optimizando tiempo: -{percent}%",
    "> conectando herramientas... ok",
    "> aprendiendo de ejemplos prácticos",
    "> generando propuestas ({count})",
    "  0x{first:04X} 0x{second:04X} 0x{third:04X}",
    "  [{seconds:.2f}s] tokens: {tokens}",
    "> evaluando tu profesión...",
    "> listo para aplicar",
)
ANALYSIS_HIGHLIGHT_WORDS = ("aplicar", "profesión")
ANALYSIS_SCAN_PERIOD_SECONDS = 1.8
ANALYSIS_SCAN_HALF_HEIGHT = 90


@dataclass(frozen=True)
class AnalysisColumn:
    """Columna de texto que sube como un registro de análisis."""
    left: int
    font_size: int
    speed_px_per_second: float
    seed: int

    def line(self, index):
        rng = random.Random(self.seed * 100003 + index)
        template = ANALYSIS_TEMPLATES[rng.randrange(len(ANALYSIS_TEMPLATES))]
        return template.format(percent=rng.randint(12, 99), count=rng.randint(3, 48), first=rng.randrange(65536),
                               second=rng.randrange(65536), third=rng.randrange(65536), seconds=rng.uniform(0.1, 9.9),
                               tokens=rng.randint(120, 9800))


class AnalysisScene(Scene):
    """Fondo oscuro con texto chiquito que corre «analizando» (en vez de un segundo mapa), una línea de luz que
    escanea y la tarjeta con tu video encima."""

    def __init__(self, start, end, cards, seed=5):
        super().__init__(start, end)
        self.cards = cards
        self.card_zooms = [coverage_zoom(card.content_framing, card.content_framing.zoom) for card in cards]
        rows = np.linspace(0, 1, CANVAS_HEIGHT, dtype=np.float32)[:, None, None]
        top, bottom = (np.array(color, np.float32) for color in (ANALYSIS_BACKGROUND_TOP, ANALYSIS_BACKGROUND_BOTTOM))
        gradient = (top + (bottom - top) * rows).astype(np.uint8)
        self.background = Image.fromarray(np.repeat(gradient, CANVAS_WIDTH, axis=1))
        self.columns = (AnalysisColumn(40, 23, 64.0, seed), AnalysisColumn(560, 21, 48.0, seed + 1))

    def _text(self, canvas, time):
        draw = ImageDraw.Draw(canvas)
        elapsed = time - self.start
        for column in self.columns:
            font = load_font(FONT_MONO, column.font_size)
            line_height = column.font_size * 1.55
            offset = elapsed * column.speed_px_per_second
            first = int(offset // line_height)
            for row in range(int(CANVAS_HEIGHT / line_height) + 2):
                index = first + row
                y = row * line_height - offset % line_height
                text = column.line(index)
                if any(word in text for word in ANALYSIS_HIGHLIGHT_WORDS):
                    color = YELLOW + (200,)
                elif index % 5 == 0:
                    color = ANALYSIS_TEXT_BRIGHT + (190,)
                else:
                    color = ANALYSIS_TEXT_DIM + (170,)
                draw.text((column.left, y), text, font=font, fill=color)

    def _scan(self, canvas, time):
        progress = ((time - self.start) % ANALYSIS_SCAN_PERIOD_SECONDS) / ANALYSIS_SCAN_PERIOD_SECONDS
        center_y = progress * (CANVAS_HEIGHT + 2 * ANALYSIS_SCAN_HALF_HEIGHT) - ANALYSIS_SCAN_HALF_HEIGHT
        band = np.zeros((2 * ANALYSIS_SCAN_HALF_HEIGHT, CANVAS_WIDTH, 4), np.uint8)
        band[..., :3] = ANALYSIS_SCAN
        rows = np.abs(np.arange(2 * ANALYSIS_SCAN_HALF_HEIGHT) - ANALYSIS_SCAN_HALF_HEIGHT) / ANALYSIS_SCAN_HALF_HEIGHT
        band[..., 3] = (np.clip(1 - rows, 0, 1) ** 3 * 70).astype(np.uint8)[:, None]
        band[ANALYSIS_SCAN_HALF_HEIGHT - 1:ANALYSIS_SCAN_HALF_HEIGHT + 1, :, 3] = 200
        paste_rgba(canvas, Image.fromarray(band, "RGBA"), 0, center_y - ANALYSIS_SCAN_HALF_HEIGHT)

    def layout_parts(self, time):
        """Las tarjetas (están quietas: si una toca una zona o se sale del cuadro, es dónde se puso). El texto que
        corre y la línea que escanea son el fondo."""
        parts = [ScenePart(self._card_layout_id(card_index), _card_label(card, card_index, ANALYSIS_CARD_PLACE),
                           card_box_on_frame(card, time, *card.world_center))
                 for card_index, card in enumerate(self.cards, 1)
                 if time >= card.start - CARD_EARLY_SECONDS and _card_on_screen(card.world_center[1])]
        return visible_parts(parts)

    def render(self, context):
        time = context.time
        canvas = self.background.convert("RGBA")
        self._text(canvas, time)
        self._scan(canvas, time)
        for card_index, (card, zoom) in enumerate(zip(self.cards, self.card_zooms), 1):
            if time >= card.start - CARD_EARLY_SECONDS:
                draw_video_card(canvas, card, zoom, context, card.world_center[0], card.world_center[1],
                                layout_id=self._card_layout_id(card_index))
        frame = np.asarray(canvas.convert("RGB")).astype(np.float32) * vignette_mask(0.45)
        return Image.fromarray(frame.astype(np.uint8))


@dataclass(frozen=True)
class DocumentDrop:
    """Documento que entra volando a la carpeta (se «importa»): tipo DOC, PDF, XLS o PPT."""
    start: float
    kind: str
    offset_x: float
    rotation_deg: float


class FolderScene(Scene):
    """Carpeta de escritorio: su nombre cambia con lo que decís, le caen documentos adentro, el cursor la abre y
    la cámara entra en ella."""

    def __init__(self, start, end, label_words, caption, meta, click_time, open_time, zoom_start, documents,
                 center=(540, 860)):
        super().__init__(start, end)
        self.label_times = [time for time, _ in label_words]
        self.labels = [text for _, text in label_words]
        self.caption, self.meta = caption, meta
        self.click_time, self.open_time, self.zoom_start = click_time, open_time, zoom_start
        self.documents = documents
        self.center = center

    def _label(self, time):
        index = bisect.bisect_right(self.label_times, time) - 1
        return self.labels[index] if index >= 0 else ""

    def _bounce(self, time):
        """La carpeta rebota un poquito cada vez que le cae un documento."""
        amount = 0.0
        for document in self.documents:
            since_landing = time - (document.start + DOCUMENT_FALL_SECONDS)
            if 0 <= since_landing < FOLDER_BOUNCE_SECONDS:
                amount = max(amount, math.sin(math.pi * since_landing / FOLDER_BOUNCE_SECONDS))
        return 1 + FOLDER_BOUNCE_AMOUNT * amount

    def _document_pose(self, index, document, time, open_progress):
        """(giro, centro x, centro y, caída) de un documento en la imagen de la carpeta (con su lugar arriba para caer):
        cae desde arriba girando y, cuando la carpeta se abre, sube un poco y se abre en abanico."""
        rise = ease_out_back(open_progress) if open_progress > 0 else 0.0
        fall = clamp01((time - document.start) / DOCUMENT_FALL_SECONDS)
        rotation = (document.rotation_deg * lerp(DOCUMENT_FALL_SPIN, 1.0, ease_out_cubic(fall))
                    + document.rotation_deg * rise * DOCUMENT_OPEN_SPIN)
        resting_center_y = DOCUMENT_HEADROOM_PX + DOCUMENT_RESTING_DEPTH_PX
        center_y = lerp(resting_center_y - DOCUMENT_FALL_DISTANCE_PX, resting_center_y, ease_in_cubic(fall))
        center_y -= (DOCUMENT_RISE_PX + DOCUMENT_RISE_STEP_PX * index) * rise
        center_x = FOLDER_IMAGE_SIZE[0] / 2 + document.offset_x * (1 + DOCUMENT_OPEN_SPREAD * rise)
        return rotation, center_x, center_y, fall

    def _documents(self, folder, time, open_progress):
        for index, document in enumerate(self.documents):
            if time < document.start:
                continue
            rotation, center_x, center_y, _ = self._document_pose(index, document, time, open_progress)
            page = make_document(document.kind)
            if abs(rotation) > DOCUMENT_ROTATION_EPSILON_DEG:
                page = page.rotate(rotation, Image.Resampling.BICUBIC, expand=True)
            paste_rgba(folder, page, center_x - page.width / 2, center_y - page.height / 2)

    def _cursor_arrival(self):
        """Cuándo el cursor llega a la carpeta (un toque antes del clic)."""
        return self.click_time - CURSOR_ARRIVES_BEFORE_CLICK_SECONDS

    def _cursor_position(self, time):
        start_point = (1030, 1780)
        target = (self.center[0] + 70, self.center[1] + 70)
        exit_point = (self.center[0] + 190, self.center[1] + 330)
        arrive = self._cursor_arrival()
        if time < arrive:
            appear = self.start + CURSOR_START_DELAY_SECONDS
            progress = ease_in_out_cubic(clamp01((time - appear) / max(1e-6, arrive - appear)))
            return lerp(start_point[0], target[0], progress), lerp(start_point[1], target[1], progress)
        progress = ease_in_out_cubic(clamp01((time - self.click_time - 0.15) / 0.5))
        return lerp(target[0], exit_point[0], progress), lerp(target[1], exit_point[1], progress)

    def _cursor_sprite(self, time):
        """(imagen, izquierda, arriba) del cursor en ese momento (al hacer clic se achica un poco), o None antes de que
        aparezca."""
        if time < self.start + CURSOR_START_DELAY_SECONDS:
            return None
        cursor, (tip_x, tip_y) = make_cursor()
        if self.click_time <= time < self.click_time + CURSOR_PRESS_SECONDS:
            cursor = cursor.resize((int(cursor.width * CURSOR_PRESSED_SCALE), int(cursor.height * CURSOR_PRESSED_SCALE)),
                                   Image.Resampling.BILINEAR)
            tip_x, tip_y = tip_x * CURSOR_PRESSED_SCALE, tip_y * CURSOR_PRESSED_SCALE
        cursor_x, cursor_y = self._cursor_position(time)
        return cursor, cursor_x - tip_x, cursor_y - tip_y

    def _folder_placement(self, time):
        """(entrada, ancho, alto, izquierda, arriba) de la imagen de la carpeta (con su lugar arriba para que caigan los
        documentos, DOCUMENT_HEADROOM_PX) como se pega en el cuadro: entra creciendo con rebote y rebota con cada
        documento que le cae."""
        intro = clamp01((time - self.start) / FOLDER_INTRO_SECONDS)
        scale = lerp(FOLDER_SCALE_FROM, 1.0, ease_out_back(intro)) * self._bounce(time)
        width = int(FOLDER_IMAGE_SIZE[0] * scale)
        height = int((FOLDER_IMAGE_SIZE[1] + DOCUMENT_HEADROOM_PX) * scale)
        body_top = self.center[1] - FOLDER_IMAGE_SIZE[1] * scale / 2
        return intro, width, height, self.center[0] - width / 2, body_top - DOCUMENT_HEADROOM_PX * scale

    def _caption_top(self):
        """Dónde empieza el nombre de la carpeta, debajo de ella."""
        return self.center[1] + FOLDER_IMAGE_SIZE[1] / 2 - FOLDER_CAPTION_RAISE_PX

    def layout_parts(self, time):
        """La carpeta (con los documentos que ya cayeron y, cuando terminó de entrar, su nombre abajo) y el cursor desde
        que llega a ella. Un documento que cae viene desde arriba del cuadro y el cursor entra desde la esquina: están
        llegando. Desde zoom_start la cámara entra en la carpeta (la transición a lo que sigue) y no se anota nada."""
        if time >= self.zoom_start:
            return []
        intro, width, height, left, top = self._folder_placement(time)
        parts = []
        if paints_ink(clamp01(intro * FOLDER_FADE_SPEED)):
            parts.append(ScenePart(self._part_id("folder"), FOLDER_PART_LABEL.format(caption=self.caption),
                                   self._folder_box(time, intro, width, height, left, top)))
        cursor = self._cursor_sprite(time)
        if cursor is not None and time >= self._cursor_arrival():
            parts.append(ScenePart(self._part_id("cursor"), CURSOR_PART_LABEL, placed_ink_box(*cursor)))
        return visible_parts(parts)

    def _folder_box(self, time, intro, width, height, left, top):
        """La caja en el cuadro del cuerpo de la carpeta, los documentos que ya cayeron y, si ya entró, su nombre."""
        scale_x = width / FOLDER_IMAGE_SIZE[0]
        scale_y = height / (FOLDER_IMAGE_SIZE[1] + DOCUMENT_HEADROOM_PX)
        left, top = int(round(left)), int(round(top))

        def on_frame(box):
            """Una caja de la imagen de la carpeta llevada al cuadro."""
            return (left + box[0] * scale_x, top + box[1] * scale_y, left + box[2] * scale_x, top + box[3] * scale_y)
        body_x0, body_y0, body_x1, body_y1 = FOLDER_BODY_BOX
        boxes = [on_frame((body_x0, body_y0 + DOCUMENT_HEADROOM_PX, body_x1, body_y1 + DOCUMENT_HEADROOM_PX))]
        open_progress = clamp01((time - self.open_time) / FOLDER_OPEN_SECONDS)
        for index, document in enumerate(self.documents):
            if time < document.start:
                continue
            rotation, center_x, center_y, fall = self._document_pose(index, document, time, open_progress)
            if fall < 1:
                continue
            if abs(rotation) <= DOCUMENT_ROTATION_EPSILON_DEG:
                rotation = 0.0
            half_width, half_height = _rotated_extent(DOCUMENT_WIDTH_PX / 2, DOCUMENT_WIDTH_PX * DOCUMENT_HEIGHT_RATIO / 2,
                                                      rotation)
            boxes.append(on_frame((center_x - half_width, center_y - half_height, center_x + half_width,
                                   center_y + half_height)))
        if intro >= 1:
            boxes.append(folder_caption_box(self.center[0], self._caption_top(), self.caption, self.meta))
        return (min(box[0] for box in boxes), min(box[1] for box in boxes), max(box[2] for box in boxes),
                max(box[3] for box in boxes))

    def render(self, context):
        time = context.time
        canvas = ui_background().convert("RGBA")
        intro, width, height, left, top = self._folder_placement(time)
        open_progress = clamp01((time - self.open_time) / FOLDER_OPEN_SECONDS)
        back, front = draw_folder(self._label(time), open_progress)
        folder = Image.new("RGBA", (back.width, back.height + DOCUMENT_HEADROOM_PX), (0, 0, 0, 0))
        folder.alpha_composite(back, (0, DOCUMENT_HEADROOM_PX))
        self._documents(folder, time, open_progress)
        folder.alpha_composite(front, (0, DOCUMENT_HEADROOM_PX))
        folder = folder.resize((width, height), Image.Resampling.BILINEAR)
        if intro < 1:
            folder = multiply_alpha(gaussian_blur_rgba(folder, 10 * (1 - intro)), clamp01(intro * FOLDER_FADE_SPEED))
        paste_rgba(canvas, folder, left, top)
        if intro >= 1:
            draw_folder_caption(canvas, self.center[0], self._caption_top(), self.caption, self.meta)
        cursor = self._cursor_sprite(time)
        if cursor is not None:
            paste_rgba(canvas, *cursor)
        image = canvas.convert("RGB")
        if time >= self.zoom_start:
            progress = ease_in_cubic(clamp01((time - self.zoom_start) / max(1e-6, self.end - self.zoom_start)))
            zoom_center = (self.center[0], self.center[1] - 20)
            image = scale_about(image, lerp(1.0, 3.2, progress), zoom_center, fill=(236, 238, 241))
            image = zoom_blur(image, 0.12 * progress, zoom_center)
        return image
