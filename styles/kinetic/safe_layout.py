"""El área segura del reel: dónde puede ir un texto o un gráfico sin que lo tape Instagram (ni quede pegado al borde).

Las zonas salen de verification/instagram_zones.py (la misma fuente que usa el verificador): la barra de arriba y,
debajo, la zona de precaución («+ Reels Amigos» en el primer reel), la columna de íconos de la derecha (desde
y = 900), la parte de abajo con el usuario y la descripción, y el aire de los costados. Lo libre tiene forma de L:
arriba de la columna de íconos se puede llegar hasta el aire del borde derecho; desde ahí para abajo, solo hasta la
columna. La zona de precaución queda afuera: solo la usan, a propósito, legibility.py (los textos de detrás que suben)
y las letras que un gráfico dibuja (el «LEVEL UP!» pixel) cuando se distinguen de Instagram (ZONES.stands_out), como en
el verificador. Arriba de ella (la barra de la hora), nada.

Para el plan:
    SAFE_LEFT, SAFE_TOP, SAFE_RIGHT, SAFE_BOTTOM      el rectángulo seguro (safe_area())
    SAFE_CENTER_X                                    su centro (corrido a la izquierda por la columna de íconos)
    UPPER_RIGHT, ICONS_TOP                           hasta dónde se llega a la derecha arriba de los íconos
    CAUTION_TOP, CAUTION_BOTTOM                      la zona de precaución de arriba (CAUTION_TOP: lo más alto)
    pin(block, left=…, bottom=…)                     mueve un bloque de texto para que su tinta toque esos bordes
    keep_inside(blocks)                              lo que quedó en una zona se corre lo mínimo para salir; lo que
                                                     no entra (más grande que lo libre) se avisa y no se toca
                                                     (also left in place, with a warning, when it would only fit
                                                     after moving more than MAX_FIT_VERTICAL_SHIFT_PX vertically)
    warn_about_scenes(scenes, frame_count, scene_at) avisa qué gráfico de una escena (el robotito y los objetos de la
                                                     escena «sistema», una tarjeta, el celular, la carpeta) cae en una
                                                     zona, con el mismo chequeo del verificador; lo corre el render
                                                     antes de dibujar. No mueve nada (ver la función)
"""
import itertools
import math
from collections import defaultdict
from dataclasses import dataclass

from PIL import Image

import kinetic_paths  # noqa: F401  (suma verification/: las zonas son las mismas que usa el verificador)
import instagram_zones  # noqa: E402  (después de kinetic_paths, que lo deja importable)
from constants import CANVAS_HEIGHT, CANVAS_SIZE, CANVAS_WIDTH, FRAMES_PER_SECOND, RECEDE_SECONDS
from layout_checks import Element, Layout, check_instagram_zones  # noqa: E402  (el chequeo del verificador)
from layout_record import KIND_GRAPHIC, LAYOUT_LETTERS_KEY, LayoutRecorder, LetterLook, active_recorder, ink_box, wipe
from results import WARNING  # noqa: E402
from text_layers import ALL_LAYERS, WordBlock

# Para medir la tinta de un bloque sin que se corte en el borde, se dibuja en un lienzo con este margen alrededor.
MEASURE_MARGIN_PX = 600
RESTING_EPSILON_SECONDS = 0.01
GRAPHIC_SAMPLES = 24
MAX_MEASURE_SECONDS = 4.0
FIT_ATTEMPTS = 4
# The furthest keep_inside moves an element up or down to fit it. Real vertical fits are small (a text under the caption
# moves a few dozen px; pixel letters, ~65; the running robot along the floor, 312). Horizontal ones can be large (a
# stopwatch against the right edge moves 330 px) and never cross the face, so they are not bounded. A larger vertical
# move only fits the other rectangle of the L, mid-screen: in the Multitas descargo a 721 px block (6 px wider than the
# lower safe area) jumped 560 px up, over the eyes (Guido, 15/12/2026). That is not fitting: warn and leave it.
MAX_FIT_VERTICAL_SHIFT_PX = 400
GRID_NUDGE_PX = 8   # el píxel más grande del pixel art (cronómetro, «level up»)
SCENE_FIX_HINT = " (corregilo en el plan: las escenas no se corren solas)"
MEASURE_ELEMENT_ID = "measure"   # el gráfico que se mide, en el registrador de graphic_parts
MORE_PROBLEMS_MARK = "…"   # la línea «… y N más» del verificador


ZONES = instagram_zones   # el módulo de las zonas (legibility.py y las pruebas lo toman de acá)
SAFE_LEFT, SAFE_TOP, SAFE_RIGHT, SAFE_BOTTOM = ZONES.safe_area(CANVAS_WIDTH, CANVAS_HEIGHT)
SAFE_CENTER_X = (SAFE_LEFT + SAFE_RIGHT) / 2
UPPER_RIGHT = ZONES.inner_frame(CANVAS_WIDTH, CANVAS_HEIGHT)[2]
ICONS_TOP = next(zone.box[1] for zone in ZONES.zones(CANVAS_WIDTH, CANVAS_HEIGHT) if zone.name == "right_buttons")
UPPER_CENTER_X = (SAFE_LEFT + UPPER_RIGHT) / 2
CAUTION_TOP = min(zone.box[1] for zone in ZONES.caution_zones(CANVAS_WIDTH, CANVAS_HEIGHT))
CAUTION_BOTTOM = max(zone.box[3] for zone in ZONES.caution_zones(CANVAS_WIDTH, CANVAS_HEIGHT))
# Los dos rectángulos libres que forman la L: el de arriba (más ancho) y el seguro (hasta abajo)
FREE_REGIONS = ((SAFE_LEFT, SAFE_TOP, UPPER_RIGHT, ICONS_TOP), (SAFE_LEFT, SAFE_TOP, SAFE_RIGHT, SAFE_BOTTOM))
# Lo mismo para unas letras que se distinguen de Instagram: pueden subir hasta la zona de precaución, nunca más arriba
LETTERS_REGIONS = tuple((left, CAUTION_TOP, right, bottom) for left, _, right, bottom in FREE_REGIONS)


def intrusions(box):
    """Las zonas que toca una caja del cuadro: las que Instagram tapa siempre, el aire de los bordes y también la zona
    de precaución de arriba. El contenido común no va ahí: solo legibility.py sube a propósito lo de detrás que se
    distingue de la interfaz, después de acomodar todo lo demás."""
    rounded = tuple(int(round(value)) for value in box)
    return (ZONES.intrusions(rounded, CANVAS_WIDTH, CANVAS_HEIGHT)
            + ZONES.cautions(rounded, CANVAS_WIDTH, CANVAS_HEIGHT))


def resting_time(block):
    """Un momento en que ya entraron todas las palabras del bloque y todavía no se fue ni se achicó."""
    last_entrance = max(word.start for word in block.words) + block.entrance_seconds
    limit = block.end - RESTING_EPSILON_SECONDS
    if block.recede is not None:
        limit = min(limit, block.recede.time - RESTING_EPSILON_SECONDS)
    return min(last_entrance + RESTING_EPSILON_SECONDS, limit)


def block_box(block, time=None):
    """La caja de tinta del bloque (x0, y0, x1, y1) en el cuadro, sin recortar al borde, en ese momento (por defecto,
    con todas las palabras adentro). None si no pinta nada."""
    time = resting_time(block) if time is None else time
    canvas = Image.new("RGBA", (CANVAS_WIDTH + 2 * MEASURE_MARGIN_PX, CANVAS_HEIGHT + 2 * MEASURE_MARGIN_PX), (0, 0, 0, 0))
    block.translate(MEASURE_MARGIN_PX, MEASURE_MARGIN_PX)   # con el recede, así se mide bien también mientras se aleja
    try:
        block.draw(canvas, time, ALL_LAYERS)
    finally:
        block.translate(-MEASURE_MARGIN_PX, -MEASURE_MARGIN_PX)
    box = ink_box(canvas)
    if box is None:
        return None
    return tuple(value - MEASURE_MARGIN_PX for value in box)


def _move(element, delta_x, delta_y):
    """Corre un texto o un gráfico entero (con el recede, si se aleja)."""
    element.translate(delta_x, delta_y)


def graphic_box(graphic):
    """La caja de tinta de un gráfico (robotito, cronómetro…) mientras se ve quieto, sin recortar al borde: se dibuja
    en GRAPHIC_SAMPLES momentos de su layout_window() en un lienzo con margen. None si no pinta nada.

    La ventana deja afuera lo que entra a propósito desde fuera del cuadro (la manito del «Seguir» sube desde abajo):
    eso dura unas décimas y no es donde el gráfico se queda."""
    start, end = graphic.layout_window() if hasattr(graphic, "layout_window") else (graphic.start, graphic.end)
    end = min(end, start + MAX_MEASURE_SECONDS)
    canvas_size = (CANVAS_WIDTH + 2 * MEASURE_MARGIN_PX, CANVAS_HEIGHT + 2 * MEASURE_MARGIN_PX)
    graphic.translate(MEASURE_MARGIN_PX, MEASURE_MARGIN_PX)
    boxes = []
    canvas = Image.new("RGBA", canvas_size, (0, 0, 0, 0))
    try:
        for sample in range(GRAPHIC_SAMPLES):
            time = start + (end - start) * sample / GRAPHIC_SAMPLES
            wipe(canvas)
            graphic.draw(canvas, time, ALL_LAYERS)
            box = ink_box(canvas)
            if box is not None:
                boxes.append(box)
    finally:
        graphic.translate(-MEASURE_MARGIN_PX, -MEASURE_MARGIN_PX)
    if not boxes:
        return None
    return (min(box[0] for box in boxes) - MEASURE_MARGIN_PX, min(box[1] for box in boxes) - MEASURE_MARGIN_PX,
            max(box[2] for box in boxes) - MEASURE_MARGIN_PX, max(box[3] for box in boxes) - MEASURE_MARGIN_PX)


def element_box(element):
    return block_box(element) if isinstance(element, WordBlock) else graphic_box(element)


def _union(boxes):
    return (min(box[0] for box in boxes), min(box[1] for box in boxes), max(box[2] for box in boxes),
            max(box[3] for box in boxes)) if boxes else None


def graphic_parts(graphic):
    """(caja de lo que no son letras, [(caja de letras, LetterLook), …]) de un gráfico mientras se ve quieto, con las
    letras medidas aparte como las anota el render (layout_record.lettering: el «LEVEL UP!» pixel). Se dibuja en los
    mismos momentos que graphic_box. Un gráfico sin letras da (graphic_box, []); con un render en curso (hay un solo
    registrador) no se separan las letras."""
    if active_recorder() is not None:
        return graphic_box(graphic), []
    start, end = graphic.layout_window() if hasattr(graphic, "layout_window") else (graphic.start, graphic.end)
    end = min(end, start + MAX_MEASURE_SECONDS)
    canvas_size = (CANVAS_WIDTH + 2 * MEASURE_MARGIN_PX, CANVAS_HEIGHT + 2 * MEASURE_MARGIN_PX)
    graphic.translate(MEASURE_MARGIN_PX, MEASURE_MARGIN_PX)
    painted = []
    canvas = Image.new("RGBA", canvas_size, (0, 0, 0, 0))
    try:
        with LayoutRecorder(canvas_size, FRAMES_PER_SECOND) as recorder:
            for sample in range(GRAPHIC_SAMPLES):
                recorder.begin_frame(sample)
                wipe(canvas)
                with recorder.element(MEASURE_ELEMENT_ID, KIND_GRAPHIC, MEASURE_ELEMENT_ID, canvas):
                    graphic.draw(canvas, start + (end - start) * sample / GRAPHIC_SAMPLES, ALL_LAYERS)
                box = ink_box(canvas)
                if box is not None:
                    painted.append(box)
            elements = recorder.as_dict(GRAPHIC_SAMPLES)["elements"]
    finally:
        graphic.translate(-MEASURE_MARGIN_PX, -MEASURE_MARGIN_PX)

    def off_margin(box):
        return tuple(value - MEASURE_MARGIN_PX for value in box) if box is not None else None
    letters = [element for element in elements if element.get(LAYOUT_LETTERS_KEY)]
    if not letters:   # lo mismo que graphic_box, sin volver a dibujar
        return off_margin(_union(painted)), []

    def on_frame(element):
        return off_margin(_union([entry[1:] for entry in element["boxes"]]))
    rest = [element for element in elements if not element.get(LAYOUT_LETTERS_KEY)]
    return (_union([on_frame(element) for element in rest]),
            [(on_frame(element), LetterLook(element.get("accent", False), element.get("weight", "")))
             for element in letters])


def letters_stand_out(box, look):
    """¿Unas letras con esa caja y ese aspecto se distinguen de la interfaz de Instagram? (el criterio del
    verificador para la zona de precaución)"""
    return ZONES.stands_out(box[3] - box[1], look.weight, look.accent, CANVAS_HEIGHT)


def pin(block, left=None, right=None, top=None, bottom=None, center_x=None):
    """Mueve el bloque para que su tinta toque los bordes pedidos (por ejemplo left=SAFE_LEFT, bottom=SAFE_BOTTOM).
    Devuelve el mismo bloque, para escribirlo adentro de la lista del plan."""
    box = block_box(block)
    if box is None:
        return block
    x0, y0, x1, y1 = box
    delta_x = delta_y = 0.0
    if left is not None:
        delta_x = left - x0
    elif right is not None:
        delta_x = right - x1
    elif center_x is not None:
        delta_x = center_x - (x0 + x1) / 2
    if top is not None:
        delta_y = top - y0
    elif bottom is not None:
        delta_y = bottom - y1
    _move(block, round(delta_x), round(delta_y))
    return block


def _allowed_shifts(box, region):
    """Los corrimientos que dejan la caja entera adentro de la región: ((dx mín, dx máx), (dy mín, dy máx)), o None si
    la caja no entra."""
    x0, y0, x1, y1 = box
    left, top, right, bottom = region
    horizontal, vertical = (left - x0, right - x1), (top - y0, bottom - y1)
    if horizontal[0] > horizontal[1] or vertical[0] > vertical[1]:
        return None
    return horizontal, vertical


def _closest_to_zero(low, high):
    return min(max(0, low), high)


def shift_into_free(boxes, regions_per_box=None):
    """El corrimiento (dx, dy) más chico que deja todas las cajas adentro de lo libre, o None si no hay ninguno.

    Lo libre es una L (FREE_REGIONS): cada caja tiene que quedar entera en uno de sus dos rectángulos, y una caja puede
    ir a uno y otra al otro. Por cada combinación se intersecan, eje por eje, los intervalos de corrimiento que permite
    cada caja, y de lo que queda se toma lo más cerca de (0, 0). Probar solo el corrimiento mínimo de cada caja no
    alcanzaba: con la caja quieta pegada al costado y la del recede abajo, ninguno servía para las dos (Codex, PR #10).
    regions_per_box dice, caja por caja, sus rectángulos (por defecto FREE_REGIONS; LETTERS_REGIONS para unas letras
    que pueden entrar en la zona de precaución)."""
    best = None
    choices = regions_per_box or [FREE_REGIONS] * len(boxes)
    for regions in itertools.product(*choices):
        horizontal, vertical = (-math.inf, math.inf), (-math.inf, math.inf)
        for box, region in zip(boxes, regions):
            allowed = _allowed_shifts(box, region)
            if allowed is None:
                break
            horizontal = (max(horizontal[0], allowed[0][0]), min(horizontal[1], allowed[0][1]))
            vertical = (max(vertical[0], allowed[1][0]), min(vertical[1], allowed[1][1]))
        else:
            if horizontal[0] > horizontal[1] or vertical[0] > vertical[1]:
                continue
            shift = (_closest_to_zero(*horizontal), _closest_to_zero(*vertical))
            if best is None or (abs(shift[0]) + abs(shift[1]), shift) < (abs(best[0]) + abs(best[1]), best):
                best = shift
    return best


@dataclass(frozen=True)
class KeptBox:
    """Una caja que keep_inside tiene que dejar adentro de lo libre; may_use_caution, si son letras que se distinguen
    de Instagram y pueden ir en la zona de precaución de arriba."""
    box: tuple
    may_use_caution: bool = False

    def regions(self):
        return LETTERS_REGIONS if self.may_use_caution else FREE_REGIONS

    def needs_moving(self):
        if self.may_use_caution:
            return bool(ZONES.intrusions(tuple(int(round(value)) for value in self.box), CANVAS_WIDTH, CANVAS_HEIGHT))
        return bool(intrusions(self.box))


def _kept_boxes(element):
    """Las cajas del elemento que tienen que quedar adentro de lo libre: la de reposo y, si se aleja (recede), la de
    ya alejado. Antes se miraba solo la de reposo: en la v10, «¿te imaginás» quedaba adentro abajo y, ya alejado arriba
    a la izquierda, pegado al borde. Un gráfico con letras (el «LEVEL UP!») da dos: lo que no son letras y las letras,
    que pueden ir en la zona de precaución si se distinguen de Instagram (Guido: «ciertas letras que son gruesas y
    grandes, no importa si van un poco por encima del borde superior»)."""
    if not isinstance(element, WordBlock):
        rest, letters = graphic_parts(element)
        if getattr(element, "crosses_frame", False):
            box = _union([part for part in [rest] + [box for box, _ in letters] if part is not None])
            return [KeptBox((SAFE_LEFT, box[1], SAFE_LEFT + 1, box[3]))] if box else []   # cruza: solo lo alto
        kept = [KeptBox(rest)] if rest is not None else []
        return kept + [KeptBox(box, letters_stand_out(box, look)) for box, look in letters]
    box = block_box(element)
    if box is None:
        return []
    boxes = [KeptBox(box)]
    recede = getattr(element, "recede", None)
    if recede is not None:
        receded_time = min(recede.time + RECEDE_SECONDS, element.end - RESTING_EPSILON_SECONDS)
        if receded_time > recede.time:
            receded = block_box(element, receded_time)
            if receded is not None:
                boxes.append(KeptBox(receded))
    return boxes


def _fitting_shift(element):
    """(dx, dy) para que el elemento quede adentro de lo libre (en reposo y, si se aleja, ya alejado); (0, 0) si ya
    está; None si no entra."""
    kept = _kept_boxes(element)
    if not any(part.needs_moving() for part in kept):
        return 0, 0
    return shift_into_free([part.box for part in kept], [part.regions() for part in kept])


def keep_inside(blocks, report=print):
    """Moves each text and graphic that touches an Instagram zone or the edge margin as little as needed. What does
    not fit the free area (too wide or too tall), or would only fit after moving more than MAX_FIT_VERTICAL_SHIFT_PX
    vertically (a jump to another place, like the 560 px the Multitas block went up over the eyes), is left alone with
    a warning, so the plan can decide (smaller font, split phrase or remove it). A graphic crossing the frame from side
    to side (the running robot) is only fitted vertically. Pixel-art graphics snap to their pixel grid: if a move
    leaves them one pixel out, they are measured again and moved again. Returns the same list."""
    for block in blocks:
        label = block.layout_label() if callable(block.layout_label) else block.layout_label
        total_x = total_y = 0
        for attempt in range(FIT_ATTEMPTS):
            shift = _fitting_shift(block)
            if shift is None:
                box = element_box(block)
                report(f"  · aviso: «{label}» ({box[2] - box[0]}×{box[3] - box[1]} px) no entra en la zona segura "
                       f"({SAFE_RIGHT - SAFE_LEFT}×{SAFE_BOTTOM - SAFE_TOP} px): achicá la letra o partí la frase")
                break
            if shift == (0, 0):
                break
            if not attempt and abs(shift[1]) > MAX_FIT_VERTICAL_SHIFT_PX:
                box = element_box(block)
                report(f"  · aviso: «{label}» ({box[2] - box[0]}×{box[3] - box[1]} px) solo entra en la zona segura "
                       f"corriéndolo {shift[0]:+d} px a lo ancho y {shift[1]:+d} px a lo alto (más de "
                       f"{MAX_FIT_VERTICAL_SHIFT_PX} px a lo alto: iría a otro lugar de la pantalla, quizás encima de la cara) y no se "
                       "corre: achicá la letra o partí la frase")
                break
            if attempt:   # ya se corrió y la grilla de píxeles lo dejó afuera: un paso de grilla más
                shift = tuple(value + (GRID_NUDGE_PX * attempt if value > 0 else -GRID_NUDGE_PX * attempt if value < 0 else 0)
                              for value in shift)
            _move(block, *shift)
            total_x, total_y = total_x + shift[0], total_y + shift[1]
        if total_x or total_y:
            report(f"  · «{label}»: lo corro {total_x:+d} px a lo ancho y {total_y:+d} px a lo alto para que no lo tape "
                   "Instagram")
    return blocks


def scene_parts_layout(scenes, frame_count, scene_at, fps=FRAMES_PER_SECOND):
    """El layout de los gráficos de las escenas (Scene.layout_parts) en cada cuadro del reel, como lo va a anotar el
    render: en cada cuadro cuenta la escena que dibuja ese momento (scene_at(scenes, tiempo), la de render.py)."""
    boxes, parts = defaultdict(dict), {}
    for frame in range(frame_count):
        time = frame / fps
        for part in scene_at(scenes, time).layout_parts(time):
            boxes[part.id][frame] = part.box
            parts[part.id] = part
    elements = []
    for part_id, frames in sorted(boxes.items()):
        look = parts[part_id].look
        elements.append(Element(part_id, KIND_GRAPHIC, parts[part_id].label, frames,
                                accent=bool(look and look.accent), weight=look.weight if look else "",
                                letters=look is not None))
    return Layout(CANVAS_SIZE, float(fps), frame_count, tuple(elements), camera_motion=False)


def warn_about_scenes(scenes, frame_count, scene_at, report=print):
    """Antes de dibujar: avisa qué gráfico de una escena cae debajo de lo que pone Instagram, en la zona de precaución
    de arriba o pegado al borde, con el mismo chequeo y los mismos umbrales que el verificador (check_instagram_zones,
    sobre scene_parts_layout). Devuelve la lista de avisos.

    No mueve nada, a diferencia de keep_inside: las partes de una escena van juntas (los cables de la escena «sistema»
    llegan a cada objeto, y su nombre es un texto del plan que va debajo), así que se corrigen en el plan (otro centro u
    otro pixel_size) y no de a una. En TUSM1096 v1 lo hubiera dicho antes de dibujar: la diana de x 820, y 1050 caía
    debajo de la columna de íconos."""
    result = check_instagram_zones(scene_parts_layout(scenes, frame_count, scene_at))
    if result.status != WARNING:
        return []
    warnings = [f"  · aviso: {line}" + ("" if line.startswith(MORE_PROBLEMS_MARK) else SCENE_FIX_HINT)
                for line in result.detail.splitlines()]
    for warning in warnings:
        report(warning)
    return warnings


def reading_shift(box, obstacles, margin):
    """Choose one shift for the whole stack over its lifetime, without chasing the subject."""
    from thresholds import READING_BAND
    left, top, right, bottom = box
    middle = (top + bottom) / 2
    desired = round(CANVAS_HEIGHT / 2 - middle)
    candidates = {desired}
    barriers = set()
    for x0, y0, x1, y1 in obstacles:
        if x1 <= left or right <= x0:
            continue
        low = math.floor(y0 - margin - bottom)
        high = math.ceil(y1 + margin - top)
        barriers.add((low, high))
        candidates.update((low, high))
    for shift in sorted(candidates, key=lambda offset: (abs(offset - desired), -offset)):
        if (READING_BAND[0] <= (middle + shift) / CANVAS_HEIGHT <= READING_BAND[1]
                and not intrusions((left, top + shift, right, bottom + shift))
                and all(shift <= low or shift >= high for low, high in barriers)):
            return shift
    return None
