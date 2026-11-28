"""Los gráficos que van al costado de la cara se corren hacia afuera para no taparla.

Pedido de Guido (27/11/2026, viendo los reels de #4): «hay ciertos pixel art que me tapan la cara. Lo pones al costado de
mi cara y podría estar más al costado y se vería bien igual, para que no me tape la cara, tanto del lado izquierdo como
del lado derecho»; y, mirando la hoja de cuadros con las zonas de Instagram: «tenés bastante espacio a los costados».
En el gancho 3 de #4, el informe pixel de (820, 640) y la lupa que lo recorre tapaban el costado derecho de la cara.

Qué se corre: los gráficos del plan con avoids_face (overlays.Overlay: los objetos pixel, la secuencia que cambia de
dibujo, los engranajes, el cronómetro y el robotito que saluda), y solo por los cuadros en que la escena muestra la
cara (Scene.face_box: la persona hablando o la ventana de presentación; no la escena «sistema» ni la carpeta). Lo que no
tiene avoids_face queda donde lo puso el plan: los textos, el globo de chat, el robotito profe (su puntero toca
palabras), el «level up», el que cruza corriendo y cualquier gráfico creado con avoid_face=False.

Cómo (keep_off_face; lo corre el render antes de dibujar, con el seguimiento de ojos, el encuadre de cada cuadro y la
cara de su tamaño real, face_size.py):
  1. Cada gráfico se dibuja aparte (sin tocar el reel) en los cuadros en que se ve, de a SAMPLE_STRIDE_FRAMES y uno por
     uno en su entrada (crece con un rebote), y se anota su caja de tinta como la anota el render en el layout. Los
     que se pisan en un mismo cuadro forman un grupo y se corren juntos: la lupa sigue recorriendo el informe.
  2. En esos cuadros, la caja de la cara con un margen de FACE_MARGIN_EYE_SPANS distancias entre los ojos (las orejas
     quedan un poco afuera de la caja). Si el grupo no la toca en ningún cuadro, no se mueve.
  3. Si la toca y está al costado (a la altura de la cara), se corre a lo ancho hasta el borde del área segura de su
     lado (instagram_zones.py): x 130 a la izquierda; a la derecha, x 845, o 950 si todo el grupo queda arriba de la
     columna de íconos (y 900). Se corre una sola vez para todo el tiempo que se ve, así que no tiembla, y queda libre
     de la cara en todos esos cuadros aunque la cámara cambie de ángulo. Tampoco puede quedar encima de un texto ni de
     otro gráfico que se ve al mismo tiempo. Si en su costado sigue tocando la cara con el margen (o pisa algo), prueba
     el otro; si tampoco, los dos sin el margen (sin tocar la caja de la cara). Si así ya no tocaba la caja antes de
     correrlo, queda donde estaba.
  4. Si en ningún costado queda libre (la cara se mueve de un lado al otro mientras se ve), queda donde menos tapa la
     cara y se avisa antes de dibujar, para arreglarlo en el plan (achicarlo, que aparezca después o en otro lugar).
  5. Si la toca desde arriba o desde abajo (no está al costado: el informe arriba de la cabeza), no se corre solo: se
     avisa, como un gráfico de una escena (safe_layout.warn_about_scenes).
El grupo nunca sale del área segura: si la grilla de sus píxeles lo deja unos píxeles afuera, se vuelve a medir y se
corre lo que falta. Cada corrimiento se dice al renderizar. El verificador avisa igual si un gráfico tapa la cara
(verification/layout_checks.py, «Cara»).
"""
import math
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from constants import CANVAS_SIZE, FRAMES_PER_SECOND
from layout_record import KIND_GRAPHIC, LayoutRecorder, active_recorder, ink_box
from safe_layout import ICONS_TOP, SAFE_LEFT, SAFE_RIGHT, UPPER_RIGHT
from scenes import FACE_HALF_WIDTH_EYE_SPANS, FrameContext
from text_layers import ALL_LAYERS, WordBlock

# Aire entre el gráfico y la caja de la cara, en distancias entre los ojos: la caja llega a 1,1 distancias del centro a
# cada lado y las orejas, a ~1,26 (medido en el gancho 3 de #4); con 0,2 quedan afuera también las orejas.
FACE_MARGIN_EYE_SPANS = 0.2
# Cada cuántos cuadros se mide un gráfico mientras se ve, y cuántos cuadros de su entrada se miden uno por uno
SAMPLE_STRIDE_FRAMES = 2
ENTRANCE_FRAMES = 8
# Cada cuántos cuadros se mira si en el lugar nuevo hay un texto u otro gráfico (los textos entran y salen en ~0,16 s)
OBSTACLE_STRIDE_FRAMES = 4
# Cuántas veces se vuelve a medir el grupo para dejarlo adentro del área segura: la grilla de sus píxeles puede no
# moverse con un corrimiento chico, pero cada intento suma y en pocos pasa a la celda siguiente.
SETTLE_ATTEMPTS = 8
MEASURE_ID = "face-avoidance"
LEFT, RIGHT = "left", "right"
SIDE_NAMES = {LEFT: "izquierdo", RIGHT: "derecho"}
PERCENT = 100


@dataclass
class FaceAvoidance:
    """Lo que se decidió con un grupo de gráficos que tocaba la cara: labels (cómo se llaman), shift (cuánto se corrió
    a lo ancho, en píxeles), side (el costado del área segura donde quedó, o None si no se corrió) y warning (el aviso,
    si sigue tapando la cara o no se lo pudo correr)."""
    labels: list
    shift: int = 0
    side: str = None
    warning: str = None


@dataclass
class _Group:
    """Gráficos que se pisan en algún cuadro: se corren juntos. boxes: cuadro → caja de tinta de todos juntos."""
    members: list
    boxes: dict = field(default_factory=dict)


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
    """Lo que un grupo corrido no puede pisar: los textos y los demás gráficos del plan, medidos cuando hace falta (y
    una sola vez por cuadro), y los otros grupos donde quedaron."""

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


def _margin(face):
    """El aire alrededor de la caja de la cara, en píxeles del cuadro (FACE_MARGIN_EYE_SPANS distancias entre ojos)."""
    eye_span_on_frame = (face[2] - face[0]) / (2 * FACE_HALF_WIDTH_EYE_SPANS)
    return FACE_MARGIN_EYE_SPANS * eye_span_on_frame


def _grown(box, margin):
    return (box[0] - margin, box[1] - margin, box[2] + margin, box[3] + margin)


def _shifted(box, shift):
    return (box[0] + shift, box[1], box[2] + shift, box[3])


def _overlap_area(first, second):
    width = min(first[2], second[2]) - max(first[0], second[0])
    height = min(first[3], second[3]) - max(first[1], second[1])
    return max(0, width) * max(0, height)


def _touching(boxes, faces, shift, with_margin):
    """Los cuadros en que el grupo corrido shift toca la caja de la cara (con el margen, o sin él)."""
    return [frame for frame, box in boxes.items() if frame in faces
            and _intersects(_shifted(box, shift), _grown(faces[frame], _margin(faces[frame]) if with_margin else 0))]


def _worst_cover(boxes, faces, shift):
    """La parte más grande de la caja de la cara que tapa el grupo corrido shift en algún cuadro, y en qué cuadros la
    tapa: (fracción, [cuadros])."""
    covered = {frame: _overlap_area(_shifted(box, shift), faces[frame]) / max(1.0, _overlap_area(faces[frame], faces[frame]))
               for frame, box in boxes.items() if frame in faces}
    covering = sorted(frame for frame, share in covered.items() if share > 0)
    return max(covered.values(), default=0.0), covering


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


def _side(boxes, faces, frames):
    """De qué lado de la cara está el grupo (LEFT o RIGHT): el de la mediana de su centro contra el de la cara; si
    está justo en el medio, el lado con más lugar hasta el borde del área segura."""
    offsets = [(boxes[frame][0] + boxes[frame][2]) / 2 - (faces[frame][0] + faces[frame][2]) / 2 for frame in frames]
    offset = float(np.median(offsets))
    if offset > 0:
        return RIGHT
    if offset < 0:
        return LEFT
    room_left = min(faces[frame][0] for frame in frames) - SAFE_LEFT
    room_right = UPPER_RIGHT - max(faces[frame][2] for frame in frames)
    return RIGHT if room_right > room_left else LEFT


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


def _measure(group, fps):
    """Vuelve a medir el grupo en los mismos cuadros (después de correrlo)."""
    frames = sorted(group.boxes)
    boxes = {}
    for member in group.members:
        for frame, box in ink_boxes(member, frames, fps).items():
            boxes[frame] = _union(boxes.get(frame), box)
    group.boxes = boxes


def _settle_inside(group, fps):
    """Si la grilla de píxeles dejó el grupo unos píxeles afuera del área segura, lo corre lo que falta y lo vuelve a
    medir, hasta que queda adentro (un corrimiento chico puede no mover la grilla; el siguiente suma). Devuelve cuánto
    lo corrió."""
    total = 0
    for _ in range(SETTLE_ATTEMPTS):
        _measure(group, fps)
        if not group.boxes:
            break
        overflow_left = SAFE_LEFT - min(box[0] for box in group.boxes.values())
        overflow_right = max(box[2] for box in group.boxes.values()) - _right_edge(group.boxes)
        if overflow_left > 0:
            nudge = int(math.ceil(overflow_left))
        elif overflow_right > 0:
            nudge = -int(math.ceil(overflow_right))
        else:
            break
        _move(group, nudge)
        total += nudge
    return total


def _hits(boxes, shift, obstacles):
    """¿El grupo corrido shift pisa algo de obstacles ({cuadro: [cajas]}) en esos mismos cuadros?"""
    return any(_intersects(_shifted(boxes[frame], shift), other)
               for frame, others in obstacles.items() if frame in boxes for other in others)


def _decide(group, faces, obstacles, fps):
    """Qué hacer con un grupo que toca la cara (con el margen): FaceAvoidance con el corrimiento y el costado, o con un
    aviso. obstacles ({cuadro: [cajas]}) es lo que el grupo no puede pisar en su lugar nuevo. No mueve nada."""
    names = _names(group)
    touching = _touching(group.boxes, faces, 0, with_margin=True)
    if not _is_beside(group.boxes, faces, touching):
        share, covering = _worst_cover(group.boxes, faces, 0)
        if not covering:
            return None
        above = np.median([(group.boxes[frame][1] + group.boxes[frame][3]) / 2 < (faces[frame][1] + faces[frame][3]) / 2
                           for frame in covering]) >= 0.5
        return FaceAvoidance([_label(member) for member in group.members], warning=(
            f"  · aviso: {names} {_plural(group, 'tapa', 'tapan')} la cara desde {'arriba' if above else 'abajo'} "
            f"(hasta el {share * PERCENT:.0f} % de la cara, {_span(covering, fps)}): no "
            f"{_plural(group, 'lo', 'los')} corro solo porque no {_plural(group, 'está', 'están')} al costado; "
            f"{_plural(group, 'movelo', 'movelos')} en el plan"))
    side = _side(group.boxes, faces, touching)
    other = RIGHT if side == LEFT else LEFT
    shifts = {candidate: _edge_shift(group.boxes, candidate) for candidate in (side, other)}

    def free(candidate, with_margin):
        shift = shifts[candidate]
        return (not _touching(group.boxes, faces, shift, with_margin=with_margin)
                and not _hits(group.boxes, shift, obstacles))
    for candidate in (side, other):
        if free(candidate, with_margin=True):
            return FaceAvoidance([_label(member) for member in group.members], shifts[candidate], candidate)
    if not _touching(group.boxes, faces, 0, with_margin=False):
        return None   # solo roza el margen y en ningún costado queda mejor: no tapa la caja de la cara
    for candidate in (side, other):
        if free(candidate, with_margin=False):
            return FaceAvoidance([_label(member) for member in group.members], shifts[candidate], candidate)
    options = [(_worst_cover(group.boxes, faces, shift)[0], order, candidate, shift)
               for order, (candidate, shift) in enumerate([(None, 0), (side, shifts[side]), (other, shifts[other])])]
    share, _, candidate, shift = min(options)
    covering = _worst_cover(group.boxes, faces, shift)[1]
    where = (f"al costado {SIDE_NAMES[candidate]} del área segura" if candidate
             else _plural(group, "donde está", "donde están"))
    return FaceAvoidance([_label(member) for member in group.members], shift, candidate, warning=(
        f"  · aviso: {names} no {_plural(group, 'entra', 'entran')} a ningún costado de la cara sin taparla (la cara "
        f"se mueve mientras se {_plural(group, 've', 'ven')}): {_plural(group, 'lo', 'los')} dejo {where}, donde "
        f"{_plural(group, 'tapa', 'tapan')} hasta el {share * PERCENT:.0f} % de la cara {_span(covering, fps)}. "
        f"{_plural(group, 'Achicalo', 'Achicalos')} (pixel_size), {_plural(group, 'hacelo', 'hacelos')} aparecer más "
        f"tarde o {_plural(group, 'ponelo', 'ponelos')} en otro lugar en el plan"))


def keep_off_face(plan, frame_count, eye_track, eye_span, scene_at, report=print, fps=FRAMES_PER_SECOND):
    """Corre hacia el costado del área segura los gráficos del plan que van al costado de la cara y la tapan (ver el
    docstring del módulo). eye_track: el punto de los ojos de cada cuadro (píxeles del crudo); eye_span: la distancia
    entre los ojos en el crudo (face_size.py); scene_at(escenas, tiempo): la escena de ese momento (la de render.py).
    Avisa con report lo que hizo y lo que no pudo. Devuelve la lista de FaceAvoidance."""
    graphics = [block for block in plan.text_blocks if getattr(block, "avoids_face", False)]
    if not graphics:
        return []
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
        decision = _decide(group, faces, obstacles.boxes(group, checked), fps)
        if decision is None:
            continue
        if decision.shift:
            _move(group, decision.shift)
            decision.shift += _settle_inside(group, fps)
        if decision.warning:
            report(decision.warning)
        elif decision.shift:
            pronoun = "los" if len(group.members) > 1 else "lo"
            report(f"  · {_names(group)}: {pronoun} corro {decision.shift:+d} px a lo ancho, al costado "
                   f"{SIDE_NAMES[decision.side]} del área segura, para que no te tape la cara")
        decisions.append(decision)
    return decisions
