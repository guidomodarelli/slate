"""Escenas: cada una dibuja la base de un tramo del reel (vos hablando, la ventana de presentación, el celular,
el mapa con tarjetas o la carpeta)."""
import bisect
import math
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

from constants import (CANVAS_HEIGHT, CANVAS_SIZE, CANVAS_WIDTH, EYE_SPAN_SOURCE_PX, FRAMES_PER_SECOND, PATH_RED,
                       ZOOM_BLUR_FRAMES, ZOOM_BLUR_STRENGTH)
from effects import directional_blur_frame, scale_about, zoom_blur
from framing import apply_framing, coverage_zoom, crop_center, map_point
from graphics import (PHONE_SCREEN_SIZE, PhoneMockup, draw_eye_boxes, draw_folder, draw_folder_caption, make_card,
                      make_cursor, make_parchment, make_pill, ui_background, vignette_mask)
from motion import (clamp01, ease_in_cubic, ease_in_out_cubic, ease_out_back, ease_out_cubic, gaussian_blur_rgba,
                    lerp, multiply_alpha, paste_rgba)
from segmentation import person_mask

FRAME_SECONDS = 1 / FRAMES_PER_SECOND
CARD_ENTRANCE_SECONDS = 0.32
PILL_ENTRANCE_SECONDS = 0.18
PATH_WIDTH_PX = 10
PATH_SAMPLES_PER_SEGMENT = 24
OFFSCREEN_MARGIN_PX = 900
FOLDER_HEADROOM_PX = 320
CAMERA_BLUR_SHUTTER = 0.4
CAMERA_BLUR_MAX_PX = 45


@dataclass
class FrameContext:
    """Todo lo que una escena necesita para dibujar un cuadro."""
    time: float
    display: Image.Image
    analysis: np.ndarray
    eye_center: tuple
    _source_mask: Image.Image = None

    def source_mask(self):
        if self._source_mask is None:
            self._source_mask = person_mask(self.analysis, self.eye_center)
        return self._source_mask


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
        return apply_framing(context.source_mask(), framing, zoom)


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

    def render(self, context):
        time = context.time
        zoom = self.base_zoom + self.framing.push_per_second * (time - self.start)
        content = apply_framing(context.display, self.framing, zoom)
        subject = apply_framing(context.source_mask(), self.framing, zoom)
        eye_x, eye_y = map_point(self.framing, zoom, context.eye_center)
        circle = Image.new("L", CANVAS_SIZE, 0)
        head_y = eye_y + 30 * zoom
        ImageDraw.Draw(circle).ellipse([eye_x - self.backdrop_radius, head_y - self.backdrop_radius,
                                        eye_x + self.backdrop_radius, head_y + self.backdrop_radius], fill=255)
        backdrop = ImageChops.multiply(circle.filter(ImageFilter.GaussianBlur(4)), ImageChops.invert(subject))
        content = Image.composite(ImageEnhance.Brightness(content).enhance(0.45), content, backdrop)
        band = content.crop((0, self.band_top, CANVAS_WIDTH, self.band_top + self.band_height))
        eased = ease_out_cubic(self.progress(time))
        scale = lerp(self.scale_from, self.scale_to, eased)
        band = band.resize((int(CANVAS_WIDTH * scale), int(self.band_height * scale)), Image.Resampling.BILINEAR)
        canvas = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 255))
        left = (CANVAS_WIDTH - band.width) // 2
        top = int((CANVAS_HEIGHT - band.height) // 2 + lerp(self.drift_from, self.drift_to, self.progress(time)))
        canvas.paste(band, (left, top))
        eye_on_canvas = (left + eye_x * scale, top + (eye_y - self.band_top) * scale)
        draw_eye_boxes(canvas, eye_on_canvas, EYE_SPAN_SOURCE_PX * zoom * scale, -3 - self.framing.rotation_deg,
                       (time - self.eye_boxes_start) / 0.25)
        return canvas.convert("RGB")


class PhoneScene(Scene):
    """El video adentro de un celular sobre fondo claro: entra chico y desenfocado, crece, y al final la pantalla
    se agranda hasta llenar el cuadro (zoom hacia adentro del celular)."""

    def __init__(self, start, end, screen_framing, inner_blocks, center=(540, 980), entrance_seconds=0.45,
                 exit_seconds=0.24, scale_from=0.50, scale_settled=0.84, scale_hold=0.90, scale_fill=2.06):
        super().__init__(start, end)
        self.screen_framing = screen_framing
        self.base_zoom = coverage_zoom(screen_framing, screen_framing.zoom)
        self.inner_blocks = inner_blocks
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

    def render(self, context):
        time = context.time
        zoom = self.base_zoom + self.screen_framing.push_per_second * (time - self.start)
        framed = apply_framing(context.display, self.screen_framing, zoom)
        screen = crop_center(framed, PHONE_SCREEN_SIZE[0] / PHONE_SCREEN_SIZE[1]).resize(PHONE_SCREEN_SIZE, Image.Resampling.BILINEAR)
        screen = screen.convert("RGBA")
        for block in self.inner_blocks:
            block.draw(screen, time)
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


class MapScene(Scene):
    """Pergamino tipo mapa que la cámara recorre, con una línea roja que se dibuja y tarjetas con etiquetas."""

    def __init__(self, start, end, parchment_size, seed, cards, camera_keys, path_points, path_reveals):
        super().__init__(start, end)
        self.parchment = np.asarray(make_parchment(parchment_size, seed))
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
        crop = self.parchment[top:top + CANVAS_HEIGHT, left:left + CANVAS_WIDTH].astype(np.float32)
        return Image.fromarray((crop * vignette_mask()).astype(np.uint8)).convert("RGBA")

    def _draw_path(self, canvas, time, camera_x, camera_y):
        draw = ImageDraw.Draw(canvas)
        for segment, (reveal_start, reveal_end) in zip(self.path_segments, self.path_reveals):
            visible = clamp01((time - reveal_start) / max(1e-6, reveal_end - reveal_start))
            if visible <= 0:
                continue
            count = max(2, int(len(segment) * ease_in_out_cubic(visible)))
            points = [(x - camera_x, y - camera_y) for x, y in segment[:count]]
            draw.line(points, fill=PATH_RED + (255,), width=PATH_WIDTH_PX, joint="curve")

    def _draw_card(self, canvas, card, zoom, context, camera_x, camera_y):
        time = context.time
        center_x = card.world_center[0] - camera_x
        center_y = card.world_center[1] - camera_y
        if not (-OFFSCREEN_MARGIN_PX < center_y < CANVAS_HEIGHT + OFFSCREEN_MARGIN_PX):
            return
        progress = clamp01((time - card.start) / CARD_ENTRANCE_SECONDS)
        framed = apply_framing(context.display, card.content_framing, zoom)
        content = crop_center(framed, card.size[0] / card.size[1]).resize(card.size, Image.Resampling.BILINEAR).convert("RGBA")
        for block in card.inner_blocks:
            block.draw(content, time)
        image = make_card(content, card.size, rotation_deg=card.rotation_deg * lerp(2.2, 1.0, ease_out_cubic(progress)))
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

    def render(self, context):
        time = context.time
        camera_x, camera_y = self._camera(time)
        previous_x, previous_y = self._camera(time - FRAME_SECONDS)
        canvas = self._background(camera_x, camera_y)
        self._draw_path(canvas, time, camera_x, camera_y)
        for card, zoom in zip(self.cards, self.card_zooms):
            if time >= card.start - 0.02:
                self._draw_card(canvas, card, zoom, context, camera_x, camera_y)
        frame = np.asarray(canvas.convert("RGB"))
        blur_x = float(np.clip((camera_x - previous_x) * CAMERA_BLUR_SHUTTER, -CAMERA_BLUR_MAX_PX, CAMERA_BLUR_MAX_PX))
        blur_y = float(np.clip((camera_y - previous_y) * CAMERA_BLUR_SHUTTER, -CAMERA_BLUR_MAX_PX, CAMERA_BLUR_MAX_PX))
        return Image.fromarray(directional_blur_frame(frame, blur_x, blur_y))


class FolderScene(Scene):
    """Carpeta de escritorio: su nombre cambia con lo que decís, el cursor la abre y la cámara entra en ella."""

    def __init__(self, start, end, label_words, caption, meta, click_time, open_time, zoom_start, paper_framing,
                 center=(540, 860)):
        super().__init__(start, end)
        self.label_times = [time for time, _ in label_words]
        self.labels = [text for _, text in label_words]
        self.caption, self.meta = caption, meta
        self.click_time, self.open_time, self.zoom_start = click_time, open_time, zoom_start
        self.paper_framing = paper_framing
        self.paper_zoom = coverage_zoom(paper_framing, paper_framing.zoom)
        self.center = center

    def _label(self, time):
        index = bisect.bisect_right(self.label_times, time) - 1
        return self.labels[index] if index >= 0 else ""

    def _papers(self, folder, open_progress, context):
        """Papeles (con tu video) que salen de la carpeta al abrirse, en abanico."""
        if open_progress <= 0:
            return
        framed = apply_framing(context.display, self.paper_framing, self.paper_zoom)
        content = crop_center(framed, 0.78)
        rise = ease_out_back(open_progress)
        resting_center_y = FOLDER_HEADROOM_PX + 260
        for offset_x, lift, rotation in ((-120, 150, 14), (120, 170, -12), (0, 210, 2)):
            paper = make_card(content, (230, 295), radius=22, rotation_deg=rotation * rise)
            left = folder.width / 2 + offset_x * rise - paper.width / 2
            top = resting_center_y - lift * rise - paper.height / 2
            paste_rgba(folder, paper, left, top)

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
        folder = Image.new("RGBA", (back.width, back.height + FOLDER_HEADROOM_PX), (0, 0, 0, 0))
        folder.alpha_composite(back, (0, FOLDER_HEADROOM_PX))
        self._papers(folder, open_progress, context)
        folder.alpha_composite(front, (0, FOLDER_HEADROOM_PX))
        scale = lerp(0.78, 1.0, ease_out_back(intro))
        folder = folder.resize((int(folder.width * scale), int(folder.height * scale)), Image.Resampling.BILINEAR)
        if intro < 1:
            folder = multiply_alpha(gaussian_blur_rgba(folder, 10 * (1 - intro)), clamp01(intro * 2.5))
        image_center_y = self.center[1] - FOLDER_HEADROOM_PX * scale / 2
        paste_rgba(canvas, folder, self.center[0] - folder.width / 2, image_center_y - folder.height / 2)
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
