"""Check readability and the scale of a visual demonstration, with or without the presenter."""
from layout_checks import visibility_runs
from reel_contracts import KIND_FACE, KIND_TEXT

from thresholds import MIN_WORD_HOLD_SECONDS
from ..constants import (DRIFT_ENTRY_SECONDS, DRIFT_EXIT_SECONDS, DRIFT_MIN_TRAVEL_SHARE, DRIFT_MIN_REVERSALS,
                         BIG_SCENE_ERROR_MIN_SECONDS, BIG_SCENE_MIN_AREA_SHARE, BIG_SCENE_WARN_MIN_SECONDS,
                         MIN_ILLUSTRATION_SIDE_PX, SMALL_ILLUSTRATION_ERROR_SHARE)
from ..direction import opening_motion
from ..measures import illustrations_of, is_illustration
from ..model import GRAPHICS_LAYER, ERROR, WARNING, Finding, rule, span_text


@rule("graphics.too-small", "ilustraciones demasiado chicas para el celu", needs_layout=True)
def check_small_illustrations(context):
    illustrations = illustrations_of(context.elements)
    small = [item for item in illustrations if item.longest_side < MIN_ILLUSTRATION_SIDE_PX]
    if not small:
        return []
    share = len(small) / len(illustrations)
    severity = ERROR if share >= SMALL_ILLUSTRATION_ERROR_SHARE else WARNING
    spans = [item.seconds(context.fps) for item in small]
    biggest = max(item.longest_side for item in small)
    return [Finding("graphics.too-small", severity,
                    f"{len(small)} de {len(illustrations)} ilustraciones miden menos de {MIN_ILLUSTRATION_SIDE_PX} px de "
                    f"lado mayor (la más grande de ellas, {biggest} px; a tamaño celu, un tercio): {span_text(spans)}",
                    f"agrandalas a {MIN_ILLUSTRATION_SIDE_PX} px o más. Si compiten con el título o el rostro, "
                    "usá un plano propio de Blender o una demostración a pantalla completa.", tuple(spans))]


def _action_with_presenter(context):
    """A readable intervention beside the main speaker can carry the explanation in the same shot."""
    primary = {frame: box for face in context.of_kind(KIND_FACE) for frame, box in face.boxes.items()
               if frame not in face.secondary_face_frames}
    if not primary:
        return False
    width, height = context.size
    for item in context.elements:
        if not is_illustration(item):
            continue
        visible = {}
        for frame in primary.keys() & item.boxes.keys():
            left, top, right, bottom = item.boxes[frame]
            if (not 0 <= left < right <= width or not 0 <= top < bottom <= height
                    or max(right - left, bottom - top) < MIN_ILLUSTRATION_SIDE_PX):
                continue
            face_left, face_top, face_right, face_bottom = primary[frame]
            if right <= face_left or bottom <= face_top or left >= face_right or top >= face_bottom:
                visible[frame] = item.boxes[frame]
        for start, end in visibility_runs(visible):
            if end + 1 - start >= context.fps * MIN_WORD_HOLD_SECONDS:
                if opening_motion([[visible[frame] for frame in range(start, end + 1)]]):
                    return True
    return False


@rule("graphics.no-full-screen-scene", "escala de la demostración visual", needs_layout=True, layer=GRAPHICS_LAYER)
def check_big_scene(context):
    if context.duration < BIG_SCENE_WARN_MIN_SECONDS:
        return []
    illustrations = illustrations_of(context.elements)
    if any(item.peak_area_share >= BIG_SCENE_MIN_AREA_SHARE for item in illustrations) or _action_with_presenter(context):
        return []
    biggest = max((item.peak_area_share for item in illustrations), default=0.0)
    severity = ERROR if context.duration >= BIG_SCENE_ERROR_MIN_SECONDS else WARNING
    return [Finding("graphics.no-full-screen-scene", severity,
                    f"El mayor gráfico ocupa el {biggest:.1%} del cuadro. Falta una acción legible junto a quien habla "
                    f"o una demostración de al menos el {BIG_SCENE_MIN_AREA_SHARE:.0%}.",
                    "Mostrá el cambio junto al gesto sin tapar la cara, en plano dividido o en un plano propio.")]


@rule("graphics.repeated-background", "variedad de escenas gráficas", needs_layout=True)
def check_background(context):
    spans = context.recurring_background
    if spans is None:
        yield Finding("graphics.repeated-background", WARNING, "No se pudieron comparar los fondos del video.",
                      "Revisá la lectura del MP4 y compará las escenas en las hojas del teléfono.")
    elif spans:
        yield Finding("graphics.repeated-background", WARNING,
                      f"Se repiten el fondo y el tamaño de los gráficos en {len(spans)} escenas gráficas. {span_text(spans)}",
                      "Compará la composición. Alterná una demostración, cámara o tipografía si cambia la idea. "
                      "Conservá la continuidad cuando muestre una misma acción.", spans)


@rule("graphics.stretched-edge", "borde estirado durante un movimiento", needs_layout=True)
def check_stretched_edge(context):
    spans = context.stretched_edges
    if spans is None:
        yield Finding("graphics.stretched-edge", WARNING, "No se pudieron leer las salidas de los planos de Blender.",
                      "Comprobá el MP4 y revisá a mano cada objeto cuando cruza el borde.")
    elif spans:
        yield Finding("graphics.stretched-edge", WARNING,
                      f"Posible borde estirado durante el movimiento en {span_text(spans)}.",
                      "Seguí el objeto hasta salir. Si se alarga, reencuadrá con la cámara de Blender y exportá el plano.",
                      spans)


def _cycles(placements, axis, threshold):
    """Count distinct reversals with hysteresis. Ignore tiny changes and one-way travel."""
    initial = placements[0]
    extreme, direction, reversals = initial[axis], 0, 0
    previous = initial[axis]
    for placement in placements[1:]:
        value = placement[axis]
        delta = value - extreme
        if delta * direction > 0:
            extreme = value
        elif abs(delta) >= threshold:
            if direction:
                reversals += 1
            direction = 1 if delta > 0 else -1
            extreme = value
        # A folding object can move back and forth on one axis without returning to its original pose.
        crossed = (previous - initial[axis]) * (value - initial[axis]) < 0
        if reversals >= DRIFT_MIN_REVERSALS and all(
                abs(current - origin) <= threshold or (index == axis and crossed)
                for index, (current, origin) in enumerate(zip(placement, initial))):
            return True
        previous = value
    return False


def _placement(box):
    left, top, right, bottom = box
    return ((left + right) / 2, (top + bottom) / 2, right - left, bottom - top)


@rule("graphics.drift", "oscilación repetida de un gráfico", needs_layout=True)
def check_graphic_drift(context):
    """A repeating movement can be meaningful, so let the reviewer decide from the exported shot."""
    threshold = context.size[0] * DRIFT_MIN_TRAVEL_SHARE
    for graphic in context.elements:
        if not is_illustration(graphic):
            continue
        for first, last in visibility_runs(graphic.boxes):
            start = first + round(context.fps * DRIFT_ENTRY_SECONDS)
            stop = last + 1 - round(context.fps * DRIFT_EXIT_SECONDS)
            if stop - start < DRIFT_MIN_REVERSALS + 2:
                continue
            placements = [_placement(graphic.boxes[frame]) for frame in range(start, stop)]
            if any(_cycles(placements, axis, threshold) for axis in range(len(placements[0]))):
                span = start / context.fps, stop / context.fps
                yield Finding("graphics.drift", WARNING,
                              f"«{graphic.label}» oscila de {span[0]:.2f} a {span[1]:.2f} s.",
                              "Revisá si cada vuelta demuestra algo. Si sobra, frená el objeto tras el gesto.",
                              (span,))


@rule("graphics.hold", "continuidad de la acción gráfica", needs_layout=True)
def check_graphic_holds(context):
    """Compare against the last meaningful change, ignoring small oscillations and captions."""
    from ..constants import GRAPHIC_HOLD_ERROR_SECONDS, MAX_GRAPHIC_HOLD_SECONDS, MIN_GRAPHIC_CHANGE_SHARE
    if not context.reel_preferences or not context.reel_preferences.dynamic:
        return
    if context.graphic_holds is not None:
        for start, stop in context.graphic_holds:
            length = round((stop - start) * context.fps)
            severity = ERROR if length >= GRAPHIC_HOLD_ERROR_SECONDS * context.fps else WARNING
            # A justified still needs visible text throughout. Keep the review warning.
            if any(rest.kind == "lectura" and rest.covers(start, stop) for rest in context.reel_preferences.rests):
                frames = range(round(start * context.fps), round(stop * context.fps))
                if any(not word.behind_person and all(frame in word.boxes for frame in frames)
                       for word in context.of_kind(KIND_TEXT)):
                    severity = WARNING
            yield Finding("graphics.hold", severity,
                          f"Recurso sin cambio visible de {start:.2f} a {stop:.2f} s.",
                          "Continuá el gesto, cambiá el foco o adelantá el siguiente paso sin acortar la lectura.",
                          ((start, stop),))
        return
    # Without video, positions can suggest a hold but cannot prove a freeze.
    frames = {}
    for element in context.elements:
        if is_illustration(element):
            for frame, box in element.boxes.items():
                frames.setdefault(frame, {})[element.id] = box
    threshold = context.size[0] * MIN_GRAPHIC_CHANGE_SHARE
    anchor, start, previous = {}, 0, -1
    for frame in [*sorted(frames), round(context.fps * context.duration)]:
        current = frames.get(frame, {})
        if (frame != previous + 1 or current.keys() != anchor.keys() or
                any(abs(left - right) >= threshold for key in current
                    for left, right in zip(current[key], anchor[key]))):
            if anchor and previous + 1 - start >= context.fps * MAX_GRAPHIC_HOLD_SECONDS:
                span = start / context.fps, (previous + 1) / context.fps
                yield Finding("graphics.hold", WARNING, f"Composición gráfica sostenida de {span[0]:.2f} a {span[1]:.2f} s.",
                              "Comprobá si cambia la acción interna o hace falta leer. Si sobra tiempo, mostrá el siguiente paso.", (span,))
            anchor, start = current, frame
        previous = frame
