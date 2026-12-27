"""Graphics: they must read on a phone and at least one must be a big scene. Whether illustrations exist at all is
checked by "Capas" (editorial_checks.check_kinetic_layers), with the same definition of illustration."""
from ..constants import (BIG_SCENE_ERROR_MIN_SECONDS, BIG_SCENE_MIN_AREA_SHARE, BIG_SCENE_WARN_MIN_SECONDS,
                         MIN_ILLUSTRATION_SIDE_PX, SMALL_ILLUSTRATION_ERROR_SHARE)
from ..measures import illustrations_of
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


@rule("graphics.no-full-screen-scene", "ninguna escena grande a pantalla completa", needs_layout=True, layer=GRAPHICS_LAYER)
def check_big_scene(context):
    if context.duration < BIG_SCENE_WARN_MIN_SECONDS:
        return []
    illustrations = illustrations_of(context.elements)
    if any(item.peak_area_share >= BIG_SCENE_MIN_AREA_SHARE for item in illustrations):
        return []
    biggest = max((item.peak_area_share for item in illustrations), default=0.0)
    severity = ERROR if context.duration >= BIG_SCENE_ERROR_MIN_SECONDS else WARNING
    return [Finding("graphics.no-full-screen-scene", severity,
                    f"ningún gráfico ocupa al menos el {BIG_SCENE_MIN_AREA_SHARE:.0%} del cuadro (el mayor ocupa el "
                    f"{biggest:.1%}): el reel de {context.duration:.0f} s no tiene una escena que rompa con la cara",
                    "mostrá la transformación en un plano de BlenderShot o una demostración autorizada "
                    "con InsertScene a pantalla completa en la frase clave.")]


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


@rule("graphics.hold", "continuidad de la acción gráfica", needs_layout=True)
def check_graphic_holds(context):
    """Compare against the last meaningful change, ignoring small oscillations and captions."""
    from ..constants import MAX_GRAPHIC_HOLD_SECONDS, MIN_GRAPHIC_CHANGE_SHARE
    from ..measures import is_illustration
    if not context.reel_preferences or not context.reel_preferences.dynamic:
        return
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
