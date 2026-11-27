"""Escenas: cada una dibuja la base de un tramo del reel (vos hablando, la ventana de presentación, el celular,
el mapa con tarjetas, la pantalla «analizando» o la carpeta)."""
import bisect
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
from layout_record import KIND_TEXT, active_recorder, collect_pastes, ink_box
from framing import apply_framing, apply_framing_to_size, coverage_zoom, crop_center, map_point
from graphics import (PHONE_SCREEN_SIZE, PhoneMockup, draw_eye_boxes, draw_folder, draw_folder_caption, make_card,
                      make_cursor, make_parchment, make_pill, ui_background, vignette_image, vignette_mask)
from motion import (clamp01, ease_in_cubic, ease_in_out_cubic, ease_out_back, ease_out_cubic, gaussian_blur_rgba,
                    lerp, multiply_alpha, paste_rgba)
from segmentation import person_mask
from typography import load_font
from ui_elements import make_document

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
# Caja aproximada de la cara para el layout, en distancias entre los ojos: media cara a cada lado, la frente arriba y
# el mentón abajo (medido a ojo en EXEN6302; alcanza para saber si un texto le pasa por encima).
FACE_HALF_WIDTH_EYE_SPANS = 1.1
FACE_ABOVE_EYES_EYE_SPANS = 0.9
FACE_BELOW_EYES_EYE_SPANS = 1.6


@dataclass
class FrameContext:
    """Todo lo que una escena necesita para dibujar un cuadro."""
    time: float
    display: Image.Image
    analysis: np.ndarray
    eye_center: tuple
    _source_mask: Image.Image = None

    def source_mask(self):
        """Máscara de la persona a la resolución del cuadro de análisis (la mitad del crudo): se encuadra con
        source_mask_scale() sin agrandarla antes."""
        if self._source_mask is None:
            self._source_mask = person_mask(self.analysis, self.eye_center)
        return self._source_mask

    def source_mask_scale(self):
        return self.source_mask().width / CANVAS_WIDTH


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

    def _card_layout_id(self, card_index):
        """El id en el layout de una tarjeta de esta escena (la escena se nombra por cuándo empieza: es única)."""
        return f"{_kebab_name(type(self).__name__)}-{round(self.start * 100):05d}-card-{card_index}"


def _face_box_around(eye_x, eye_y, source_to_canvas):
    """Caja aproximada de la cara (de la frente al mentón) alrededor del centro de los ojos, con la escala del crudo
    al cuadro. Las proporciones salen de la distancia entre los ojos (EYE_SPAN_SOURCE_PX)."""
    span = EYE_SPAN_SOURCE_PX * source_to_canvas
    return (eye_x - FACE_HALF_WIDTH_EYE_SPANS * span, eye_y - FACE_ABOVE_EYES_EYE_SPANS * span,
            eye_x + FACE_HALF_WIDTH_EYE_SPANS * span, eye_y + FACE_BELOW_EYES_EYE_SPANS * span)


class TalkingScene(Scene):
    """Vos hablando, con cortes entre «ángulos» (zoom, posición y giro) y un zoom con desenfoque en cada corte."""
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
        return _face_box_around(*self.eye_point(context), zoom)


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
        return _face_box_around(*self.eye_point(context), self._zoom(context.time) * scale)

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
        draw_eye_boxes(canvas, eye_on_canvas, EYE_SPAN_SOURCE_PX * zoom * scale, -3 - self.framing.rotation_deg,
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

    def _scale_and_blur(self, time):
        elapsed, remaining = time - self.start, self.end - time
        if remaining < self.exit_seconds:
            progress = ease_in_cubic(clamp01(1 - remaining / self.exit_seconds))
            return lerp(self.scale_hold, self.scale_fill, progress), 16 * progress
        if elapsed < self.entrance_seconds:
            progress = clamp01(elapsed / self.entrance_seconds)
            return lerp(self.scale_from, self.scale_settled, ease_out_cubic(progress)), 12 * (1 - progress) ** 2
        middle = clamp01((elapsed - self.entrance_seconds) / max(1e-6, self.end - self.start - self.entrance_seconds - self.exit_seconds))
        return lerp(self.scale_settled, self.scale_hold, middle), 0.0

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
        phone = phone.resize((int(phone.width * scale), int(phone.height * scale)), Image.Resampling.BILINEAR)
        if blur > 0.5:
            phone = gaussian_blur_rgba(phone, blur)
        paste_rgba(canvas, phone, self.center[0] - phone.width / 2, self.center[1] - phone.height / 2)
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


def draw_video_card(canvas, card, zoom, context, center_x, center_y, layout_id=None):
    """Tarjeta redondeada con tu video (entra con rebote y desenfoque) y su etiqueta tipo píldora. Si el render está
    registrando el layout, anota el texto de adentro y la etiqueta en coordenadas del cuadro (layout_id los nombra):
    lo que queda entero afuera del cuadro no se anota (no se ve), y lo que se ve en parte va con su caja entera. El
    texto de adentro cuenta solo hasta el borde de la tarjeta: lo que se sale (por ejemplo, mientras entra deslizándose)
    no se pinta, y si queda entero afuera no se anota."""
    time = context.time
    if not (-OFFSCREEN_MARGIN_PX < center_y < CANVAS_HEIGHT + OFFSCREEN_MARGIN_PX):
        return
    progress = clamp01((time - card.start) / CARD_ENTRANCE_SECONDS)
    content = apply_framing_to_size(context.display, card.content_framing, zoom, card.size).convert("RGBA")
    inner_boxes = []
    for block in card.inner_blocks:
        with collect_pastes(content) as boxes:
            block.draw(content, block.moment_at(time))
        inner_boxes.append((block, [part for part in (_visible_in(box, content.size) for box in boxes) if part]))
    rotation_deg = card.rotation_deg * lerp(2.2, 1.0, ease_out_cubic(progress))
    image = make_card(content, card.size, rotation_deg=rotation_deg)
    scale = lerp(0.72, 1.0, ease_out_back(progress))
    if abs(scale - 1) > 0.01:
        image = image.resize((int(image.width * scale), int(image.height * scale)), Image.Resampling.BILINEAR)
    if progress < 1:
        image = multiply_alpha(gaussian_blur_rgba(image, 10 * (1 - progress)), clamp01(progress * 2.5))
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

    def render(self, context):
        time = context.time
        camera_x, camera_y = self._camera(time)
        previous_x, previous_y = self._camera(time - FRAME_SECONDS)
        canvas = self._background(camera_x, camera_y)
        self._draw_path(canvas, time, camera_x, camera_y)
        for card_index, (card, zoom) in enumerate(zip(self.cards, self.card_zooms), 1):
            if time >= card.start - 0.02:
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

    def render(self, context):
        time = context.time
        canvas = self.background.convert("RGBA")
        self._text(canvas, time)
        self._scan(canvas, time)
        for card_index, (card, zoom) in enumerate(zip(self.cards, self.card_zooms), 1):
            if time >= card.start - 0.02:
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

    def _documents(self, folder, time, open_progress):
        resting_center_y = DOCUMENT_HEADROOM_PX + 278
        rise = ease_out_back(open_progress) if open_progress > 0 else 0.0
        for index, document in enumerate(self.documents):
            if time < document.start:
                continue
            fall = clamp01((time - document.start) / DOCUMENT_FALL_SECONDS)
            page = make_document(document.kind)
            rotation = document.rotation_deg * lerp(3.0, 1.0, ease_out_cubic(fall)) + document.rotation_deg * rise * 0.6
            if abs(rotation) > 0.2:
                page = page.rotate(rotation, Image.Resampling.BICUBIC, expand=True)
            center_y = lerp(resting_center_y - DOCUMENT_FALL_DISTANCE_PX, resting_center_y, ease_in_cubic(fall))
            center_y -= (150 + 30 * index) * rise
            center_x = folder.width / 2 + document.offset_x * (1 + 0.4 * rise)
            paste_rgba(folder, page, center_x - page.width / 2, center_y - page.height / 2)

    def _cursor_position(self, time):
        start_point = (1030, 1780)
        target = (self.center[0] + 70, self.center[1] + 70)
        exit_point = (self.center[0] + 190, self.center[1] + 330)
        arrive = self.click_time - 0.06
        if time < arrive:
            progress = ease_in_out_cubic(clamp01((time - self.start - 0.1) / max(1e-6, arrive - self.start - 0.1)))
            return lerp(start_point[0], target[0], progress), lerp(start_point[1], target[1], progress)
        progress = ease_in_out_cubic(clamp01((time - self.click_time - 0.15) / 0.5))
        return lerp(target[0], exit_point[0], progress), lerp(target[1], exit_point[1], progress)

    def render(self, context):
        time = context.time
        canvas = ui_background().convert("RGBA")
        intro = clamp01((time - self.start) / 0.28)
        open_progress = clamp01((time - self.open_time) / 0.34)
        back, front = draw_folder(self._label(time), open_progress)
        folder = Image.new("RGBA", (back.width, back.height + DOCUMENT_HEADROOM_PX), (0, 0, 0, 0))
        folder.alpha_composite(back, (0, DOCUMENT_HEADROOM_PX))
        self._documents(folder, time, open_progress)
        folder.alpha_composite(front, (0, DOCUMENT_HEADROOM_PX))
        scale = lerp(0.78, 1.0, ease_out_back(intro)) * self._bounce(time)
        folder = folder.resize((int(folder.width * scale), int(folder.height * scale)), Image.Resampling.BILINEAR)
        if intro < 1:
            folder = multiply_alpha(gaussian_blur_rgba(folder, 10 * (1 - intro)), clamp01(intro * 2.5))
        body_top = self.center[1] - back.height * scale / 2
        paste_rgba(canvas, folder, self.center[0] - folder.width / 2, body_top - DOCUMENT_HEADROOM_PX * scale)
        if intro >= 1:
            draw_folder_caption(canvas, self.center[0], self.center[1] + back.height / 2 - 30, self.caption, self.meta)
        cursor, (tip_x, tip_y) = make_cursor()
        pressed = self.click_time <= time < self.click_time + 0.1
        if pressed:
            cursor = cursor.resize((int(cursor.width * 0.86), int(cursor.height * 0.86)), Image.Resampling.BILINEAR)
            tip_x, tip_y = tip_x * 0.86, tip_y * 0.86
        cursor_x, cursor_y = self._cursor_position(time)
        if time >= self.start + 0.1:
            paste_rgba(canvas, cursor, cursor_x - tip_x, cursor_y - tip_y)
        image = canvas.convert("RGB")
        if time >= self.zoom_start:
            progress = ease_in_cubic(clamp01((time - self.zoom_start) / max(1e-6, self.end - self.zoom_start)))
            zoom_center = (self.center[0], self.center[1] - 20)
            image = scale_about(image, lerp(1.0, 3.2, progress), zoom_center, fill=(236, 238, 241))
            image = zoom_blur(image, 0.12 * progress, zoom_center)
        return image
