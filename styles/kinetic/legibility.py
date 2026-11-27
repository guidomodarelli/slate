"""Que un texto detrás de la persona se llegue a leer (regla de Guido, 26/11/2026: «si vos ves que la palabra nunca se
va a ver, bueno, podés comer un poco de margen»).

Un texto «detrás de la cabeza» se ve donde no está la persona. Si la cabeza lo tapa casi entero todo el tiempo que está
en pantalla («NO IMPORTA» en la v8 con la zona segura), no se lee nunca. Antes de dibujar, para cada bloque con texto
detrás se mide, con la máscara de la persona de cada cuadro, qué parte de la tinta de cada palabra queda a la vista:
  · una palabra se lee en un cuadro si se ve al menos READABLE_VISIBLE_FRACTION de su tinta; el bloque se lee si cada
    palabra se lee MIN_READABLE_SECONDS seguidos y, además, casi todo el tiempo que está en pantalla (al menos
    FIXED_READABLE_SHARE: Guido, «Sí, subilo»). Si se lee así, queda como está;
  · si no, el bloque sube de a LIFT_STEP_PX, comiendo margen: hasta el borde de arriba del área segura y, si no alcanza,
    dentro de la zona de precaución de arriba, hasta CAUTION_TOP (instagram_zones.py: «+ Reels Amigos» está solo en
    el primer reel). En esa zona entra solo lo que se distingue de la interfaz de Instagram (ZONES.stands_out: grande
    y grueso, o de color y no chico; Guido: «el problema es cuando es chiquitito y se puede llegar a confundir con los
    botones»), con el mismo criterio que el verificador. Se elige la subida más chica con la que se lee así;
  · si ninguna subida alcanza, sus palabras pasan adelante de la persona (que se lea un rato no basta).
Los umbrales salen de verification/thresholds.py: los mismos que usa el chequeo «Legible» del verificador.
La decisión se guarda en la caché en disco: los cuadros sueltos no la recalculan.
"""
import hashlib
import importlib.util
import math
import os
import pickle
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import numpy as np
from PIL import Image

from constants import CANVAS_HEIGHT, CANVAS_SIZE, FRAMES_PER_SECOND
from disk_cache import cache_key, cached_array, file_identity, source_fingerprint
from layout_record import INK_ALPHA_THRESHOLD, ink_box
from safe_layout import CAUTION_BOTTOM, CAUTION_TOP, SAFE_TOP, ZONES, block_box, resting_time
from scenes import FrameContext
from text_layers import ALL_LAYERS, BEHIND_LAYER, WordBlock, is_accent

THRESHOLDS_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "verification", "thresholds.py"))
THRESHOLDS_MODULE_NAME = "slate_verification_thresholds"
SAMPLE_EVERY_FRAMES = 2
LIFT_STEP_PX = 10
MASK_PERSON_LEVEL = 128
READ_WORKERS = 8
FRONT = -1   # en la caché: «pasalo adelante»
# Lo que da pickle con una escena que no se puede serializar (por ejemplo, una subclase definida adentro de una función)
UNPICKLABLE_ERRORS = (pickle.PicklingError, TypeError, AttributeError)
# Lo de detrás se tiene que leer casi siempre (Guido, 26/11/2026, mirando «NO IMPORTA» de la v8: «Sí, subilo»). En la
# v8, subirlo 50 px ya daba 0,5 s seguidos legibles pero solo el 24 % del tiempo; 110 px, el 55 %; 140 px, el 94 %.
FIXED_READABLE_SHARE = 0.9


def _load_thresholds():
    """Los umbrales del verificador, cargados por ruta (el motor no tiene verification/ en su sys.path)."""
    if THRESHOLDS_MODULE_NAME not in sys.modules:
        spec = importlib.util.spec_from_file_location(THRESHOLDS_MODULE_NAME, THRESHOLDS_PATH)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        sys.modules[THRESHOLDS_MODULE_NAME] = module
    return sys.modules[THRESHOLDS_MODULE_NAME]


THRESHOLDS = _load_thresholds()
READABLE_VISIBLE_FRACTION = THRESHOLDS.READABLE_VISIBLE_FRACTION
MIN_READABLE_SECONDS = THRESHOLDS.MIN_READABLE_SECONDS
HIGHEST_TOP = CAUTION_TOP   # lo más alto adonde sube algo de detrás: nunca la barra que Instagram tapa siempre
# La misma cuenta que el chequeo «Legible» del verificador: hacen falta MIN_READABLE_FRAMES cuadros seguidos (13 a 25
# cps). Midiendo un cuadro de cada SAMPLE_EVERY_FRAMES, k muestras seguidas cubren (k − 1) × SAMPLE_EVERY_FRAMES + 1
# cuadros, así que se piden las suficientes para cubrirlos (7): con redondeo hacia abajo (6) una palabra legible solo en
# los cuadros 0–11 pasaba acá y el verificador la marcaba.
MIN_READABLE_FRAMES = max(1, math.ceil(MIN_READABLE_SECONDS * FRAMES_PER_SECOND - 1e-9))
MIN_READABLE_SAMPLES = math.ceil((MIN_READABLE_FRAMES - 1) / SAMPLE_EVERY_FRAMES) + 1


def visible_fraction(word_alpha, mask_array):
    """Qué parte de la tinta (alfa ≥ 50 %) no tapa la persona (máscara < 50 %). None si la palabra no pinta nada."""
    ink = word_alpha >= INK_ALPHA_THRESHOLD
    total = int(ink.sum())
    if total == 0:
        return None
    return float((ink & (mask_array < MASK_PERSON_LEVEL)).sum()) / total


class WordInk:
    """La tinta de una palabra en un cuadro (recortada a su caja) y la franja de la máscara de la persona que puede
    llegar a tapar esa caja subiéndola hasta max_lift píxeles: alcanza para saber cuánto se ve con cada subida, sin
    volver a dibujar. Guarda copias de esos recortes, no los arreglos del cuadro entero (con títulos largos y muchos
    cuadros medidos, se iba la memoria)."""

    def __init__(self, alpha, mask_array, max_lift=0):
        ink = alpha >= INK_ALPHA_THRESHOLD
        rows, columns = np.nonzero(ink)
        self.empty = rows.size == 0
        if self.empty:
            return
        self.top, self.left = int(rows.min()), int(columns.min())
        bottom, right = int(rows.max()) + 1, int(columns.max()) + 1
        self.ink = ink[self.top:bottom, self.left:right].copy()
        self.total = int(self.ink.sum())
        self.max_lift = max(0, int(max_lift))
        self.region_top = max(0, self.top - self.max_lift)
        self.person = (mask_array[self.region_top:bottom, self.left:right] >= MASK_PERSON_LEVEL).copy()

    def visible(self, lift):
        """Fracción visible con el bloque lift píxeles más arriba (lo que sale del cuadro por arriba no se cuenta)."""
        if lift > self.max_lift:
            raise ValueError(f"WordInk.visible: se midió para subir hasta {self.max_lift} px, no {lift}")
        height = self.ink.shape[0]
        top = self.top - lift
        clipped = max(0, -top)
        if clipped >= height:
            return 0.0
        rows = slice(top + clipped - self.region_top, top + height - self.region_top)
        covered = self.person[rows] & self.ink[clipped:]
        return float(self.ink[clipped:].sum() - covered.sum()) / self.total


def _longest_run(flags):
    longest = current = 0
    for flag in flags:
        current = current + 1 if flag else 0
        longest = max(longest, current)
    return longest


def is_readable(samples, lift=0):
    """samples: por cuadro medido, {palabra: WordInk}. Se lee si cada palabra pasa el umbral en una racha larga."""
    words = {word for sample in samples for word in sample}
    return all(_longest_run(word in sample and sample[word].visible(lift) >= READABLE_VISIBLE_FRACTION
                            for sample in samples) >= MIN_READABLE_SAMPLES for word in words)


def readable_share(samples, lift=0):
    """La parte del tiempo en pantalla en que se lee la palabra que peor sale (0 a 1)."""
    words = {word for sample in samples for word in sample}
    shares = []
    for word in words:
        present = [sample[word] for sample in samples if word in sample]
        shares.append(sum(ink.visible(lift) >= READABLE_VISIBLE_FRACTION for ink in present) / len(present))
    return min(shares) if shares else 1.0


def _measured_frames(plan, block, frame_count, scene_at):
    """Los cuadros medidos del bloque: todos los de su tiempo en pantalla (cuadro por medio). En las escenas sin máscara
    la capa de atrás va encima de la persona: esos cuadros cuentan como sin tapar (ver _samples)."""
    first = max(0, int(block.start * FRAMES_PER_SECOND))
    last = min(frame_count - 1, int(block.end * FRAMES_PER_SECOND))
    return list(range(first, last + 1, SAMPLE_EVERY_FRAMES))


def _samples(plan, block, frames, eye_track, read_analysis, scene_at, max_lift=0):
    """Por cada cuadro medido, la tinta de cada palabra de detrás con la máscara de la persona (lo justo para medir
    subidas hasta max_lift). En una escena sin máscara nada la tapa: la máscara va vacía (la regla de «detrás» del
    layout: solo cuenta lo que de verdad va detrás)."""
    masked = [index for index in frames if scene_at(plan.scenes, index / FRAMES_PER_SECOND).supports_subject_mask]
    with ThreadPoolExecutor(max_workers=READ_WORKERS) as pool:
        analyses = dict(zip(masked, pool.map(read_analysis, masked)))
    nobody = np.zeros((CANVAS_SIZE[1], CANVAS_SIZE[0]), np.uint8)
    samples = []
    for index in frames:
        time = index / FRAMES_PER_SECOND
        if index in analyses:
            mask = np.asarray(scene_at(plan.scenes, time).subject_mask(FrameContext(time, None, analyses[index],
                                                                                      tuple(eye_track[index]))))
        else:
            mask = nobody
        sample = {}
        for word_index, word in enumerate(block.words):
            if not word.behind_subject:
                continue
            canvas = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 0))
            block.draw(canvas, time, BEHIND_LAYER, only_word=word_index)
            ink = WordInk(np.asarray(canvas.getchannel("A")), mask, max_lift)
            if not ink.empty:
                sample[word_index] = ink
        samples.append(sample)
    return samples


def _word_ink_box(block, time, word_index):
    """La caja de tinta de una palabra del bloque (de adelante o de atrás) en ese momento, o None si no se ve."""
    canvas = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 0))
    block.draw(canvas, time, ALL_LAYERS, only_word=word_index)
    return ink_box(canvas)


@dataclass(frozen=True)
class WordLook:
    """Lo que hace falta de una palabra para saber si puede entrar en la zona de precaución: lo más alto que llega su
    tinta en los cuadros medidos (highest_top), su alto en reposo, el grosor de su letra y si es de color."""
    highest_top: int
    height: int
    weight: str
    accent: bool

    def stands_out(self):
        return ZONES.stands_out(self.height, self.weight, self.accent, CANVAS_HEIGHT)


def _word_looks(block, frames):
    """Cómo es cada palabra del bloque (todas, también las de adelante: suben juntas)."""
    rest = resting_time(block)
    looks = []
    for word_index, word in enumerate(block.words):
        tops = [box[1] for box in (_word_ink_box(block, index / FRAMES_PER_SECOND, word_index) for index in frames) if box]
        rest_box = _word_ink_box(block, rest, word_index)
        if tops and rest_box:
            looks.append(WordLook(min(tops), rest_box[3] - rest_box[1], word.weight, is_accent(word.color)))
    return looks


def caution_limit(looks, max_lift):
    """La subida más grande (hasta max_lift) con la que en la zona de precaución entran solo palabras que se
    distinguen de la interfaz de Instagram. Subiendo, una palabra que entra ya no sale (el tope es CAUTION_TOP): la
    que no se distingue manda, desde la que está más abajo."""
    limit = max_lift
    for look in looks:
        if not look.stands_out():
            limit = min(limit, max(0, look.highest_top - CAUTION_BOTTOM))
    return limit


def _decide(plan, block, frame_count, eye_track, read_analysis, scene_at):
    """Cuántos píxeles subir el bloque para que se lea (0 si ya se lee), o FRONT si ni así. Primero sin salir del
    área segura; si no alcanza, dentro de la zona de precaución, mientras lo que entra ahí se distinga."""
    frames = _measured_frames(plan, block, frame_count, scene_at)
    box = block_box(block)
    if not frames or box is None:
        return 0
    max_lift = max(0, box[1] - HIGHEST_TOP)
    in_safe_area = min(max_lift, max(0, box[1] - SAFE_TOP))
    samples = _samples(plan, block, frames, eye_track, read_analysis, scene_at, max_lift)
    lift = lift_to_read(samples, in_safe_area)
    if lift == FRONT and max_lift > in_safe_area:
        lift = lift_to_read(samples, caution_limit(_word_looks(block, frames), max_lift))
    return lift


def lift_candidates(max_lift):
    """Las subidas que se prueban: 0 (dejarlo donde está), de a LIFT_STEP_PX y, al final, max_lift aunque no sea
    múltiplo del paso. Con el área segura en 215 y la zona de precaución en 108 el tope es 107: sin ese último, se
    probaba hasta 100 y un texto que se lee subiéndolo 107 iba adelante (Codex, PR #10)."""
    lifts = list(range(0, max_lift + 1, LIFT_STEP_PX))
    if lifts[-1] != max_lift:
        lifts.append(max_lift)
    return lifts


def lift_to_read(samples, max_lift):
    """La subida más chica de lift_candidates(max_lift) con la que el bloque se lee casi siempre: la racha del
    verificador y al menos FIXED_READABLE_SHARE del tiempo. FRONT si ninguna alcanza."""
    for lift in lift_candidates(max_lift):
        if is_readable(samples, lift) and readable_share(samples, lift) >= FIXED_READABLE_SHARE:
            return lift
    return FRONT


def _decision_key(plan, block, eye_track, video_identity):
    digest = hashlib.sha256()
    # Todo lo que cambia dónde y cómo se ve cada palabra: entrance_seconds mueve, escala, desenfoca y transparenta
    # la palabra mientras entra.
    digest.update(pickle.dumps((block.words, block.anchor, block.start, block.end, block.exit_style, block.recede,
                                block.entrance_seconds), protocol=pickle.HIGHEST_PROTOCOL))
    digest.update(pickle.dumps(plan.scenes, protocol=pickle.HIGHEST_PROTOCOL))
    digest.update(np.ascontiguousarray(eye_track).tobytes())
    return cache_key(video_identity, digest.hexdigest(), READABLE_VISIBLE_FRACTION, MIN_READABLE_SECONDS,
                     SAFE_TOP, HIGHEST_TOP, FIXED_READABLE_SHARE,
                     source_fingerprint("legibility", "segmentation", "text_layers", "scenes"))


def lift_block(block, pixels):
    """Sube el bloque entero pixels píxeles: el ancla y, si se aleja (recede), también el lugar adonde va. Así toda
    la animación queda corrida igual, que es lo que se midió (subir solo el ancla se iba perdiendo durante el recede)."""
    block.translate(0, -pixels)


def _bring_to_front(block):
    for word in block.words:
        word.behind_subject = False
    block.behind_subject = False


def keep_readable(plan, frame_count, eye_track, read_analysis, scene_at, report=print):
    """Revisa cada bloque con texto detrás de la persona y, si no se lee casi siempre, lo sube o lo pasa adelante.
    read_analysis(cuadro) da el cuadro de análisis; scene_at(escenas, tiempo), la escena de ese momento."""
    video_identity = file_identity(plan.video_path)
    for block in plan.text_blocks:
        if not isinstance(block, WordBlock) or not block.has_words_behind():
            continue
        def decide():
            return _decide(plan, block, frame_count, eye_track, read_analysis, scene_at)
        try:
            key = _decision_key(plan, block, eye_track, video_identity)
        except UNPICKLABLE_ERRORS:
            key = None   # una escena propia del plan que no se puede serializar: se decide igual, sin caché
        decision = decide() if key is None else int(cached_array("legibility", key, lambda: np.array(decide()))[()])
        if decision == 0:
            continue
        label = block.layout_label()
        if decision == FRONT:
            _bring_to_front(block)
            report(f"  · «{label}» no se lee casi siempre detrás de la cabeza ni subiéndolo hasta {HIGHEST_TOP} px: "
                   "lo paso adelante")
            continue
        top = block_box(block)[1] - decision
        lift_block(block, decision)
        into_caution = (f", {SAFE_TOP - top} px dentro de la zona de precaución de arriba (se distingue de Instagram)"
                        if top < SAFE_TOP else "")
        report(f"  · «{label}» casi no se veía detrás de la cabeza: lo subo {decision} px para que se lea{into_caution}")
