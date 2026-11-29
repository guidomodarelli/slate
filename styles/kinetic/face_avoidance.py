"""Los gráficos que van al costado de la cara se corren hacia afuera para no taparla, y se mueven con ella.

Pedido de Guido (27/11/2026, viendo los reels de #4): «hay ciertos pixel art que me tapan la cara. Lo pones al costado de
mi cara y podría estar más al costado y se vería bien igual, para que no me tape la cara, tanto del lado izquierdo como
del lado derecho»; mirando la hoja de cuadros con las zonas de Instagram: «tenés bastante espacio a los costados»; y
«Podés moverlo cuando se mueve mi cara». En el gancho 3 de #4, el informe pixel de (820, 640) y la lupa que lo recorre
tapaban el costado derecho de la cara cuando la cámara la pasaba a la derecha; antes de eso, con la cara a la izquierda,
el informe estaba lejos.

Qué se corre: los gráficos del plan con avoids_face (overlays.Overlay: los objetos pixel, la secuencia que cambia de
dibujo, los engranajes, el cronómetro y el robotito que saluda), y solo por los cuadros en que la escena muestra la
cara (Scene.face_box: la persona hablando o la ventana de presentación; no la escena «sistema» ni la carpeta). Lo que no
tiene avoids_face queda donde lo puso el plan: los textos, el globo de chat, el robotito profe (su puntero toca
palabras), el «level up», el que cruza corriendo y cualquier gráfico creado con avoid_face=False.

Cómo (keep_off_face; lo corre el render antes de dibujar, con el seguimiento de ojos, el encuadre de cada cuadro, la
cara de su tamaño real, face_size.py, y los cortes del video y del plan):
  1. Cada gráfico se dibuja aparte (sin tocar el reel) en los cuadros en que se ve, de a SAMPLE_STRIDE_FRAMES y uno por
     uno en su entrada (crece con un rebote), y se anota su caja de tinta como la anota el render en el layout. Los
     que se pisan en un mismo cuadro forman un grupo y se mueven juntos: la lupa sigue recorriendo el informe.
  2. En esos cuadros, la caja de la cara con un margen de FACE_MARGIN_EYE_SPANS distancias entre los ojos (las orejas
     quedan un poco afuera de la caja). Si el grupo no la toca en ningún cuadro, no se mueve.
  3. Si la toca desde arriba o desde abajo (no está al costado: el informe arriba de la cabeza), no se corre solo: se
     avisa si tapa la cara, como un gráfico de una escena (safe_layout.warn_about_scenes), y si solo roza una esquina
     de su caja (afuera del óvalo de la cara), se dice sin avisar.
  4. Si está al costado, tiene tres lugares, siempre a la misma altura: donde lo puso el plan y el borde de cada costado
     del área segura (instagram_zones.py: x 130 a la izquierda; a la derecha, x 845, o 950 si todo el grupo queda
     arriba de la columna de íconos, y 900), bien afuera de la cara como pidió Guido. Si la grilla de sus píxeles (o el
     rebote al volver a crecer después de un salto, paso 6) lo deja unos píxeles afuera del área segura, se vuelve a
     medir lo que de verdad se dibuja y se corre lo que falta: nunca sale.
  5. En cada cuadro medido, cada lugar cuesta algo: tapar el óvalo de la cara (lo que mide el verificador,
     verification/layout_checks.face_cover_share) es lo peor; después, tocar la caja de la cara, pisar un texto u
     otro gráfico que se ve al mismo tiempo y tocar el margen; no estar donde lo puso el plan, o estar del otro lado
     de la cara, cuesta casi nada (desempata). Cambiar de lugar también cuesta: poco en un corte (cambia todo el cuadro
     y el salto no se nota), más deslizándose dentro de una toma y mucho si en una toma tiene que pasar al otro lado de
     la cara. Se elige el recorrido más barato de todo su tramo (programación dinámica, _best_path). Así queda quieto
     donde puede, cambia de lugar en los cortes y cambios de ángulo, y solo se desliza si la cara se le acerca en una
     misma toma; no tiembla: volver al lugar de antes cuesta otro cambio.
  6. Cómo se mueve: si queda en un solo lugar todo su tramo, se corre una vez (translate) y queda quieto. Si cambia de
     lugar, el plan queda igual y el gráfico lleva un overlays.FaceShift: en un corte salta en el primer cuadro del
     ángulo nuevo; en una toma se desliza SLIDE_SECONDS con aceleración y frenado y llega justo cuando hace falta; y si
     en una toma tiene que pasar al otro lado de la cara, se achica, cambia de lado y vuelve a crecer (no pasa por
     encima de la cara).
  7. Después se mide el recorrido elegido. Si igual tapa el óvalo de la cara al menos lo que avisa el verificador
     (GRAPHIC_FACE_COVER_RATIO) o pisa un texto, se avisa antes de dibujar, para arreglarlo en el plan (achicarlo, que
     aparezca después o en otro lugar); si apenas roza la caja de la cara (una esquina, afuera del óvalo), se dice dónde
     quedó; si quedó libre, se dice cómo se movió.
El verificador avisa igual si un gráfico tapa la cara (verification/layout_checks.py, «Cara»).
"""
import bisect
import math
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

import kinetic_paths  # noqa: F401  (suma verification/: «tapa la cara» se mide y se avisa como en el verificador)
from constants import CANVAS_SIZE, FRAMES_PER_SECOND
from layout_checks import face_cover_share  # noqa: E402
from layout_record import KIND_GRAPHIC, LayoutRecorder, active_recorder, ink_box
from overlays import POP_SECONDS, FaceShift
from safe_layout import ICONS_TOP, SAFE_LEFT, SAFE_RIGHT, UPPER_RIGHT
from scenes import FACE_HALF_WIDTH_EYE_SPANS, FrameContext
from text_layers import ALL_LAYERS, WordBlock
from thresholds import GRAPHIC_FACE_COVER_RATIO  # noqa: E402

# Aire entre el gráfico y la caja de la cara, en distancias entre los ojos: la caja llega a 1,1 distancias del centro a
# cada lado y las orejas, a ~1,26 (medido en el gancho 3 de #4); con 0,2 quedan afuera también las orejas.
FACE_MARGIN_EYE_SPANS = 0.2
# Cada cuántos cuadros se mide un gráfico mientras se ve, y cuántos cuadros de su entrada se miden uno por uno
SAMPLE_STRIDE_FRAMES = 2
ENTRANCE_FRAMES = 8
# Cada cuántos cuadros se mira si en un lugar hay un texto u otro gráfico (los textos entran y salen en ~0,16 s)
OBSTACLE_STRIDE_FRAMES = 4
# Cuántas veces se vuelve a medir el grupo para dejarlo adentro del área segura: la grilla de sus píxeles puede no
# moverse con un corrimiento chico, pero cada intento suma y en pocos pasa a la celda siguiente.
SETTLE_ATTEMPTS = 8
# Lo que cuesta cada lugar por cada segundo que está ahí. Cada costo pesa más que todos los de abajo juntos: primero no
# tapar el óvalo de la cara (y, si no queda otra, tapar lo menos posible), después no tocar su caja, no pisar un texto
# y no tocar el margen.
OVAL_COST = 1000.0
OVAL_SHARE_COST = 10000.0      # por la parte del óvalo que tapa (de 0 a 1)
BOX_COST = 200.0               # toca la caja de la cara, en una esquina (afuera del óvalo)
OBSTACLE_COST = 50.0           # pisa un texto u otro gráfico que se ve al mismo tiempo
MARGIN_COST = 4.0              # toca el aire alrededor de la cara
AWAY_COST = 0.01               # no está donde lo puso el plan: si da igual, queda en su lugar
OTHER_SIDE_COST = 0.005        # está en el borde del otro lado de la cara: si da igual, va a su costado
# Lo que cuesta cambiar de lugar. Con MARGIN_COST, se desliza si la cara le toca el margen ~0,75 s o más en una toma.
CUT_CHANGE_COST = 0.5          # en un corte: cambia todo el cuadro y el salto no se nota
SLIDE_CHANGE_COST = 3.0        # deslizándose dentro de una toma
HOP_CHANGE_COST = 100.0        # al otro lado de la cara dentro de una toma: se achica y vuelve a crecer del otro lado
# Cuánto dura el deslizamiento dentro de una toma (con aceleración y frenado), y el salto en un corte
SLIDE_SECONDS = 0.5
JUMP_SECONDS = 1e-3
# Una muestra pesa los cuadros hasta la siguiente, como mucho estos (si el gráfico se va y vuelve)
MAX_SAMPLE_WEIGHT_FRAMES = 2 * SAMPLE_STRIDE_FRAMES
MEASURE_ID = "face-avoidance"
PLAN, LEFT, RIGHT = "plan", "left", "right"
SIDE_NAMES = {LEFT: "izquierdo", RIGHT: "derecho"}
PLACE_NAMES = {PLAN: "donde lo puso el plan", LEFT: "al costado izquierdo del área segura",
               RIGHT: "al costado derecho del área segura"}
CUT, SLIDE, HOP = "cut", "slide", "hop"
PERCENT = 100


@dataclass(frozen=True)
class Move:
    """Un cambio de lugar del recorrido: cuándo empieza (segundos), adónde va (PLAN, LEFT o RIGHT) y cómo (CUT: salta en
    un corte; SLIDE: se desliza; HOP: se achica y vuelve a crecer del otro lado de la cara)."""
    time: float
    place: str
    how: str


@dataclass
class FaceAvoidance:
    """Lo que se decidió con un grupo de gráficos que tocaba la cara.

    labels: cómo se llaman. Si quedó en un solo lugar: shift (cuánto se corrió a lo ancho, en píxeles) y side (el
    costado del área segura donde quedó, o None si no se corrió). Si se mueve con la cara: face_shift (el
    overlays.FaceShift que lleva cada gráfico del grupo) y moves (sus cambios de lugar, Move). warning: el aviso, si
    sigue tapando la cara, pisa otra cosa o no se lo pudo correr; note: lo que se dice si quedó rozando apenas la caja
    de la cara; info: lo que se dice si quedó libre."""
    labels: list
    shift: int = 0
    side: str = None
    warning: str = None
    note: str = None
    info: str = None
    face_shift: FaceShift = None
    moves: list = field(default_factory=list)

    @property
    def message(self):
        """Lo que se dice al renderizar (el aviso, la nota o cómo se movió), o None."""
        return self.warning or self.note or self.info


@dataclass
class _Group:
    """Gráficos que se pisan en algún cuadro: se mueven juntos. boxes: cuadro → caja de tinta de todos juntos."""
    members: list
    boxes: dict = field(default_factory=dict)


@dataclass
class _Place:
    """Un lugar posible para el grupo: cuánto se corre a lo ancho y sus cajas ahí ({cuadro: caja}, medidas)."""
    shift: int
    boxes: dict


def _label(graphic):
    label = getattr(graphic, "layout_label", type(graphic).__name__)
    return label() if callable(label) else label


def _visible_frames(graphic, frame_count, fps):
    """Los cuadros que se miden de un gráfico: los de su entrada uno por uno y después de a SAMPLE_STRIDE_FRAMES (en
    los mismos cuadros para todos, así se comparan), más el último en que se ve."""
    first = max(0, math.ceil(graphic.start * fps - 1e-9))
    last = min(frame_count - 1, math.ceil(graphic.end * fps - 1e-9) - 1)
    if last < first:
        return []
    frames = set(range(first, min(last, first + ENTRANCE_FRAMES - 1) + 1))
    frames |= {frame for frame in range(first, last + 1) if frame % SAMPLE_STRIDE_FRAMES == 0}
    frames.add(last)
    return sorted(frame for frame in frames if graphic.is_visible(frame / fps))


def _union(first, second):
    if first is None:
        return tuple(second)
    return (min(first[0], second[0]), min(first[1], second[1]), max(first[2], second[2]), max(first[3], second[3]))


def _moment(element, time):
    """El momento en que el render dibuja el elemento en el cuadro de time: los textos van adelantados
    (WordBlock.moment_at, como render._element_time); los gráficos, en su momento."""
    return element.moment_at(time) if isinstance(element, WordBlock) else time


def ink_boxes(element, frames, fps=FRAMES_PER_SECOND):
    """La caja de tinta de un gráfico o un texto del plan en cada cuadro en que se ve ({cuadro: (x0, y0, x1, y1)}), sin
    recortar al cuadro: la misma que anota el render en el layout (se dibuja con un registrador, en un lienzo que no se
    usa para nada más). Si ya hay un registrador activo (un render en curso), se mide la tinta del lienzo (recortada al
    cuadro)."""
    boxes = {}
    if active_recorder() is not None:
        for frame in frames:
            moment = _moment(element, frame / fps)
            if not element.is_visible(moment):
                continue
            canvas = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 0))
            element.draw(canvas, moment, ALL_LAYERS)
            box = ink_box(canvas)
            if box is not None:
                boxes[frame] = box
        return boxes
    canvas = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 0))   # lo que se pega acá no se mira: cuenta lo registrado
    with LayoutRecorder(CANVAS_SIZE, fps) as recorder:
        for frame in frames:
            moment = _moment(element, frame / fps)
            if not element.is_visible(moment):
                continue
            recorder.begin_frame(frame)
            with recorder.element(MEASURE_ID, KIND_GRAPHIC, MEASURE_ID, canvas):
                element.draw(canvas, moment, ALL_LAYERS)
        elements = recorder.as_dict(max(frames, default=0) + 1)["elements"]
    for entry in elements:   # el gráfico y, si tiene, sus letras (el «LEVEL UP!»); o cada palabra de un texto
        for frame, *box in entry["boxes"]:
            boxes[frame] = _union(boxes.get(frame), box)
    return boxes


class _Obstacles:
    """Lo que un grupo no puede pisar: los textos y los demás gráficos del plan, medidos cuando hace falta (y una sola
    vez por cuadro), y los otros grupos donde quedaron."""

    def __init__(self, elements, groups, fps):
        self.elements, self.groups, self.fps = elements, groups, fps
        self.measured = [dict() for _ in elements]

    def boxes(self, group, frames):
        """{cuadro: [cajas]} de todo lo que no es el grupo, en esos cuadros."""
        found = {frame: [] for frame in frames}
        for index, element in enumerate(self.elements):
            missing = [frame for frame in frames if frame not in self.measured[index]]
            if missing:
                measured = ink_boxes(element, missing, self.fps)
                self.measured[index].update({frame: measured.get(frame) for frame in missing})
            for frame in frames:
                if self.measured[index][frame] is not None:
                    found[frame].append(self.measured[index][frame])
        for other in self.groups:
            if other is not group:
                for frame in frames:
                    if frame in other.boxes:
                        found[frame].append(other.boxes[frame])
        return found


def _intersects(first, second):
    return first[0] < second[2] and second[0] < first[2] and first[1] < second[3] and second[1] < first[3]


def _groups(graphics, boxes_by_graphic):
    """Los gráficos que se pisan en algún cuadro van en el mismo grupo (unión de conjuntos)."""
    parent = list(range(len(graphics)))

    def root(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index
    for first in range(len(graphics)):
        for second in range(first + 1, len(graphics)):
            first_boxes, second_boxes = boxes_by_graphic[first], boxes_by_graphic[second]
            if any(frame in second_boxes and _intersects(box, second_boxes[frame])
                   for frame, box in first_boxes.items()):
                parent[root(second)] = root(first)
    groups = {}
    for index, graphic in enumerate(graphics):
        group = groups.setdefault(root(index), _Group([]))
        group.members.append(graphic)
        for frame, box in boxes_by_graphic[index].items():
            group.boxes[frame] = _union(group.boxes.get(frame), box)
    return list(groups.values())


def face_boxes(scenes, frames, eye_track, eye_span, scene_at, fps=FRAMES_PER_SECOND):
    """La caja de la cara en cada cuadro en que la escena la muestra ({cuadro: caja}), con el encuadre de ese cuadro,
    el punto de los ojos del seguimiento y la distancia entre los ojos (en píxeles del crudo)."""
    faces = {}
    for frame in frames:
        time = frame / fps
        box = scene_at(scenes, time).face_box(FrameContext(time, None, None, tuple(eye_track[frame]),
                                                           eye_span=eye_span))
        if box is not None:
            faces[frame] = box
    return faces


def plan_cut_times(plan):
    """Los momentos del plan en que cambia todo el cuadro: los cambios de ángulo (del encuadre del plan y de cada
    escena con su propio encuadre) y el comienzo de cada escena. Ahí un gráfico puede saltar de lugar sin que se note."""
    times = set(plan.framing_timeline.cut_times()) if plan.framing_timeline is not None else set()
    for scene in plan.scenes:
        times.add(scene.start)
        timeline = getattr(scene, "timeline", None)
        if timeline is not None:
            times.update(timeline.cut_times())
    return sorted(times)


def _cut_frames(cut_times, fps):
    """El primer cuadro de cada toma nueva: el de cada corte (el encuadre cambia desde el cuadro con tiempo ≥ el corte)."""
    return sorted({max(0, math.ceil(time * fps - 1e-9)) for time in cut_times})


def _margin(face):
    """El aire alrededor de la caja de la cara, en píxeles del cuadro (FACE_MARGIN_EYE_SPANS distancias entre ojos)."""
    eye_span_on_frame = (face[2] - face[0]) / (2 * FACE_HALF_WIDTH_EYE_SPANS)
    return FACE_MARGIN_EYE_SPANS * eye_span_on_frame


def _grown(box, margin):
    return (box[0] - margin, box[1] - margin, box[2] + margin, box[3] + margin)


def _shifted(box, shift):
    return (box[0] + shift, box[1], box[2] + shift, box[3])


def _touching(boxes, faces, shift, with_margin):
    """Los cuadros en que el grupo corrido shift toca la caja de la cara (con el margen, o sin él)."""
    return [frame for frame, box in boxes.items() if frame in faces
            and _intersects(_shifted(box, shift), _grown(faces[frame], _margin(faces[frame]) if with_margin else 0))]


def _is_beside(boxes, faces, frames):
    """¿El grupo está al costado de la cara (su centro a la altura de la cara, con el margen) en la mayoría de esos
    cuadros? Si no, está arriba o abajo."""
    beside = 0
    for frame in frames:
        box, face = boxes[frame], faces[frame]
        margin = _margin(face)
        if face[1] - margin <= (box[1] + box[3]) / 2 <= face[3] + margin:
            beside += 1
    return 2 * beside >= len(frames)


def _center_x(box):
    return (box[0] + box[2]) / 2


def _right_edge(boxes):
    """El borde derecho del área segura para el grupo: arriba de la columna de íconos se llega más lejos."""
    return UPPER_RIGHT if max(box[3] for box in boxes.values()) <= ICONS_TOP else SAFE_RIGHT


def _edge_shift(boxes, side):
    """Cuánto correr el grupo a lo ancho para que toque el borde del área segura de ese lado."""
    if side == LEFT:
        return int(math.ceil(SAFE_LEFT - min(box[0] for box in boxes.values())))
    return int(math.floor(_right_edge(boxes) - max(box[2] for box in boxes.values())))


def _span(frames, fps):
    return f"entre {frames[0] / fps:.2f} y {(frames[-1] + 1) / fps:.2f} s"


def _names(group):
    return " y ".join(f"«{_label(member)}»" for member in group.members)


def _plural(group, singular, plural):
    """La palabra que va con el grupo: en singular si es un gráfico solo, en plural si son varios."""
    return plural if len(group.members) > 1 else singular


def _move(group, shift):
    for member in group.members:
        member.translate(shift, 0)


def _measured(members, frames, fps):
    """Las cajas de tinta de todos juntos en esos cuadros ({cuadro: caja})."""
    boxes = {}
    for member in members:
        for frame, box in ink_boxes(member, frames, fps).items():
            boxes[frame] = _union(boxes.get(frame), box)
    return boxes


def _overflow_nudge(boxes):
    """Cuánto falta correr unas cajas para que queden adentro del área segura a lo ancho (0 si ya están)."""
    overflow_left = SAFE_LEFT - min(box[0] for box in boxes.values())
    overflow_right = max(box[2] for box in boxes.values()) - _right_edge(boxes)
    if overflow_left > 0:
        return int(math.ceil(overflow_left))
    if overflow_right > 0:
        return -int(math.ceil(overflow_right))
    return 0


def _edge_place(group, side, fps, frames=None):
    """El lugar del grupo en el borde del área segura de ese costado, con sus cajas medidas ahí en todos los cuadros.
    frames son los cuadros en que va a estar ahí (por defecto, todos): el borde se mide con ellos, así un grupo que
    llega a un costado después de entrar no queda separado del borde por el rebote de su entrada. Si la grilla de sus
    píxeles lo deja unos píxeles afuera, se corre lo que falta y se vuelve a medir, hasta que queda adentro (un
    corrimiento chico puede no mover la grilla; el siguiente suma). Deja el grupo donde estaba."""
    measured_frames = sorted(group.boxes)
    bounds = frames or measured_frames
    shift = _edge_shift({frame: group.boxes[frame] for frame in bounds}, side)
    moved, boxes = 0, group.boxes
    try:
        for _ in range(SETTLE_ATTEMPTS):
            _move(group, shift - moved)
            moved = shift
            boxes = _measured(group.members, measured_frames, fps)
            there = {frame: boxes[frame] for frame in bounds if frame in boxes}
            nudge = _overflow_nudge(there) if there else 0
            if not nudge:
                break
            shift += nudge
    finally:
        _move(group, -moved)
    return _Place(moved, boxes)


def _places(group, fps):
    """Los lugares posibles del grupo: donde lo puso el plan y el borde de cada costado del área segura (si el plan ya
    lo puso en un borde, ese costado es el mismo lugar que el del plan)."""
    places = {PLAN: _Place(0, dict(group.boxes))}
    for side in (LEFT, RIGHT):
        if _edge_shift(group.boxes, side):
            places[side] = _edge_place(group, side, fps)
    return places


def _box_at(place, base, frame):
    return place.boxes.get(frame) or _shifted(base, place.shift)


def _face_cost(box, face):
    """Lo que cuesta, por segundo, una caja con esa cara (ver los costos arriba)."""
    share = face_cover_share(box, face)
    if share > 0:
        return OVAL_COST + OVAL_SHARE_COST * share
    if _intersects(box, face):
        return BOX_COST
    if _intersects(box, _grown(face, _margin(face))):
        return MARGIN_COST
    return 0.0


class _ObstaclesAt:
    """Lo que hay que no se puede pisar en cada cuadro medido: los cuadros que no se miraron (van de a
    OBSTACLE_STRIDE_FRAMES) usan lo del último que se miró antes."""

    def __init__(self, obstacles):
        self.obstacles = obstacles
        self.frames = sorted(obstacles)

    def at(self, frame):
        index = bisect.bisect_right(self.frames, frame) - 1
        return self.obstacles[self.frames[index]] if index >= 0 else []


def _frame_rates(group, frames, places, faces, obstacles):
    """{lugar: [costo por segundo en cada cuadro de frames]} (ver los costos arriba)."""
    rates = {key: [] for key in places}
    for frame in frames:
        base, face, others = group.boxes[frame], faces.get(frame), obstacles.at(frame)
        own_side = None if face is None else (RIGHT if _center_x(base) >= _center_x(face) else LEFT)
        for key, place in places.items():
            box = _box_at(place, base, frame)
            rate = _face_cost(box, face) if face is not None else 0.0
            if any(_intersects(box, other) for other in others):
                rate += OBSTACLE_COST
            if key != PLAN:
                rate += AWAY_COST + (OTHER_SIDE_COST if own_side is not None and key != own_side else 0.0)
            rates[key].append(rate)
    return rates


def _sample_weights(frames, fps):
    """Cuánto pesa cada cuadro medido, en segundos: los cuadros hasta el siguiente (como mucho
    MAX_SAMPLE_WEIGHT_FRAMES, si el gráfico se va y vuelve)."""
    gaps = [later - frame for frame, later in zip(frames, frames[1:])] + [1]
    return [min(gap, MAX_SAMPLE_WEIGHT_FRAMES) / fps for gap in gaps]


def _is_free(rate):
    """¿Un lugar con ese costo por segundo está libre? (no toca la caja de la cara ni pisa nada: a lo sumo le toca el
    margen o no está donde lo puso el plan)."""
    return rate < OBSTACLE_COST


def _cut_between(cut_frames, previous, frame):
    """El último corte después de previous y hasta frame (el primer cuadro de la toma nueva), o None."""
    index = bisect.bisect_right(cut_frames, frame) - 1
    return cut_frames[index] if index >= 0 and cut_frames[index] > previous else None


def _change_kind(group, places, faces, cut_frames, previous, frame, before, after):
    """Cómo pasa el grupo de un lugar a otro entre dos cuadros medidos: CUT si hay un corte en el medio, HOP si en la
    misma toma tendría que cruzar la cara (la cara queda entre los dos lugares) y SLIDE si no."""
    if _cut_between(cut_frames, previous, frame) is not None:
        return CUT
    for moment in (previous, frame):
        face = faces.get(moment)
        if face is None:
            continue
        base = group.boxes[moment]
        centers = sorted((_center_x(_box_at(places[before], base, moment)), _center_x(_box_at(places[after], base, moment))))
        if centers[0] < _center_x(face) < centers[1]:
            return HOP
    return SLIDE


CHANGE_COSTS = {CUT: CUT_CHANGE_COST, SLIDE: SLIDE_CHANGE_COST, HOP: HOP_CHANGE_COST}


def _best_path(group, frames, places, faces, rates, cut_frames, fps):
    """El lugar del grupo en cada cuadro de frames ([PLAN, PLAN, LEFT, …]) con el que el recorrido cuesta menos: lo
    que cuesta cada lugar en cada cuadro (rates, por lo que pesa cada muestra) más lo que cuesta cada cambio
    (programación dinámica). A igual costo queda donde estaba, así cada cambio cae en el primer cuadro en que el lugar
    nuevo le conviene (en general, cuando se libera)."""
    weights = _sample_weights(frames, fps)
    costs = {key: [rate * weight for rate, weight in zip(rates[key], weights)] for key in rates}
    keys = list(places)
    totals = {key: costs[key][0] for key in keys}
    choices = []
    for index in range(1, len(frames)):
        previous, frame = frames[index - 1], frames[index]
        chosen, new_totals = {}, {}
        for key in keys:
            def arriving(before):
                if before == key:
                    return totals[before], 0
                kind = _change_kind(group, places, faces, cut_frames, previous, frame, before, key)
                return totals[before] + CHANGE_COSTS[kind], 1
            best = min(keys, key=arriving)
            chosen[key] = best
            new_totals[key] = arriving(best)[0] + costs[key][index]
        choices.append(chosen)
        totals = new_totals
    path = [min(keys, key=lambda key: totals[key])]
    for chosen in reversed(choices):
        path.append(chosen[path[-1]])
    return path[::-1]


def _slide_end(frames, path, rates, index, fps):
    """Hasta cuándo puede durar el deslizamiento que empieza en frames[index]: SLIDE_SECONDS, sin pasar el último cuadro
    en que el lugar de antes sigue libre (mientras se desliza todavía está cerca de ahí) ni el próximo cambio, y al
    menos un cuadro."""
    before, begin = path[index - 1], frames[index] / fps
    end = begin + SLIDE_SECONDS
    for later in range(index, len(frames)):
        if path[later] != path[index] or not _is_free(rates[before][later]):
            end = min(end, frames[max(index, later - 1)] / fps)
            break
    return max(end, begin + 1 / fps)


def _trajectory(group, frames, path, places, faces, rates, cut_frames, fps):
    """El FaceShift del recorrido elegido y sus cambios de lugar (Move). Cada cambio empieza en el cuadro en que el
    lugar nuevo conviene (_best_path). En un corte salta en el primer cuadro de la toma nueva; en una toma se desliza
    (_slide_end); para cruzar la cara en una toma, se achica, cambia de lado y vuelve a crecer."""
    points, hops, moves = [(frames[0] / fps, places[path[0]].shift)], [], []
    for index in range(1, len(frames)):
        before, after = path[index - 1], path[index]
        if before == after:
            continue
        previous, frame = frames[index - 1], frames[index]
        start_shift, end_shift = places[before].shift, places[after].shift
        kind = _change_kind(group, places, faces, cut_frames, previous, frame, before, after)
        if kind == SLIDE:
            begin = frame / fps
            points += [(begin, start_shift), (_slide_end(frames, path, rates, index, fps), end_shift)]
            moves.append(Move(begin, after, SLIDE))
            continue
        moment = (_cut_between(cut_frames, previous, frame) if kind == CUT else frame) / fps
        points += [(moment - JUMP_SECONDS, start_shift), (moment, end_shift)]
        if kind == HOP:
            hops.append(moment)
        moves.append(Move(moment, after, kind))
    return FaceShift(tuple(points), tuple(hops)), moves


def _place_of(frames, path, frame):
    """El lugar del recorrido en un cuadro cualquiera: el del último cuadro medido hasta ese."""
    return path[max(0, bisect.bisect_right(frames, frame) - 1)]


def _settled_trajectory(group, frames, path, places, faces, rates, cut_frames, fps):
    """El recorrido (FaceShift y sus Move) con el grupo adentro del área segura en lo que de verdad se dibuja. Se le
    pone el recorrido a cada gráfico del grupo y se mide el grupo así, también en cada cuadro en que vuelve a crecer
    después de un salto al otro lado de la cara (el rebote lo agranda una celda: un objeto de 7 px se dibuja de 8 y
    salía 10 px del área segura). Si en algún lugar se sale, ese lugar se corre lo que falta y se arma de nuevo. Deja
    el recorrido puesto y las cajas medidas en group.boxes."""
    last = max(frames)
    for _ in range(SETTLE_ATTEMPTS):
        face_shift, moves = _trajectory(group, frames, path, places, faces, rates, cut_frames, fps)
        for member in group.members:
            member.face_shift = face_shift
        regrowing = {frame for hop in face_shift.hops
                     for frame in range(math.ceil(hop * fps - 1e-9), math.ceil((hop + POP_SECONDS) * fps) + 1)}
        measured_frames = sorted(set(frames) | {frame for frame in regrowing if frame <= last})
        boxes = _measured(group.members, measured_frames, fps)
        nudged = False
        for key in set(path):
            there = {frame: box for frame, box in boxes.items() if _place_of(frames, path, frame) == key}
            nudge = _overflow_nudge(there) if there else 0
            if nudge:
                place = places[key]
                places[key] = _Place(place.shift + nudge, {frame: _shifted(box, nudge) for frame, box in place.boxes.items()})
                nudged = True
        if not nudged:
            break
    group.boxes = boxes
    return face_shift, moves


def _describe_moves(group, path, moves):
    """Cómo se mueve el grupo, en palabras: dónde arranca y cada cambio de lugar."""
    them = _plural(group, "lo", "los")
    parts = [] if path[0] == PLAN else [f"{_plural(group, 'arranca', 'arrancan')} {PLACE_NAMES[path[0]]}"]
    verbs = {CUT: _plural(group, "salta", "saltan") + " en el corte",
             SLIDE: _plural(group, "se desliza", "se deslizan"),
             HOP: _plural(group, "se achica y vuelve a crecer", "se achican y vuelven a crecer")}
    for move in moves:
        place = PLACE_NAMES[move.place].replace("lo puso", f"{them} puso")
        parts.append(f"a los {move.time:.2f} s {verbs[move.how]} {place}")
    return "; ".join(parts)


def _outcome(boxes, faces, obstacles):
    """Cómo quedó un grupo con esas cajas: (lo más que tapa el óvalo de la cara, los cuadros en que lo tapa al menos
    GRAPHIC_FACE_COVER_RATIO, los cuadros en que toca la caja de la cara y si pisa un texto u otro gráfico)."""
    shares = {frame: face_cover_share(box, faces[frame]) for frame, box in boxes.items() if frame in faces}
    covering = sorted(frame for frame, share in shares.items() if share >= GRAPHIC_FACE_COVER_RATIO)
    grazing = sorted(frame for frame, box in boxes.items() if frame in faces and _intersects(box, faces[frame]))
    hits = any(_intersects(boxes[frame], other) for frame, others in obstacles.items() if frame in boxes
               for other in others)
    return max(shares.values(), default=0.0), covering, grazing, hits


def _not_beside(group, faces, fps):
    """Lo que se dice de un grupo que toca la cara desde arriba o desde abajo (no se corre solo): un aviso si tapa el
    óvalo de la cara al menos GRAPHIC_FACE_COVER_RATIO (lo que avisa el verificador), una nota si solo roza la caja
    (una esquina) o None si solo le toca el margen."""
    _, covering, grazing, _ = _outcome(group.boxes, faces, {})
    if not grazing:
        return None
    frames = covering or grazing
    above = np.median([_center_y(group.boxes[frame]) < _center_y(faces[frame]) for frame in frames]) >= 0.5
    where = "arriba" if above else "abajo"
    decision = FaceAvoidance([_label(member) for member in group.members])
    names, them = _names(group), _plural(group, "lo", "los")
    if not covering:
        decision.note = (f"  · {names}: {_plural(group, 'roza', 'rozan')} apenas la caja de la cara desde {where} "
                         f"{_span(grazing, fps)} (una esquina, afuera de la cara); {them} dejo donde "
                         f"{_plural(group, 'está', 'están')}")
        return decision
    share = max(face_cover_share(group.boxes[frame], faces[frame]) for frame in covering)
    decision.warning = (
        f"  · aviso: {names} {_plural(group, 'tapa', 'tapan')} la cara desde {where} (hasta el {share * PERCENT:.0f} % "
        f"de la cara, {_span(covering, fps)}): no {them} corro solo porque no {_plural(group, 'está', 'están')} al "
        f"costado; {_plural(group, 'movelo', 'movelos')} en el plan")
    return decision


def _center_y(box):
    return (box[1] + box[3]) / 2


def _decide(group, faces, obstacles, cut_frames, fps):
    """Qué hacer con un grupo que toca la cara (con el margen): FaceAvoidance con su lugar o su recorrido y lo que se
    dice, o None si no hace falta moverlo. obstacles ({cuadro: [cajas]}) es lo que el grupo no puede pisar. Si queda en
    un lugar, lo corre ahí; si se mueve con la cara, les pone el FaceShift a sus gráficos."""
    touching = _touching(group.boxes, faces, 0, with_margin=True)
    if not _is_beside(group.boxes, faces, touching):
        return _not_beside(group, faces, fps)
    places = _places(group, fps)
    frames = sorted(group.boxes)
    rates = _frame_rates(group, frames, places, faces, _ObstaclesAt(obstacles))
    path = _best_path(group, frames, places, faces, rates, cut_frames, fps)
    decision = FaceAvoidance([_label(member) for member in group.members])
    if len(set(path)) == 1:
        place = path[0]
        if place != PLAN:
            _move(group, places[place].shift)
            group.boxes = places[place].boxes
            decision.shift, decision.side = places[place].shift, place
    else:
        for side in set(path) - {PLAN}:   # cada borde, medido con los cuadros en que el grupo está ahí
            places[side] = _edge_place(group, side, fps, [frame for frame, place in zip(frames, path) if place == side])
        decision.face_shift, decision.moves = _settled_trajectory(group, frames, path, places, faces, rates,
                                                                  cut_frames, fps)
    return _with_message(decision, group, path, faces, obstacles, fps)


def _with_message(decision, group, path, faces, obstacles, fps):
    """Le pone a la decisión lo que se dice al renderizar, según cómo quedó el grupo (ver el paso 7 del módulo), o
    devuelve None si se quedó donde lo puso el plan sin tocar la caja de la cara (solo le rozaba el margen y en ningún
    otro lugar quedaba mejor)."""
    share, covering, grazing, hits = _outcome(group.boxes, faces, obstacles)
    names, them = _names(group), _plural(group, "lo", "los")
    moved = decision.side is not None or decision.face_shift is not None
    if decision.face_shift is not None:
        done = f"{them} muevo con tu cara ({_describe_moves(group, path, decision.moves)})"
    elif moved:
        done = f"{them} corro {decision.shift:+d} px a lo ancho, al costado {SIDE_NAMES[decision.side]} del área segura"
    else:
        done = f"{them} dejo donde {_plural(group, 'está', 'están')}"
    hits = hits and moved   # si se quedó en su lugar, lo que pisa lo eligió el plan
    if covering:
        decision.warning = (
            f"  · aviso: {names} no {_plural(group, 'entra', 'entran')} a ningún costado de la cara sin taparla: {done}, "
            f"y igual {_plural(group, 'tapa', 'tapan')} hasta el {share * PERCENT:.0f} % de la cara "
            f"{_span(covering, fps)}. {_plural(group, 'Achicalo', 'Achicalos')} (pixel_size), "
            f"{_plural(group, 'hacelo', 'hacelos')} aparecer más tarde o {_plural(group, 'ponelo', 'ponelos')} en otro "
            "lugar en el plan")
    elif hits:
        decision.warning = (
            f"  · aviso: {names} {_plural(group, 'tapaba', 'tapaban')} la cara: {done}, donde no la "
            f"{_plural(group, 'tapa', 'tapan')} pero {_plural(group, 'pisa', 'pisan')} un texto u otro gráfico. Mirá los "
            f"cuadros y, si molesta, {_plural(group, 'movelo', 'movelos')} en el plan")
    elif grazing:
        decision.note = (f"  · {names}: {done}; {_plural(group, 'roza', 'rozan')} apenas la caja de la cara "
                         f"{_span(grazing, fps)} (una esquina, afuera de la cara)")
    elif moved:
        decision.info = f"  · {names}: {done}, para que no te {_plural(group, 'tape', 'tapen')} la cara"
    else:
        return None
    return decision


def keep_off_face(plan, frame_count, eye_track, eye_span, scene_at, report=print, fps=FRAMES_PER_SECOND,
                  video_cut_times=()):
    """Corre hacia el costado del área segura los gráficos del plan que van al costado de la cara y la tapan, y los
    mueve con ella si hace falta (ver el docstring del módulo). eye_track: el punto de los ojos de cada cuadro (píxeles
    del crudo); eye_span: la distancia entre los ojos en el crudo (face_size.py); scene_at(escenas, tiempo): la escena
    de ese momento (la de render.py); video_cut_times: los cortes del video de entrada (ahí la cara salta aunque el plan
    no cambie de ángulo), que se suman a los del plan (plan_cut_times). Avisa con report lo que hizo y lo que no pudo.
    Devuelve la lista de FaceAvoidance."""
    graphics = [block for block in plan.text_blocks if getattr(block, "avoids_face", False)]
    if not graphics:
        return []
    cut_frames = _cut_frames(set(plan_cut_times(plan)) | set(video_cut_times), fps)
    boxes_by_graphic = [ink_boxes(graphic, _visible_frames(graphic, frame_count, fps), fps) for graphic in graphics]
    groups = _groups(graphics, boxes_by_graphic)
    obstacles = _Obstacles([block for block in plan.text_blocks if not getattr(block, "avoids_face", False)
                            and not getattr(block, "crosses_frame", False)], groups, fps)
    decisions = []
    for group in groups:
        if not group.boxes:
            continue
        frames = sorted(group.boxes)
        faces = face_boxes(plan.scenes, frames, eye_track, eye_span, scene_at, fps)
        if not _touching(group.boxes, faces, 0, with_margin=True):
            continue
        checked = sorted({frame for frame in frames if frame % OBSTACLE_STRIDE_FRAMES == 0} | {frames[0], frames[-1]})
        decision = _decide(group, faces, obstacles.boxes(group, checked), cut_frames, fps)
        if decision is None:
            continue
        report(decision.message)
        decisions.append(decision)
    return decisions
