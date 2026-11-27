"""El área segura del reel: dónde puede ir un texto o un gráfico sin que lo tape Instagram (ni quede pegado al borde).

Las zonas salen de verification/instagram_zones.py (la misma fuente que usa el verificador): la barra de arriba y,
debajo, la zona de precaución («+ Reels Amigos» en el primer reel), la columna de íconos de la derecha (desde
y = 900), la parte de abajo con el usuario y la descripción, y el aire de los costados. Lo libre tiene forma de L:
arriba de la columna de íconos se puede llegar hasta el aire del borde derecho; desde ahí para abajo, solo hasta la
columna. La zona de precaución queda afuera: solo la usa legibility.py, a propósito.

Para el plan:
    SAFE_LEFT, SAFE_TOP, SAFE_RIGHT, SAFE_BOTTOM      el rectángulo seguro (safe_area())
    SAFE_CENTER_X                                    su centro (corrido a la izquierda por la columna de íconos)
    UPPER_RIGHT, ICONS_TOP                           hasta dónde se llega a la derecha arriba de los íconos
    CAUTION_TOP, CAUTION_BOTTOM                      la zona de precaución de arriba (CAUTION_TOP: lo más alto)
    pin(block, left=…, bottom=…)                     mueve un bloque de texto para que su tinta toque esos bordes
    keep_inside(blocks)                              lo que quedó en una zona se corre lo mínimo para salir; lo que
                                                     no entra (más grande que lo libre) se avisa y no se toca
    warn_about_scenes(scenes, frame_count, scene_at) avisa qué gráfico de una escena (el robotito y los objetos de la
                                                     escena «sistema», una tarjeta, el celular, la carpeta) cae en una
                                                     zona, con el mismo chequeo del verificador; lo corre el render
                                                     antes de dibujar. No mueve nada (ver la función)
"""
import itertools
import math
from collections import defaultdict

from PIL import Image

import kinetic_paths  # noqa: F401  (suma verification/: las zonas son las mismas que usa el verificador)
import instagram_zones  # noqa: E402  (después de kinetic_paths, que lo deja importable)
from constants import CANVAS_HEIGHT, CANVAS_SIZE, CANVAS_WIDTH, FRAMES_PER_SECOND, RECEDE_SECONDS
from layout_checks import Element, Layout, check_instagram_zones  # noqa: E402  (el chequeo del verificador)
from layout_record import KIND_GRAPHIC, ink_box
from results import WARNING  # noqa: E402
from text_layers import ALL_LAYERS, WordBlock

# Para medir la tinta de un bloque sin que se corte en el borde, se dibuja en un lienzo con este margen alrededor.
MEASURE_MARGIN_PX = 600
RESTING_EPSILON_SECONDS = 0.01
GRAPHIC_SAMPLES = 24
MAX_MEASURE_SECONDS = 4.0
FIT_ATTEMPTS = 4
GRID_NUDGE_PX = 8   # el píxel más grande del pixel art (cronómetro, «level up»)
SCENE_FIX_HINT = " (corregilo en el plan: las escenas no se corren solas)"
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
    try:
        for sample in range(GRAPHIC_SAMPLES):
            time = start + (end - start) * sample / GRAPHIC_SAMPLES
            canvas = Image.new("RGBA", canvas_size, (0, 0, 0, 0))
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


def shift_into_free(boxes):
    """El corrimiento (dx, dy) más chico que deja todas las cajas adentro de lo libre, o None si no hay ninguno.

    Lo libre es una L (FREE_REGIONS): cada caja tiene que quedar entera en uno de sus dos rectángulos, y una caja puede
    ir a uno y otra al otro. Por cada combinación se intersecan, eje por eje, los intervalos de corrimiento que permite
    cada caja, y de lo que queda se toma lo más cerca de (0, 0). Probar solo el corrimiento mínimo de cada caja no
    alcanzaba: con la caja quieta pegada al costado y la del recede abajo, ninguno servía para las dos (Codex, PR #10)."""
    best = None
    for regions in itertools.product(FREE_REGIONS, repeat=len(boxes)):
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


def _kept_boxes(element):
    """Las cajas del elemento que tienen que quedar adentro de lo libre: la de reposo y, si se aleja (recede), la de
    ya alejado. Antes se miraba solo la de reposo: en la v10, «¿te imaginás» quedaba adentro abajo y, ya alejado arriba
    a la izquierda, pegado al borde."""
    box = element_box(element)
    if box is None:
        return []
    if getattr(element, "crosses_frame", False):
        return [(SAFE_LEFT, box[1], SAFE_LEFT + 1, box[3])]   # cruza el cuadro: solo cuenta la franja de alto
    boxes = [box]
    recede = getattr(element, "recede", None)
    if isinstance(element, WordBlock) and recede is not None:
        receded_time = min(recede.time + RECEDE_SECONDS, element.end - RESTING_EPSILON_SECONDS)
        if receded_time > recede.time:
            receded = block_box(element, receded_time)
            if receded is not None:
                boxes.append(receded)
    return boxes


def _fitting_shift(element):
    """(dx, dy) para que el elemento quede adentro de lo libre (en reposo y, si se aleja, ya alejado); (0, 0) si ya
    está; None si no entra."""
    boxes = _kept_boxes(element)
    if not any(intrusions(box) for box in boxes):
        return 0, 0
    return shift_into_free(boxes)


def keep_inside(blocks, report=print):
    """Corre lo mínimo cada texto y cada gráfico que toque una zona de Instagram o el aire del borde. Lo que no entra
    en lo libre (más ancho o más alto) no se toca: se avisa, para elegir qué hacer (achicar la letra, partir la frase o
    sacarlo). Un gráfico que cruza el cuadro de un costado al otro (el robotito que corre) solo se acomoda a lo alto.
    Los gráficos en pixel art se acomodan a la grilla de sus píxeles: si al correrlos quedan un píxel afuera, se
    vuelven a medir y se corren otra vez. Devuelve la misma lista."""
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
    boxes, labels = defaultdict(dict), {}
    for frame in range(frame_count):
        time = frame / fps
        for part in scene_at(scenes, time).layout_parts(time):
            boxes[part.id][frame] = part.box
            labels[part.id] = part.label
    elements = tuple(Element(part_id, KIND_GRAPHIC, labels[part_id], frames) for part_id, frames in sorted(boxes.items()))
    return Layout(CANVAS_SIZE, float(fps), frame_count, elements)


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
