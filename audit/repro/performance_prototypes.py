"""Prototipos de los arreglos de rendimiento, medidos antes/después con los cuadros reales de EXEN6302.

Nada de esto cambia el motor: cada arreglo se arma acá como una función nueva y se compara contra la original del
commit auditado (ver common.py), con el mismo cuadro de entrada y el plan v5 congelado. Las variantes se corren
intercaladas en rondas (A, B, A, B…) y se toma el mejor tiempo de cada una, para que otra carga de la compu no
favorezca a ninguna. Para cada arreglo se mide el tiempo por llamada, la diferencia de imagen contra la original y
cuánto se ahorraría en el render entero, usando el tiempo acumulado que midió el perfil (185 s, 932 cuadros).

  1. Cuadros sueltos: leer solo los cuadros pedidos (ffmpeg -ss) en vez de decodificar todo hasta el último.
  2. Cuadros sueltos: cachear el seguimiento de ojos y los pergaminos del mapa entre corridas.
  3. Tarjetas del mapa: sombra cacheada y transformar el video directo al tamaño de la tarjeta.
  4. Máscara de la persona: cuentas enteras y sin agrandar la máscara antes del encuadre.
  5. Zoom con desenfoque en los cortes: sin la copia identidad y sumando en enteros.
  6. Desenfoque gaussiano de palabras y tarjetas: alfa premultiplicado nativo de PIL (modo RGBa).
  7. Fondo del mapa: viñeta con ImageChops en vez de cuentas en float.

Uso, desde la raíz del repo:  ~/editar-con-ia/python/Scripts/python.exe audit/repro/performance_prototypes.py
"""
import os
import subprocess
import sys
import time
from functools import lru_cache

import numpy as np
from PIL import Image, ImageChops, ImageFilter

import common

reel_plan = common.load_plan()
import effects  # noqa: E402
import framing  # noqa: E402
import graphics  # noqa: E402
import motion  # noqa: E402
import render  # noqa: E402
import scenes  # noqa: E402
import segmentation  # noqa: E402
import tracking  # noqa: E402
from constants import ANALYSIS_SIZE, CANVAS_SIZE, COLOR_GRADE_FILTER, FRAMES_PER_SECOND, YELLOW  # noqa: E402
from typography import HEAVY, render_sprite  # noqa: E402
from video_io import FFMPEG  # noqa: E402

PROFILE_RENDER_SECONDS = 185.1
PROFILE_CUMULATIVE_SECONDS = {"tarjetas": 35.8, "mascara": 25.6, "zoom": 10.7, "gauss": 11.8, "fondo": 9.4}
STILL_TIMES = (1.0, 8.4, 14.5, 22.5, 29.5)
MAP_TIMES = tuple(round(13.0 + 0.2 * step, 2) for step in range(20))
MASK_TIMES = (0.5, 1.5, 2.5, 3.5, 4.5, 5.5, 11.3, 11.9, 12.5, 23.5, 24.5, 25.5, 26.5)
ZOOM_BLUR_TIMES = (3.36, 4.70, 16.95, 23.11)
BREAKDOWN_TIME = 15.6
ROUNDS = 5
MILLISECONDS = 1000
VISIBLE_DIFFERENCE = 8


def read_frame_at(seconds, size, extra_filter=None):
    """Un solo cuadro del video del plan, con ffmpeg buscando directo al tiempo pedido (-ss antes de -i)."""
    width, height = size
    filters = [f"fps={FRAMES_PER_SECOND}", f"scale={width}:{height}:flags=bicubic"] + ([extra_filter] if extra_filter else [])
    result = subprocess.run([FFMPEG, "-v", "error", "-ss", f"{seconds:.4f}", "-i", reel_plan.VIDEO_PATH, "-vf", ",".join(filters),
                             "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    if result.returncode != 0 or len(result.stdout) != width * height * 3:
        raise RuntimeError(f"prototipos.read_frame_at: ffmpeg no devolvió el cuadro {seconds:.2f}s de «{reel_plan.VIDEO_PATH}»")
    return np.frombuffer(result.stdout, np.uint8).reshape(height, width, 3).copy()


def compare(variants):
    """Corre las variantes intercaladas ROUNDS veces y devuelve {nombre: (resultado, mejor tiempo en ms)}."""
    best = {name: float("inf") for name in variants}
    results = {}
    for _ in range(ROUNDS):
        for name, function in variants.items():
            begin = time.perf_counter()
            results[name] = function()
            best[name] = min(best[name], time.perf_counter() - begin)
    return {name: (results[name], best[name] * MILLISECONDS) for name in variants}


def patched(replacements, function):
    """Devuelve una función que corre `function` con los atributos reemplazados y después los restaura."""
    def run():
        originals = [(owner, name, getattr(owner, name)) for owner, name, _ in replacements]
        for owner, name, value in replacements:
            setattr(owner, name, value)
        try:
            return function()
        finally:
            for owner, name, value in originals:
                setattr(owner, name, value)
    return run


def difference(first, second):
    """(diferencia media 0–255, % de píxeles que cambian más de VISIBLE_DIFFERENCE)."""
    first = np.asarray(first, np.int16)
    second = np.asarray(second, np.int16)
    delta = np.abs(first - second)
    has_channels = delta.ndim >= 2 and delta.shape[-1] in (3, 4)
    per_pixel = delta.max(axis=-1) if has_channels else delta
    return float(delta.mean()), float(np.mean(per_pixel > VISIBLE_DIFFERENCE) * 100)


def stack(images):
    return np.stack([np.asarray(image) for image in images])


def report(label, before_ms, after_ms, cumulative_key, diff):
    ratio = after_ms / before_ms if before_ms else 1.0
    saved = PROFILE_CUMULATIVE_SECONDS[cumulative_key] * (1 - ratio)
    print(f"  {label}: {before_ms:6.1f} ms → {after_ms:6.1f} ms por llamada ({(1 - ratio) * 100:4.0f} % menos)"
          f" · diferencia media {diff[0]:.2f}/255, {diff[1]:.2f} % de píxeles con más de {VISIBLE_DIFFERENCE}")
    print(f"      en el render entero: {PROFILE_CUMULATIVE_SECONDS[cumulative_key]:.1f} s → ahorro ≈ {saved:.1f} s "
          f"({saved / PROFILE_RENDER_SECONDS * 100:.0f} % de {PROFILE_RENDER_SECONDS:.0f} s)")
    return saved


# ---------------------------------------------------------------- 1 y 2: cuadros sueltos
def stills_with_seek(plan, times, folder):
    os.makedirs(folder, exist_ok=True)
    frame_count, eye_track = render._prepare(plan)
    paths = []
    for still_time in times:
        frame_index = min(frame_count - 1, int(round(still_time * FRAMES_PER_SECOND)))
        seconds = frame_index / FRAMES_PER_SECOND
        display = Image.fromarray(read_frame_at(seconds, CANVAS_SIZE, COLOR_GRADE_FILTER))
        context = scenes.FrameContext(seconds, display, read_frame_at(seconds, ANALYSIS_SIZE), tuple(eye_track[frame_index]))
        path = os.path.join(folder, f"cuadro_{still_time:06.2f}.png")
        Image.fromarray(render._compose(plan, context)).save(path)
        paths.append(path)
    return paths


def stills_section(temp, plan_seconds):
    common.section(1, 7, "Cuadros sueltos: decodificar todo hasta el último contra buscar cada cuadro (-ss)")
    begin = time.perf_counter()
    baseline_paths = render.render_stills(reel_plan.PLAN, list(STILL_TIMES), str(temp / "cuadros_original"))
    baseline_seconds = time.perf_counter() - begin
    begin = time.perf_counter()
    seek_paths = stills_with_seek(reel_plan.PLAN, list(STILL_TIMES), str(temp / "cuadros_con_seek"))
    seek_seconds = time.perf_counter() - begin
    for baseline_path, seek_path in zip(baseline_paths, seek_paths):
        mean, visible = difference(Image.open(baseline_path).convert("RGB"), Image.open(seek_path).convert("RGB"))
        print(f"      {os.path.basename(seek_path)}: diferencia media {mean:.2f}/255, {visible:.2f} % de píxeles con más de {VISIBLE_DIFFERENCE}")
    print(f"  render_stills original: {baseline_seconds:5.1f} s · con -ss por cuadro: {seek_seconds:5.1f} s "
          f"(ahorro {baseline_seconds - seek_seconds:4.1f} s, sin contar los {plan_seconds:.1f} s de armar el plan)")
    common.section(2, 7, "Cuadros sueltos: lo que se rehace en cada corrida aunque no cambie")
    duration = render.probe_duration(reel_plan.VIDEO_PATH)
    frame_count = int(duration * FRAMES_PER_SECOND)
    cut_times = reel_plan.TIMELINE.cut_times() + [scene.start for scene in reel_plan.SCENES]
    begin = time.perf_counter()
    eye_track = tracking.track_eye_band(reel_plan.VIDEO_PATH, FRAMES_PER_SECOND, frame_count, *reel_plan.EYE_TRACKING_START, cut_times)
    track_seconds = time.perf_counter() - begin
    cache_path = temp / "seguimiento.npy"
    np.save(cache_path, eye_track)
    begin = time.perf_counter()
    cached = np.load(cache_path)
    load_track_seconds = time.perf_counter() - begin
    if not np.array_equal(cached, eye_track):
        raise RuntimeError("prototipos.stills_section: el seguimiento leído del .npy no coincide con el calculado")
    begin = time.perf_counter()
    parchments = [graphics.make_parchment((1300, 3800), 3), graphics.make_parchment((1300, 2600), 7)]
    parchment_seconds = time.perf_counter() - begin
    for index, parchment in enumerate(parchments):
        parchment.save(temp / f"pergamino_{index}.png")
    begin = time.perf_counter()
    for index in range(len(parchments)):
        Image.open(temp / f"pergamino_{index}.png").convert("RGB").load()
    load_parchment_seconds = time.perf_counter() - begin
    print(f"  seguimiento de ojos: {track_seconds:4.1f} s calculado · {load_track_seconds * MILLISECONDS:4.0f} ms leído de un .npy (idéntico)")
    print(f"  pergaminos del mapa: {parchment_seconds:4.1f} s calculados al importar el plan · {load_parchment_seconds:4.2f} s leídos de un PNG")
    total_after = (plan_seconds - parchment_seconds + load_parchment_seconds) + (seek_seconds - track_seconds + load_track_seconds)
    print(f"  «reel_plan.py cuadros» de 5 cuadros: {plan_seconds + baseline_seconds:4.1f} s hoy → ≈ {total_after:4.1f} s con los tres arreglos")


# ---------------------------------------------------------------- 3: tarjetas del mapa
@lru_cache(maxsize=16)
def _shadow_layer(size, radius, blur, opacity, offset_y):
    margin = graphics.CARD_SHADOW_MARGIN
    canvas_size = (size[0] + 2 * margin, size[1] + 2 * margin)
    shadow_alpha = Image.new("L", canvas_size, 0)
    shadow_alpha.paste(graphics.rounded_mask(size, radius), (margin, margin + offset_y))
    shadow_alpha = shadow_alpha.filter(ImageFilter.GaussianBlur(blur)).point(lambda value: int(value * opacity))
    shadow = Image.new("RGBA", canvas_size, (0, 0, 0, 255))
    shadow.putalpha(shadow_alpha)
    layer = Image.new("RGBA", canvas_size, (0, 0, 0, 0))
    layer.alpha_composite(shadow)
    return layer


def with_cached_shadow(image, radius, blur=graphics.CARD_SHADOW_BLUR, opacity=graphics.CARD_SHADOW_OPACITY, offset_y=16):
    canvas = _shadow_layer(image.size, radius, blur, opacity, offset_y).copy()
    canvas.alpha_composite(image, (graphics.CARD_SHADOW_MARGIN, graphics.CARD_SHADOW_MARGIN))
    return canvas


def _crop_box(size, aspect_ratio):
    """La misma caja que framing.crop_center sobre una imagen de ese tamaño."""
    width, height = size
    if width / height > aspect_ratio:
        new_width = int(height * aspect_ratio)
        left = (width - new_width) // 2
        return left, 0, left + new_width, height
    new_height = int(width / aspect_ratio)
    top = int(np.clip(height // 2 - new_height // 2, 0, height - new_height))
    return 0, top, width, top + new_height


def framed_card(image, card_framing, zoom, card_size):
    """apply_framing + crop_center + resize en una sola transformación, directo al tamaño de la tarjeta."""
    left, top, right, bottom = _crop_box(image.size, card_size[0] / card_size[1])
    scale_x, scale_y = (right - left) / card_size[0], (bottom - top) / card_size[1]
    a, b, c, d, e, f = framing._inverse_coefficients(card_framing, zoom)
    coefficients = (a * scale_x, b * scale_y, c + a * left + b * top, d * scale_x, e * scale_y, f + d * left + e * top)
    return image.transform(card_size, Image.Transform.AFFINE, coefficients, resample=Image.Resampling.BILINEAR, fillcolor=(0, 0, 0))


def draw_card_direct(self, canvas, card, zoom, context, camera_x, camera_y):
    """scenes.MapScene._draw_card con framed_card en lugar de encuadrar el cuadro entero (el resto, igual)."""
    time_now = context.time
    center_x = card.world_center[0] - camera_x
    center_y = card.world_center[1] - camera_y
    if not (-scenes.OFFSCREEN_MARGIN_PX < center_y < scenes.CANVAS_HEIGHT + scenes.OFFSCREEN_MARGIN_PX):
        return
    progress = scenes.clamp01((time_now - card.start) / scenes.CARD_ENTRANCE_SECONDS)
    content = framed_card(context.display, card.content_framing, zoom, card.size).convert("RGBA")
    for block in card.inner_blocks:
        block.draw(content, time_now)
    image = scenes.make_card(content, card.size, rotation_deg=card.rotation_deg * scenes.lerp(2.2, 1.0, scenes.ease_out_cubic(progress)))
    scale = scenes.lerp(0.72, 1.0, scenes.ease_out_back(progress))
    if abs(scale - 1) > 0.01:
        image = image.resize((int(image.width * scale), int(image.height * scale)), Image.Resampling.BILINEAR)
    if progress < 1:
        image = scenes.multiply_alpha(scenes.gaussian_blur_rgba(image, 10 * (1 - progress)), scenes.clamp01(progress * 2.5))
    scenes.paste_rgba(canvas, image, center_x - image.width / 2, center_y - image.height / 2)
    if card.label and time_now >= card.label_start:
        pill_progress = scenes.clamp01((time_now - card.label_start) / scenes.PILL_ENTRANCE_SECONDS)
        pill = scenes.make_pill(card.label)
        pill_scale = scenes.lerp(0.6, 1.0, scenes.ease_out_back(pill_progress))
        pill = pill.resize((max(1, int(pill.width * pill_scale)), max(1, int(pill.height * pill_scale))), Image.Resampling.BILINEAR)
        pill = scenes.multiply_alpha(pill, scenes.clamp01(pill_progress * 3))
        pill_center_y = center_y + card.size[1] * scale / 2 + 6
        scenes.paste_rgba(canvas, pill, center_x - pill.width / 2, pill_center_y - pill.height / 2)


def card_breakdown(map_scene, display):
    """Cuánto cuesta cada paso de una tarjeta ya quieta (sin la entrada)."""
    card = map_scene.cards[0]
    zoom = map_scene.card_zooms[0]
    framed = framing.apply_framing(display, card.content_framing, zoom)
    content = framing.crop_center(framed, card.size[0] / card.size[1]).resize(card.size, Image.Resampling.BILINEAR).convert("RGBA")
    steps = {
        "encuadrar el cuadro entero (apply_framing 1080×1920)": lambda: framing.apply_framing(display, card.content_framing, zoom),
        "recortar y achicar a la tarjeta": lambda: framing.crop_center(framed, card.size[0] / card.size[1]).resize(card.size, Image.Resampling.BILINEAR),
        "encuadrar directo a 560×700 (framed_card)": lambda: framed_card(display, card.content_framing, zoom, card.size),
        "sombra (graphics._with_shadow)": lambda: graphics._with_shadow(content, 44),
        "sombra cacheada": lambda: with_cached_shadow(content, 44),
        "tarjeta completa con giro (make_card)": lambda: graphics.make_card(content, card.size, rotation_deg=card.rotation_deg),
    }
    for name, (_, milliseconds) in compare(steps).items():
        print(f"      {name:<54} {milliseconds:6.1f} ms")


def cards_section():
    common.section(3, 7, "Tarjetas del mapa (MapScene, 13–17 s): sombra cacheada y encuadre directo a la tarjeta")
    map_scene = next(scene for scene in reel_plan.SCENES if isinstance(scene, scenes.MapScene))
    frames = {moment: Image.fromarray(read_frame_at(moment, CANVAS_SIZE, COLOR_GRADE_FILTER)) for moment in MAP_TIMES}
    print("  desglose de una tarjeta quieta:")
    card_breakdown(map_scene, frames[BREAKDOWN_TIME])

    def render_all():
        return [map_scene.render(scenes.FrameContext(moment, frames[moment], None, (0, 0))) for moment in MAP_TIMES]

    shadow = [(graphics, "_with_shadow", with_cached_shadow)]
    results = compare({"original": render_all,
                       "sombra": patched(shadow, render_all),
                       "sombra y directo": patched(shadow + [(scenes.MapScene, "_draw_card", draw_card_direct)], render_all)})
    count = len(MAP_TIMES)
    baseline, baseline_ms = results["original"]
    shadow_only, shadow_ms = results["sombra"]
    direct, direct_ms = results["sombra y directo"]
    report("MapScene.render, solo sombra cacheada", baseline_ms / count, shadow_ms / count, "tarjetas",
           difference(stack(baseline), stack(shadow_only)))
    return report("MapScene.render, sombra cacheada + encuadre directo", baseline_ms / count, direct_ms / count, "tarjetas",
                  difference(stack(baseline), stack(direct)))


# ---------------------------------------------------------------- 4: máscara de la persona
def foreground_integer(analysis_frame):
    """segmentation._foreground con cuentas enteras sobre uint8 (mismos umbrales)."""
    value = analysis_frame.max(axis=2).astype(np.int32)
    spread = value - analysis_frame.min(axis=2).astype(np.int32)
    saturated = spread * 100 > round(segmentation.SATURATION_THRESHOLD * 100) * value
    dark = value * 100 < round(segmentation.DARK_THRESHOLD * 100) * 255
    mixed = (spread * 100 > round(segmentation.MIXED_SATURATION_THRESHOLD * 100) * value) & (
        value * 100 < round(segmentation.MIXED_DARK_THRESHOLD * 100) * 255)
    cleaned = Image.fromarray(((saturated | dark | mixed).astype(np.uint8)) * 255).filter(ImageFilter.MedianFilter(5))
    return np.asarray(cleaned) > 127


def person_mask_small(analysis_frame, eye_center_source):
    """segmentation.person_mask sin el agrandado final a 1080×1920 (devuelve la máscara a media resolución)."""
    foreground = foreground_integer(analysis_frame)
    height, width = foreground.shape
    scale = width / CANVAS_SIZE[0]
    eye_x, eye_y = eye_center_source[0] * scale, eye_center_source[1] * scale
    head_left = int(np.clip(eye_x - segmentation.HEAD_HALF_WIDTH_SOURCE_PX * scale, 0, width))
    head_right = int(np.clip(eye_x + segmentation.HEAD_HALF_WIDTH_SOURCE_PX * scale, 0, width))
    search_top = int(np.clip(eye_y - segmentation.HEAD_SEARCH_ABOVE_EYES_SOURCE_PX * scale, 0, height))
    shoulders_row = int(np.clip(eye_y + segmentation.SHOULDERS_BELOW_EYES_SOURCE_PX * scale, 0, height))
    mask = np.zeros_like(foreground)
    mask[shoulders_row:] = foreground[shoulders_row:]
    if head_right > head_left and shoulders_row > search_top:
        columns = foreground[search_top:shoulders_row, head_left:head_right]
        first_rows = np.where(columns.any(axis=0), columns.argmax(axis=0), columns.shape[0]).astype(np.float32)
        first_rows = segmentation._smooth_edge(first_rows)
        rows = np.arange(columns.shape[0], dtype=np.float32)[:, None]
        mask[search_top:shoulders_row, head_left:head_right] |= rows >= first_rows[None, :]
    return Image.fromarray(mask.astype(np.uint8) * 255).filter(ImageFilter.GaussianBlur(segmentation.EDGE_FEATHER_PX))


def subject_mask_folded(scene, context):
    """TalkingScene.subject_mask encuadrando la máscara chica directo (la escala va dentro de la transformación)."""
    current, zoom, _, _ = scene.timeline.at(context.time)
    small = person_mask_small(context.analysis, context.eye_center)
    shrink = small.width / CANVAS_SIZE[0]
    coefficients = tuple(value * shrink for value in framing._inverse_coefficients(current, zoom))
    return small.transform(CANVAS_SIZE, Image.Transform.AFFINE, coefficients, resample=Image.Resampling.BILINEAR, fillcolor=0)


def mask_section():
    common.section(4, 7, "Máscara de la persona (texto detrás de la cabeza): cuentas enteras y sin agrandar antes")
    talking = next(scene for scene in reel_plan.SCENES if isinstance(scene, scenes.TalkingScene))
    analyses = {moment: read_frame_at(moment, ANALYSIS_SIZE) for moment in MASK_TIMES}
    eye_center = tuple(float(value) for value in reel_plan.EYE_TRACKING_START[1])
    exact = all(np.array_equal(segmentation._foreground(frame), foreground_integer(frame)) for frame in analyses.values())
    print(f"  la versión entera da la misma máscara binaria que la original en los {len(analyses)} cuadros: {'sí' if exact else 'NO'}")
    results = compare({
        "original": lambda: [talking.subject_mask(scenes.FrameContext(moment, None, analyses[moment], eye_center)) for moment in MASK_TIMES],
        "arreglo": lambda: [subject_mask_folded(talking, scenes.FrameContext(moment, None, analyses[moment], eye_center)) for moment in MASK_TIMES]})
    count = len(MASK_TIMES)
    (before, before_ms), (after, after_ms) = results["original"], results["arreglo"]
    return report("máscara encuadrada", before_ms / count, after_ms / count, "mascara", difference(stack(before), stack(after)))


# ---------------------------------------------------------------- 5: zoom con desenfoque
def zoom_blur_lean(image, strength, center):
    """effects.zoom_blur sin transformar la copia identidad (escala 1) y sumando en uint16."""
    if strength < 0.004:
        return image
    accumulator = np.asarray(image, np.uint16).copy()
    center_x, center_y = center
    for sample in range(1, effects.ZOOM_BLUR_SAMPLES):
        scale = 1 + strength * sample / (effects.ZOOM_BLUR_SAMPLES - 1)
        inverse = 1 / scale
        coefficients = (inverse, 0, center_x * (1 - inverse), 0, inverse, center_y * (1 - inverse))
        accumulator += np.asarray(image.transform(image.size, Image.Transform.AFFINE, coefficients,
                                                  resample=Image.Resampling.BILINEAR), np.uint16)
    return Image.fromarray((accumulator // effects.ZOOM_BLUR_SAMPLES).astype(np.uint8))


def zoom_section():
    common.section(5, 7, "Zoom con desenfoque en los cortes: sin la copia identidad y sumando en enteros")
    images = []
    for moment in ZOOM_BLUR_TIMES:
        current, zoom, _, _ = reel_plan.TIMELINE.at(moment)
        images.append((framing.apply_framing(Image.fromarray(read_frame_at(moment, CANVAS_SIZE, COLOR_GRADE_FILTER)), current, zoom),
                       (current.face_x, current.face_y)))
    strength = scenes.ZOOM_BLUR_STRENGTH
    results = compare({"original": lambda: [effects.zoom_blur(image, strength, center) for image, center in images],
                       "arreglo": lambda: [zoom_blur_lean(image, strength, center) for image, center in images]})
    count = len(images)
    (before, before_ms), (after, after_ms) = results["original"], results["arreglo"]
    return report("zoom_blur", before_ms / count, after_ms / count, "zoom", difference(stack(before), stack(after)))


# ---------------------------------------------------------------- 6: desenfoque gaussiano premultiplicado
def gaussian_blur_native(image, radius):
    if radius < motion.MIN_GAUSSIAN_BLUR_PX:
        return image
    return image.convert("RGBa").filter(ImageFilter.GaussianBlur(radius)).convert("RGBA")


def gauss_section():
    common.section(6, 7, "Desenfoque gaussiano (entradas «slam», salidas «blur», tarjetas): modo RGBa de PIL")
    sprites = [render_sprite("POTENCIAR", HEAVY, 190, YELLOW, True).image,
               render_sprite("trabajo", HEAVY, 120, (255, 255, 255), False).image]
    card = graphics.make_card(Image.new("RGB", (560, 700), (120, 90, 80)), (560, 700), rotation_deg=-5)
    cases = [(sprite, radius) for sprite in sprites for radius in (4.0, 9.0, 16.0)] + [(card, 6.0)]
    results = compare({"original": lambda: [motion.gaussian_blur_rgba(image, radius) for image, radius in cases],
                       "arreglo": lambda: [gaussian_blur_native(image, radius) for image, radius in cases]})
    (before, before_ms), (after, after_ms) = results["original"], results["arreglo"]
    before_premultiplied = np.concatenate([motion.to_premultiplied(image).reshape(-1, 4) for image in before])
    after_premultiplied = np.concatenate([motion.to_premultiplied(image).reshape(-1, 4) for image in after])
    return report("gaussian_blur_rgba (comparado en color premultiplicado, que es lo que se ve)", before_ms / len(cases),
                  after_ms / len(cases), "gauss", difference(before_premultiplied * 255, after_premultiplied * 255))


# ---------------------------------------------------------------- 7: fondo del mapa
@lru_cache(maxsize=None)
def vignette_image():
    return Image.fromarray(np.repeat((graphics.vignette_mask() * 255 + 0.5).astype(np.uint8), 3, axis=2))


def background_fast(scene, camera_x, camera_y):
    height, width = scene.parchment.shape[:2]
    left = int(np.clip(camera_x, 0, width - scenes.CANVAS_WIDTH))
    top = int(np.clip(camera_y, 0, height - scenes.CANVAS_HEIGHT))
    crop = Image.fromarray(scene.parchment[top:top + scenes.CANVAS_HEIGHT, left:left + scenes.CANVAS_WIDTH])
    return ImageChops.multiply(crop, vignette_image()).convert("RGBA")


def background_section():
    common.section(7, 7, "Fondo del mapa: viñeta con ImageChops en vez de float por cuadro")
    map_scene = next(scene for scene in reel_plan.SCENES if isinstance(scene, scenes.MapScene))
    cameras = [map_scene._camera(moment) for moment in MAP_TIMES]
    results = compare({"original": lambda: [map_scene._background(*camera) for camera in cameras],
                       "arreglo": lambda: [background_fast(map_scene, *camera) for camera in cameras]})
    (before, before_ms), (after, after_ms) = results["original"], results["arreglo"]
    return report("MapScene._background", before_ms / len(cameras), after_ms / len(cameras), "fondo", difference(stack(before), stack(after)))


def main():
    global reel_plan
    common.banner("Prototipos de rendimiento (antes/después con cuadros reales)")
    temp = common.new_temp_folder("prototipos")
    begin = time.perf_counter()
    reel_plan = common.load_plan()   # mide cuánto tarda armar el plan, como al correr «reel_plan.py cuadros»
    plan_seconds = time.perf_counter() - begin
    stills_section(temp, plan_seconds)
    savings = {"tarjetas": cards_section(), "máscara": mask_section(), "zoom": zoom_section(),
               "gauss": gauss_section(), "fondo": background_section()}
    total = sum(savings.values())
    common.summary([f"Render entero: ahorro proyectado ≈ {total:.0f} s de {PROFILE_RENDER_SECONDS:.0f} s "
                   f"({total / PROFILE_RENDER_SECONDS * 100:.0f} %)"] +
                  [f"  {name}: ≈ {seconds:.1f} s" for name, seconds in savings.items()] +
                  [f"Carpeta temporal: {temp}"], ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
