"""Chequeos de dónde quedan los textos y los gráficos de un reel, con lo que el motor guardó en <reel>.layout.json.

El motor kinético escribe, por cada cuadro de salida, la caja de tinta de cada texto, de cada gráfico y de la cara
(contrato «slate.reel_layout/2»; el sufijo, el esquema, los tipos y los grosores están en reel_contracts.py):
    {"schema": "slate.reel_layout/2", "size": [1080, 1920], "fps": 25, "frame_count": N,
     "camera_motion": true, "transition_times": [2.4], "video_sha256": "…",
     "elements": [{"id": "text-0001", "kind": "text", "label": "PROFESIÓN", "boxes": [[cuadro, x0, y0, x1, y1], …]},
                  {"id": "xp-bar", "kind": "graphic", "label": "barra de XP", "boxes": […]},
                  {"id": "system-scene-05440-node-2", "kind": "graphic", "label": "objeto pixel «target» de la "
                   "escena «sistema»", "boxes": […]},
                  {"id": "face", "kind": "face", "label": "cara", "boxes": […]}]}
Los cuadros van desde 0; x1 e y1 son exclusivos y una caja se puede salir del cuadro (eso es lo que se controla).
Los gráficos de las escenas (el robotito y los objetos de la escena «sistema», las tarjetas, el celular, la carpeta)
se verifican junto con los demás gráficos.
Claves opcionales por elemento: «behind_person» (true si el texto va detrás de la persona: no tapa la cara), «scene»
(el nombre de la escena gráfica a la que pertenece: sirve para ver escenas repetidas o muy cortas), «visible»
([[cuadro, fracción], …]: qué parte de la tinta de un texto de detrás no tapa la persona), «unmasked_of» (el id de
la versión de detrás de un texto que en una escena sin máscara va encima: esos cuadros se leen), «accent» (true si el
texto es de color, como el amarillo o el rojo), «weight» (el grosor de su letra: heavy, bold o regular), «letters»
(true en un gráfico que son letras, como el «LEVEL UP!» pixel: lleva «accent» y «weight» como un texto) y, en la cara,
«eyes» ([[cuadro, x, y], …]: el punto de los ojos que usó el motor; la hoja de cuadros lo marca).

Qué se controla (un problema cuenta si dura al menos MIN_LAYOUT_ISSUE_SECONDS):
  · Bordes (error): un texto que se sale del cuadro queda cortado.
  · Encimados (error): dos textos que se pisan.
  · Instagram (aviso): un texto o un gráfico debajo de la barra de arriba, la columna de íconos o la descripción de
    abajo, o pegado al borde (instagram_zones.py). En la zona de precaución de arriba («+ Reels Amigos», solo en el
    primer reel), un texto que se distingue de la interfaz (grande y grueso, o de color y no chico) es información;
    uno chico o fino, o un gráfico, es aviso: se confunde con los botones de Instagram. Las letras que un gráfico
    dibuja («letters») se juzgan como un texto; arriba de la zona de precaución, nada.
  · Cara (aviso): un texto que tapa la cara, o un gráfico (objeto pixel, robotito) que tapa su óvalo en cualquier
    cuadro (aunque dure uno solo), en los cuadros que la tienen. Error (15/12/2026): a front text
    crossing the eye band (reel_contracts.eye_band_box), even a thin line.
  · Legible (aviso): un texto detrás de la persona que no se lee nunca (regla de Guido, 26/11/2026): ninguna racha de
    MIN_READABLE_SECONDS con al menos READABLE_VISIBLE_FRACTION de su tinta a la vista.
  · Escenas y huecos (aviso, reglas del estilo kinético): una escena gráfica corta o repetida, un ícono flotante
    que cruza más de medio cuadro de ancho en un solo paso, o palabras separadas por huecos grandes.
"""
import json
import math
import os
from collections import defaultdict
from dataclasses import dataclass, field, replace

from thresholds import READING_BAND, minimum_reading_seconds
from reel_contracts import LAYOUT_UNSTABLE, TRANSITIONS, VIDEO_DIGEST
from instagram_zones import (CAUTION_ACCENT_MIN_HEIGHT_PX, CAUTION_WHITE_MIN_HEIGHT_PX, EDGE_ZONE_LABEL, EDGE_ZONE_NAME,
                             FRAME_SIZE, cautions, intrusions, stands_out)
from reel_contracts import (LAYOUT_BLENDER_KEY, eye_band_box, KIND_FACE, KIND_GRAPHIC, KIND_TEXT, LAYOUT_CAMERA_KEY, LAYOUT_HYPERFRAMES, LAYOUT_SECONDARY_FACE, LAYOUT_EYES_KEY, LAYOUT_KINDS, LAYOUT_LETTERS_KEY,
                            LAYOUT_SILENT_KEY, LAYOUT_SCHEMA, LAYOUT_SUFFIX, LAYOUT_WEIGHTS,
                            companion_path, text_block_of, text_word_id)
from results import ERROR, INFO, OK, WARNING, CheckResult
from thresholds import (EYE_BAND_MIN_OVERLAP_RATIO, FACE_COVER_RATIO, FACE_OVAL_ROWS, FAST_MOTION_PX_PER_FRAME, GRAPHIC_FACE_COVER_RATIO,
                        MAX_WORD_GAP_HEIGHTS, MIN_GRAPHIC_SECONDS, MIN_LAYOUT_ISSUE_SECONDS, MIN_READABLE_SECONDS,
                        OUT_OF_FRAME_TOLERANCE_PX, READABLE_VISIBLE_FRACTION, REPEATED_SCENE_GAP_SECONDS,
                        SAME_LINE_OVERLAP_RATIO, TEXT_OVERLAP_RATIO, ZONE_TOLERANCE_PX)

BOX_FIELDS = 5
EYE_FIELDS = 3
MAX_LISTED_PROBLEMS = 6
SIDE_NAMES = ("izquierdo", "de arriba", "derecho", "de abajo")


@dataclass(frozen=True, eq=False)
class Element:
    """Un texto, un gráfico o la cara, con su caja de tinta por cuadro (se compara por identidad: sirve de clave)."""
    id: str
    kind: str
    label: str
    boxes: dict          # cuadro → (x0, y0, x1, y1)
    behind_person: bool = False
    scene: str = ""
    visible: dict = None          # cuadro → fracción de la tinta a la vista (textos detrás de la persona)
    unmasked_of: str = ""         # id de la versión de detrás de este texto, si acá va encima (escena sin máscara)
    accent: bool = False          # texto de color (amarillo, rojo…), no blanco ni gris
    weight: str = ""              # grosor de la letra (LAYOUT_WEIGHTS) o "" si el layout no lo dice
    eyes: dict = None             # cuadro → (x, y): el punto de los ojos que usó el motor (solo la cara)
    secondary_face_frames: frozenset = frozenset()
    unstable: frozenset = frozenset()
    letters: bool = False         # un gráfico que son letras: en la zona de precaución se juzga como un texto


@dataclass(frozen=True)
class Layout:
    size: tuple
    fps: float
    frame_count: int
    elements: tuple
    camera_motion: bool
    video_digest: str = ""
    transitions: tuple = ()
    hyperframes: bool = False
    blender: dict = field(default_factory=dict)
    silent_text: bool = False   # a short piece without a voice, as marked by the engine (LAYOUT_SILENT_KEY)


def layout_path_for(reel_path):
    return companion_path(reel_path, LAYOUT_SUFFIX)


def text_words(elements):
    """Join masked and unmasked frames for reading, never for occlusion or face checks.

    Keep different labels distinct, even at the same index, so a changed word cannot
    silently pass the comparison with the storyboard.
    """
    words = {}
    for element in elements:
        if element.kind != KIND_TEXT:
            continue
        canonical = text_word_id(element.unmasked_of or element.id)
        key = (canonical, element.label)
        prior = words.get(key)
        if prior is None:
            words[key] = element if element.id == canonical else replace(element, id=canonical)
        else:
            base = prior if element.unmasked_of else element
            words[key] = replace(base, id=canonical, boxes={**prior.boxes, **element.boxes},
                                 unstable=prior.unstable | element.unstable,
                                 visible={**(prior.visible or {}), **(element.visible or {})})
    return list(words.values())


def _is_integer(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _parse_element(index, item, name):
    where = f"en «{name}», el elemento {index}"
    if not isinstance(item, dict):
        raise ValueError(f"{where} tiene que ser un objeto con «id», «kind», «label» y «boxes»")
    for key in ("id", "label"):
        if not isinstance(item.get(key), str):
            raise ValueError(f"{where} no tiene «{key}» (un texto)")
    if item.get("kind") not in LAYOUT_KINDS:
        raise ValueError(f"{where} («{item['id']}») tiene «kind» = {item.get('kind')!r}; tiene que ser "
                         f"{', '.join(LAYOUT_KINDS)}")
    boxes = {}
    for entry in item.get("boxes") if isinstance(item.get("boxes"), list) else [None]:
        if not (isinstance(entry, list) and len(entry) == BOX_FIELDS and all(_is_integer(value) for value in entry)
                and entry[0] >= 0 and entry[1] < entry[3] and entry[2] < entry[4]):
            raise ValueError(f"{where} («{item['id']}») tiene una caja que no es [cuadro, x0, y0, x1, y1] con enteros, "
                             f"cuadro desde 0, x0 < x1 e y0 < y1: {str(entry)[:80]}")
        boxes[entry[0]] = tuple(entry[1:])
    scene = item.get("scene", "")
    visible = {}
    for entry in item.get("visible", []) if isinstance(item.get("visible", []), list) else [None]:
        if not (isinstance(entry, list) and len(entry) == 2 and _is_integer(entry[0])
                and isinstance(entry[1], (int, float)) and not isinstance(entry[1], bool) and 0 <= entry[1] <= 1):
            raise ValueError(f"{where} («{item['id']}») tiene un «visible» que no es [cuadro, fracción entre 0 y 1]: "
                             f"{str(entry)[:80]}")
        visible[entry[0]] = float(entry[1])
    if not isinstance(item.get(LAYOUT_LETTERS_KEY, False), bool):
        raise ValueError(f"{where} («{item['id']}») tiene «{LAYOUT_LETTERS_KEY}» = {item[LAYOUT_LETTERS_KEY]!r}; tiene "
                         "que ser true o false")
    if not isinstance(item.get("accent", False), bool):
        raise ValueError(f"{where} («{item['id']}») tiene «accent» = {item['accent']!r}; tiene que ser true o false")
    if item.get("weight", LAYOUT_WEIGHTS[0]) not in LAYOUT_WEIGHTS:
        raise ValueError(f"{where} («{item['id']}») tiene «weight» = {item['weight']!r}; tiene que ser "
                         f"{', '.join(LAYOUT_WEIGHTS)}")
    eyes = {}
    for entry in item.get(LAYOUT_EYES_KEY, []) if isinstance(item.get(LAYOUT_EYES_KEY, []), list) else [None]:
        if not (isinstance(entry, list) and len(entry) == EYE_FIELDS and all(_is_integer(value) for value in entry)
                and entry[0] >= 0):
            raise ValueError(f"{where} («{item['id']}») tiene un «{LAYOUT_EYES_KEY}» que no es [cuadro, x, y] con "
                             f"enteros: {str(entry)[:80]}")
        eyes[entry[0]] = tuple(entry[1:])
    unstable = item.get(LAYOUT_UNSTABLE, [])
    if not isinstance(unstable, list) or any(
            not isinstance(row, list) or len(row) != 1 or not _is_integer(row[0]) or row[0] < 0
            for row in unstable):
        raise ValueError(f"{where} tiene cuadros de animación inválidos. Regenerá el layout.")
    secondary = item.get(LAYOUT_SECONDARY_FACE, [])
    if not isinstance(secondary, list) or any(
            not isinstance(row, list) or len(row) != 1 or not _is_integer(row[0]) or row[0] not in boxes
            for row in secondary):
        raise ValueError(f"{where} tiene cuadros de retrato sin caja de cara. Regenerá el layout.")
    return Element(item["id"], item["kind"], item["label"], boxes, bool(item.get("behind_person", False)),
                   scene if isinstance(scene, str) else "", visible,
                   item.get("unmasked_of") if isinstance(item.get("unmasked_of"), str) else "",
                   item.get("accent", False), item.get("weight", ""), eyes,
                   unstable=frozenset(row[0] for row in unstable),
                   secondary_face_frames=frozenset(row[0] for row in secondary), letters=item.get(LAYOUT_LETTERS_KEY, False))


def read_layout_record(path):
    """Read the shared layout header, preserving raw frame arrays for joining pieces."""
    name = os.path.basename(path)
    try:
        with open(path, encoding="utf-8") as layout_file:
            data = json.load(layout_file)
    except json.JSONDecodeError as error:
        raise ValueError(f"«{name}» no es un JSON válido ({error.msg}, línea {error.lineno})") from error
    if not isinstance(data, dict) or data.get("schema") != LAYOUT_SCHEMA:
        raise ValueError(f"«{name}» requiere «schema» igual a «{LAYOUT_SCHEMA}». Volvé a renderizar la pieza.")
    size, fps, frame_count = data.get("size"), data.get("fps"), data.get("frame_count")
    if not (isinstance(size, list) and len(size) == 2 and all(_is_integer(value) and value > 0 for value in size)):
        raise ValueError(f"en «{name}», «size» tiene que ser [ancho, alto] en píxeles")
    if not (isinstance(fps, (int, float)) and not isinstance(fps, bool) and fps > 0):
        raise ValueError(f"en «{name}», «fps» tiene que ser un número mayor que 0")
    if not (_is_integer(frame_count) and frame_count >= 0):
        raise ValueError(f"en «{name}», «frame_count» tiene que ser un entero")
    if not isinstance(data.get("elements"), list):
        raise ValueError(f"en «{name}», «elements» tiene que ser una lista")
    if not isinstance(data.get(LAYOUT_CAMERA_KEY), bool):
        raise ValueError(f"En «{name}», {LAYOUT_CAMERA_KEY} debe ser true o false.")
    blender = data.get(LAYOUT_BLENDER_KEY, {})
    if not isinstance(blender, dict) or any(
            not label.strip() or not isinstance(frames, list) or not frames
            or not all(type(frame) is int and 0 <= frame < frame_count for frame in frames)
            or frames != sorted(set(frames)) for label, frames in blender.items()):
        raise ValueError(f"Revisá los cuadros de Blender en «{name}». Cada plano necesita cuadros válidos en orden.")
    transitions = data.get(TRANSITIONS)
    if not isinstance(transitions, list) or any(type(time) not in (int, float) or not math.isfinite(time)
                                                for time in transitions):
        raise ValueError(f"«{TRANSITIONS}» debe ser una lista de tiempos en «{name}». Regenerá el layout.")
    return data


def load_layout(path):
    """Parse a layout into elements with frame-indexed bounds for visual checks."""
    data = read_layout_record(path)
    name = os.path.basename(path)
    elements = tuple(_parse_element(index, item, name) for index, item in enumerate(data["elements"]))
    if any(frame >= data["frame_count"] for element in elements for frame in element.unstable):
        raise ValueError(f"En «{name}» hay cuadros de animación fuera del video. Regenerá el layout.")
    return Layout(tuple(data["size"]), float(data["fps"]), data["frame_count"], elements,
                  camera_motion=data[LAYOUT_CAMERA_KEY], video_digest=data.get(VIDEO_DIGEST, ""),
                  transitions=tuple(data[TRANSITIONS]), blender=data.get(LAYOUT_BLENDER_KEY, {}),
                  hyperframes=data.get(LAYOUT_HYPERFRAMES) is True,
                  silent_text=data.get(LAYOUT_SILENT_KEY) is True)


def visibility_runs(frames):
    """Cuadros consecutivos agrupados: [(primero, último), …] (un elemento puede verse, irse y volver)."""
    runs = []
    for frame in sorted(frames):
        if runs and frame == runs[-1][1] + 1:
            runs[-1][1] = frame
        else:
            runs.append([frame, frame])
    return [tuple(run) for run in runs]


def _long_runs(frames, fps):
    minimum = max(1, math.ceil(MIN_LAYOUT_ISSUE_SECONDS * fps - 1e-9))
    return [run for run in visibility_runs(frames) if run[1] - run[0] + 1 >= minimum]


def cropped_face_spans(boxes, fps, width):
    """A centered eye point cannot prove the temples fit, in a close-up or in a split."""
    clipped = [frame for frame, (left, _, right, _) in boxes.items() if left < 0 or right > width]
    for first, last in _long_runs(clipped, fps):
        yield first / fps, (last + 1) / fps


def _span(run, fps):
    return f"entre {run[0] / fps:.2f} y {(run[1] + 1) / fps:.2f} s"


def _area(box):
    return max(0, box[2] - box[0]) * max(0, box[3] - box[1])


def _intersection(first, second):
    return (max(first[0], second[0]), max(first[1], second[1]), min(first[2], second[2]), min(first[3], second[3]))


def _overlap_ratio(first, second):
    """La parte común de dos cajas, como fracción de la más chica."""
    smaller = min(_area(first), _area(second))
    return _area(_intersection(first, second)) / smaller if smaller else 0.0


def _outside_frame(box, width, height):
    """Cuántos píxeles se sale la caja del cuadro, por lado (izquierdo, arriba, derecho, abajo)."""
    return (max(0, -box[0]), max(0, -box[1]), max(0, box[2] - width), max(0, box[3] - height))


def _shrunk(box, pixels):
    """La caja achicada en «pixels» por lado (una caja muy chica queda como está)."""
    if box[2] - box[0] <= 2 * pixels or box[3] - box[1] <= 2 * pixels:
        return box
    return (box[0] + pixels, box[1] + pixels, box[2] - pixels, box[3] - pixels)


def _quoted(element):
    return f"«{element.label}»" if element.label else f"«{element.id}»"


def _result(name, status, problems, ok_detail):
    if not problems:
        return CheckResult(name, OK, ok_detail)
    shown = problems[:MAX_LISTED_PROBLEMS]
    more = len(problems) - len(shown)
    return CheckResult(name, status, "\n".join(shown + ([f"… y {more} más"] if more else [])))


def check_out_of_frame(layout):
    """Textos que se salen del cuadro: quedan cortados en el borde (error)."""
    width, height = layout.size
    problems = []
    for element in layout.elements:
        if element.kind != KIND_TEXT:
            continue
        sides = {}
        for frame, box in element.boxes.items():
            outside = _outside_frame(box, width, height)
            if max(outside) > OUT_OF_FRAME_TOLERANCE_PX:
                sides[frame] = outside
        for run in _long_runs(sides, layout.fps):
            worst = [max(sides[frame][side] for frame in range(run[0], run[1] + 1) if frame in sides) for side in range(4)]
            side = max(range(4), key=lambda index: worst[index])
            problems.append(f"{_quoted(element)} se sale {worst[side]} px del borde {SIDE_NAMES[side]} {_span(run, layout.fps)}: "
                            f"queda cortado (achicalo o movelo hacia adentro)")
    return _result("Bordes", ERROR, problems, "ningún texto se sale del cuadro")


def _frames_by_kind(layout, kind):
    by_frame = defaultdict(list)
    for element in layout.elements:
        if element.kind == kind:
            for frame, box in element.boxes.items():
                by_frame[frame].append((element, box))
    return by_frame


def check_overlapping_texts(layout):
    """Dos textos que se pisan (error): la parte común es al menos TEXT_OVERLAP_RATIO de la caja más chica."""
    pairs = defaultdict(dict)
    for frame, items in _frames_by_kind(layout, KIND_TEXT).items():
        for index, (first, first_box) in enumerate(items):
            for second, second_box in items[index + 1:]:
                if _overlap_ratio(first_box, second_box) >= TEXT_OVERLAP_RATIO:
                    pairs[(first, second)][frame] = _overlap_ratio(first_box, second_box)
    problems = []
    for (first, second), frames in pairs.items():
        for run in _long_runs(frames, layout.fps):
            worst = max(frames[frame] for frame in range(run[0], run[1] + 1) if frame in frames)
            problems.append(f"{_quoted(first)} y {_quoted(second)} se enciman ({worst * 100:.0f} % del más chico) "
                            f"{_span(run, layout.fps)}")
    return _result("Encimados", ERROR, problems, "ningún texto se encima con otro")


def _looks(element, text_height, frame_height):
    """Cómo es un texto, para decir por qué se confunde con la interfaz de Instagram (en píxeles de 1080×1920)."""
    height = round(text_height * FRAME_SIZE[1] / frame_height)
    weight = element.weight or "grosor sin dato"
    return (f"{height} px de alto, {weight}, {'de color' if element.accent else 'blanco'}: se distingue en blanco y "
            f"grueso desde {CAUTION_WHITE_MIN_HEIGHT_PX} px, o de color desde {CAUTION_ACCENT_MIN_HEIGHT_PX} px")


def check_instagram_zones(layout):
    """Textos y gráficos debajo de lo que dibuja Instagram o pegados al borde (aviso). En la zona de precaución de
    arriba («+ Reels Amigos», solo en el primer reel) un texto que se distingue de la interfaz (stands_out) es
    información; uno que no, o un gráfico, es aviso: se confunde con los botones o lo tapa esa fila. Los gráficos de
    las escenas cuentan como cualquier gráfico. Las letras de un gráfico («letters», el «LEVEL UP!» pixel) se juzgan como un texto
    (Guido: «ciertas letras que son gruesas y grandes, no importa si van un poco por encima del borde superior»)."""
    width, height = layout.size
    problems = []
    distinct = []
    for element in layout.elements:
        if element.kind == KIND_FACE:
            continue
        touched = defaultdict(set)
        labels = {}
        standing_out, confusing = set(), {}
        reads_as_text = element.kind == KIND_TEXT or element.letters
        for frame, box in element.boxes.items():
            shrunk = _shrunk(box, ZONE_TOLERANCE_PX)
            for zone in intrusions(shrunk, width, height):
                touched[zone.name].add(frame)
                labels[zone.name] = zone.label
            if cautions(shrunk, width, height):
                text_height = box[3] - box[1]
                if reads_as_text and stands_out(text_height, element.weight, element.accent, height):
                    standing_out.add(frame)
                else:
                    confusing[frame] = text_height
        for zone_name, frames in touched.items():
            for run in _long_runs(frames, layout.fps):
                where = (f"queda pegado al borde (no deja {EDGE_ZONE_LABEL})" if zone_name == EDGE_ZONE_NAME
                         else f"cae debajo de {labels[zone_name]}")
                problems.append(f"{_quoted(element)} {where} {_span(run, layout.fps)}")
        for run in _long_runs(confusing, layout.fps):
            if reads_as_text:
                tallest = max(confusing[frame] for frame in range(run[0], run[1] + 1) if frame in confusing)
                why = f"se confunde con los botones de Instagram ({_looks(element, tallest, height)})"
            else:
                why = "en el primer reel lo tapa «+ Reels Amigos»"
            problems.append(f"{_quoted(element)} cae en la zona de precaución de arriba y {why} {_span(run, layout.fps)}")
        if _long_runs(standing_out, layout.fps):
            distinct.append(_quoted(element))
    notes = []
    if distinct:
        notes.append(f"en la zona de precaución de arriba van {', '.join(distinct)}, que se distingue"
                     f"{'n' if len(distinct) > 1 else ''} de la interfaz (en el primer reel ahí está «+ Reels Amigos»)")
    if problems:
        result = _result("Instagram", WARNING, problems, "")
        return CheckResult(result.name, result.status, "\n".join([result.detail] + notes))
    if notes:
        return CheckResult("Instagram", INFO, "; ".join(["textos y gráficos adentro de la zona segura de Instagram"] + notes))
    return CheckResult("Instagram", OK, "textos y gráficos adentro de la zona segura de Instagram")


def face_cover_share(box, face):
    """La parte del óvalo de la cara (la elipse adentro de su caja: las esquinas de la caja no son cara) que tapa una
    caja (x0, y0, x1, y1), de 0 a 1. Se mide de a FACE_OVAL_ROWS filas. La usan este chequeo y el motor kinético
    (face_avoidance.py), para avisar lo mismo."""
    half_width, half_height = (face[2] - face[0]) / 2, (face[3] - face[1]) / 2
    if half_width <= 0 or half_height <= 0:
        return 0.0
    center_x, center_y = (face[0] + face[2]) / 2, (face[1] + face[3]) / 2
    covered = total = 0.0
    for row in range(FACE_OVAL_ROWS):
        height_share = -1 + (row + 0.5) * 2 / FACE_OVAL_ROWS
        reach = half_width * math.sqrt(1 - height_share ** 2)
        total += 2 * reach
        if box[1] <= center_y + height_share * half_height < box[3]:
            covered += max(0.0, min(center_x + reach, box[2]) - max(center_x - reach, box[0]))
    return covered / total if total else 0.0


def _text_covers(box, face):
    """La parte de la caja de la cara que tapa la caja de un texto (de 0 a 1)."""
    return _area(_intersection(box, face)) / _area(face) if _area(face) else 0.0


def _eye_band_share(box, face):
    """The share of that face's eye band (eye_band_box) covered by a text box, by area (0 if it does not cross it)."""
    band = eye_band_box(face)
    return _area(_intersection(box, band)) / _area(band) if _area(band) else 0.0


def eye_cover_runs(elements, fps):
    """[(text, (first frame, last frame)), …]: front texts (not behind the person) that cross the eyes (cover at least
    EYE_BAND_MIN_OVERLAP_RATIO of the eye_band_box strip) for at least MIN_LAYOUT_ISSUE_SECONDS. One implementation,
    shared by the «Cara» check and the editorial linter rule text.covers-eyes. Without a face in the layout there is
    nothing to measure ([])."""
    faces = {frame: box for element in elements if element.kind == KIND_FACE for frame, box in element.boxes.items()}
    found = []
    for element in elements:
        if element.kind != KIND_TEXT or element.behind_person:
            continue
        shares = {frame: _eye_band_share(box, faces[frame]) for frame, box in element.boxes.items() if frame in faces}
        on_eyes = {frame: share for frame, share in shares.items() if share >= EYE_BAND_MIN_OVERLAP_RATIO}
        found.extend((element, run) for run in _long_runs(on_eyes, fps))
    return found


def check_face_cover(layout):
    """Texts and graphics that cover the face. A front text crossing the eyes (its box covers at least
    EYE_BAND_MIN_OVERLAP_RATIO of reel_contracts.eye_band_box) for MIN_LAYOUT_ISSUE_SECONDS is an error, even a thin
    line below FACE_COVER_RATIO (15/12/2026, Multitas descargo: two thin lines over the eyes passed). The rest is a
    warning: a front text covering at least FACE_COVER_RATIO of the face box for MIN_LAYOUT_ISSUE_SECONDS (never one
    behind the person); a graphic (pixel prop, robot, pixel letters) covering at least GRAPHIC_FACE_COVER_RATIO of the
    face oval in any frame, even a single one: Guido (27/11/2026): «hay ciertos pixel art que me tapan la cara», and the
    engine may move a graphic with the face (at a cut or sliding), so one frame counts. The engine moves them itself
    (face_avoidance.py); this warns if one still covers it. Only frames with the face count: the «sistema» scene or the
    folder, without the person, have no face in the layout."""
    faces = {frame: box for element in layout.elements if element.kind == KIND_FACE for frame, box in element.boxes.items()}
    if not faces:
        return CheckResult("Cara", INFO, "el layout no trae la cara: no se controló si un texto o un gráfico la tapa")
    eye_problems = [f"{_quoted(element)} pasa por encima de los ojos {_span(run, layout.fps)}: achicá la letra, partí la "
                    "frase o corrélo para que no cruce la cara" for element, run in eye_cover_runs(layout.elements, layout.fps)]
    problems = []
    for element in layout.elements:
        if element.kind == KIND_TEXT and not element.behind_person:
            covered = {frame: _text_covers(box, faces[frame]) for frame, box in element.boxes.items() if frame in faces}
            covering = {frame: share for frame, share in covered.items() if share >= FACE_COVER_RATIO}
            runs, what = _long_runs(covering, layout.fps), ""
        elif element.kind == KIND_GRAPHIC:
            covered = {frame: face_cover_share(box, faces[frame]) for frame, box in element.boxes.items() if frame in faces}
            covering = {frame: share for frame, share in covered.items() if share >= GRAPHIC_FACE_COVER_RATIO}
            runs, what = visibility_runs(covering), " (gráfico: correlo al costado o achicalo)"
        else:
            continue
        for run in runs:
            worst = max(covering[frame] for frame in range(run[0], run[1] + 1) if frame in covering)
            problems.append(f"{_quoted(element)} tapa el {worst * 100:.0f} % de la cara {_span(run, layout.fps)}{what}")
    if eye_problems:   # covering the eyes blocks delivery; the rest of the face check stays a warning
        return _result("Cara", ERROR, eye_problems + problems, "")
    return _result("Cara", WARNING, problems, "ningún texto ni gráfico tapa la cara")


def check_legibility(layout):
    """Textos detrás de la persona que no se leen nunca (aviso): ni MIN_READABLE_SECONDS seguidos con al menos
    READABLE_VISIBLE_FRACTION de su tinta a la vista. Regla de Guido (26/11/2026): «si la palabra nunca se va a ver,
    podés comer un poco de margen» (el motor lo hace solo; esto avisa si igual quedó tapada)."""
    behind = [element for element in layout.elements if element.kind == KIND_TEXT and element.behind_person]
    measured = [element for element in behind if element.visible]
    if not behind:
        return CheckResult("Legible", OK, "no hay textos detrás de la persona")
    if not measured:
        return CheckResult("Legible", INFO, "el layout no dice cuánto se ve de los textos de detrás: no se controló")
    needed = max(1, math.ceil(MIN_READABLE_SECONDS * layout.fps - 1e-9))
    # El mismo texto, en una escena sin máscara, va encima de la persona: esos cuadros se leen enteros (la misma regla
    # que usa el motor para decidir si lo sube).
    on_top = {element.unmasked_of: set(element.boxes) for element in layout.elements if element.unmasked_of}
    problems = []
    for element in measured:
        uncovered = on_top.get(element.id, set())
        if len(element.visible) + len(uncovered) < needed:
            continue
        readable = {frame for frame, fraction in element.visible.items() if fraction >= READABLE_VISIBLE_FRACTION}
        readable |= uncovered
        if not any(run[1] - run[0] + 1 >= needed for run in visibility_runs(readable)):
            best = max(element.visible.values())
            problems.append(f"{_quoted(element)} va detrás de la persona y no se lee nunca: se ve como mucho el "
                            f"{best * 100:.0f} % (hace falta el {READABLE_VISIBLE_FRACTION * 100:.0f} % durante "
                            f"{MIN_READABLE_SECONDS:.1f} s)")
    return _result("Legible", WARNING, problems, "los textos de detrás de la persona se llegan a leer")


def graphic_steps(boxes, first, last):
    """Yield the destination frame, horizontal distance and total distance within one visibility run."""
    for frame in range(first + 1, last + 1):
        before, after = boxes[frame - 1], boxes[frame]
        horizontal = abs(after[0] + after[2] - before[0] - before[2]) / 2
        vertical = (after[1] + after[3] - before[1] - before[3]) / 2
        yield frame, horizontal, math.hypot(horizontal, vertical)


def check_graphic_scenes(layout):
    """Check scene duration, repetition and abrupt side changes of the kinetic engine's floating icons."""
    frames_by_scene = defaultdict(set)
    problems = []
    for element in layout.elements:
        if element.kind != KIND_GRAPHIC or not element.scene:
            continue
        frames_by_scene[element.scene] |= set(element.boxes)
        if not element.id.startswith("floating-icon-"):
            continue
        for first, last in visibility_runs(element.boxes):
            for frame, horizontal, speed in graphic_steps(element.boxes, first, last):
                if speed >= FAST_MOTION_PX_PER_FRAME and horizontal > layout.size[0] / 2:
                    problems.append(f"el ícono «{element.scene}» salta {horizontal:.0f} px de lado entre "
                                    f"{(frame - 1) / layout.fps:.2f} y {frame / layout.fps:.2f} s. "
                                    "Buscá una posición que quede libre durante toda la aparición.")
    if not frames_by_scene:
        return CheckResult("Escenas", INFO, "el layout no nombra escenas gráficas: no se controló si se repiten o duran poco")
    gap_frames = REPEATED_SCENE_GAP_SECONDS * layout.fps
    for scene, frames in sorted(frames_by_scene.items()):
        appearances = []   # (primer cuadro, último cuadro, cuadros en que se ve de verdad)
        for run in visibility_runs(frames):
            visible = run[1] - run[0] + 1
            if appearances and run[0] - appearances[-1][1] - 1 < gap_frames:
                appearances[-1] = (appearances[-1][0], run[1], appearances[-1][2] + visible)
            else:
                appearances.append((run[0], run[1], visible))
        for first, second in zip(appearances, appearances[1:]):
            gap_seconds = (second[0] - first[1] - 1) / layout.fps
            if gap_seconds >= REPEATED_SCENE_GAP_SECONDS:
                problems.append(f"la escena «{scene}» se repite: a los {first[0] / layout.fps:.2f} s y otra vez a los "
                                f"{second[0] / layout.fps:.2f} s (la segunda vez tiene que ser otra cosa)")
        for start, _end, visible_frames in appearances:
            seconds = visible_frames / layout.fps     # los cuadros en que no se ve no cuentan
            if MIN_GRAPHIC_SECONDS > seconds:
                problems.append(f"la escena «{scene}» se ve {seconds:.2f} s a los {start / layout.fps:.2f} s: con "
                                f"menos de {MIN_GRAPHIC_SECONDS:.0f} s no se llega a entender")
    return _result("Escenas", WARNING, problems, f"{len(frames_by_scene)} escena(s) gráfica(s), sin repetir y de al menos "
                                                 f"{MIN_GRAPHIC_SECONDS:.0f} s")


def _same_line(first_box, second_box):
    """Dos cajas comparten al menos SAME_LINE_OVERLAP_RATIO del alto de la más baja: están en la misma línea."""
    shared_height = min(first_box[3], second_box[3]) - max(first_box[1], second_box[1])
    smaller_height = min(first_box[3] - first_box[1], second_box[3] - second_box[1])
    return shared_height >= SAME_LINE_OVERLAP_RATIO * smaller_height


def _same_block(first, second):
    """¿Pueden ser de la misma línea de texto? Dos palabras de bloques distintos del motor (dos etiquetas, un texto a
    cada lado) no forman una línea; si un id no dice su bloque, se las compara igual."""
    first_block, second_block = text_block_of(first.id), text_block_of(second.id)
    return first_block is None or second_block is None or first_block == second_block


def check_word_gaps(layout):
    """Palabras de una misma línea separadas por un hueco más grande que MAX_WORD_GAP_HEIGHTS veces su alto (aviso).
    Una línea es de un solo bloque de texto: en IMG_4554 v5, las etiquetas «contexto» y «fuente», cada una debajo de
    su objeto, salían como un hueco de 357 px."""
    gaps = defaultdict(dict)
    for frame, items in _frames_by_kind(layout, KIND_TEXT).items():
        for first, first_box in items:
            # Solo contra la palabra que sigue en la línea: con tres o más, las de en medio no son hueco.
            following = [(second, second_box) for second, second_box in items
                         if second is not first and second_box[0] > first_box[0] and _same_line(first_box, second_box)
                         and _same_block(first, second)]
            if not following:
                continue
            second, second_box = min(following, key=lambda item: item[1][0])
            smaller_height = min(first_box[3] - first_box[1], second_box[3] - second_box[1])
            gap = second_box[0] - first_box[2]
            if gap > MAX_WORD_GAP_HEIGHTS * smaller_height:
                gaps[(first, second)][frame] = gap
    problems = []
    for (first, second), frames in gaps.items():
        for run in _long_runs(frames, layout.fps):
            widest = max(frames[frame] for frame in range(run[0], run[1] + 1) if frame in frames)
            problems.append(f"entre {_quoted(first)} y {_quoted(second)} hay un hueco de {widest} px {_span(run, layout.fps)}: "
                            f"las palabras van con el espacio normal (si la línea tiene que llenar el ancho, se agranda la letra)")
    return _result("Huecos", WARNING, problems, "las palabras de cada línea van con el espacio normal")


@dataclass(frozen=True)
class ReadingWindow:
    label: str
    start: float
    end: float
    useful: float
    problems: tuple

    @property
    def nominal(self):
        return self.end - self.start

    @property
    def detail(self):
        return (f"«{self.label}» de {self.start:.2f} a {self.end:.2f} s, "
                f"{self.useful:.2f} s útiles de {self.nominal:.2f} s nominales")


def reading_windows(elements, fps, height=None):
    """Measure the longest continuous run of fully settled, unobstructed words."""
    blocks = defaultdict(list)
    for word in text_words(elements):
        if word.boxes:
            blocks[text_block_of(word.id) or word.id].append(word)
    focus = defaultdict(list)
    for element in elements:
        if element.kind in (KIND_FACE, KIND_GRAPHIC):
            for frame, box in element.boxes.items():
                focus[frame].append((box, element.label))
    for words in blocks.values():
        label = " ".join(word.label for word in sorted(words, key=lambda word: word.id))
        nominal = set().union(*(word.boxes.keys() | word.unstable for word in words))
        first, last = min(nominal), max(nominal)
        issues = defaultdict(list)
        readable = []
        for frame in sorted(set.intersection(*(set(word.boxes) for word in words))):
            if any(frame in word.unstable or (word.visible or {}).get(frame, 1) < READABLE_VISIBLE_FRACTION
                   for word in words):
                continue
            boxes = [word.boxes[frame] for word in words]
            if height:
                center = (min(box[1] for box in boxes) + max(box[3] for box in boxes)) / (2 * height)
                if not READING_BAND[0] <= center <= READING_BAND[1]:
                    issues["queda fuera de la franja de lectura"].append(frame)
            conflicts = {name for obstacle, name in focus.get(frame, ())
                         if any(_area(_intersection(box, obstacle)) for box in boxes)}
            for name in conflicts:
                issues[f"coincide con «{name}»"].append(frame)
            if not conflicts:
                readable.append(frame)
        frames = max((stop - start + 1 for start, stop in visibility_runs(readable)), default=0)
        problems = tuple(f"{reason} {_span(run, fps)}" for reason, affected in issues.items()
                         for run in _long_runs(affected, fps))
        yield ReadingWindow(label, first / fps, (last + 1) / fps, frames / fps, problems)


def check_reading_band(layout):
    """Assess reading position separately from the platform safe zones."""
    width, height = layout.size
    if width >= height:
        return CheckResult("Lectura", OK, "La franja se aplica solo a reels verticales.")
    details, problems = [], []
    for window in reading_windows(layout.elements, layout.fps, height):
        details.append(window.detail)
        reasons = list(window.problems)
        if window.useful < minimum_reading_seconds(window.label):
            reasons.append("verificá si se lee el grupo entero sin pausar")
        if reasons:
            problems.append(f"{window.detail}. {', '.join(reasons)}.")
    return _result("Lectura", WARNING, problems, "\n".join(details) or "Sin texto superpuesto.")


def check_layout(reel_path, layout_path=None, reel_size=None):
    """Todos los chequeos del layout. Sin layout, una sola línea informativa con lo que no se controló."""
    path = layout_path or layout_path_for(reel_path)
    if not os.path.exists(path):
        return [CheckResult("Layout", INFO, f"sin «{os.path.basename(path)}»: no se controlaron bordes, textos encimados, "
                                             f"zonas de Instagram ni la cara (el motor kinético lo escribe; con otros "
                                             f"estilos, revisalos en la hoja de cuadros)")]
    try:
        layout = load_layout(path)
    except ValueError as error:
        return [CheckResult("Layout", ERROR, f"no pude leer el layout: {error}")]
    results = []
    if reel_size and tuple(reel_size) != layout.size:
        results.append(CheckResult("Layout", WARNING, f"el layout es de {layout.size[0]}×{layout.size[1]} y el reel de "
                                                       f"{reel_size[0]}×{reel_size[1]}: quizás es de otra versión"))
    return results + [check_out_of_frame(layout), check_overlapping_texts(layout), check_instagram_zones(layout),
                      check_face_cover(layout), check_legibility(layout), check_graphic_scenes(layout),
                      check_word_gaps(layout), check_reading_band(layout)]
