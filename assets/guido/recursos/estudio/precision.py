"""Acting variants that reuse the meshes and clarify individual gestures."""

from consulta import TRACE_FRAMES
from direccion import obj, size_at, view, show, clean_curves
import bpy


def field_names(scene):
    """Draw the label with the stroke. Keep the check mark for the spoken selection."""
    scene.frame_set(scene.frame_end)
    for word, (_, stop) in zip(("MARCA", "MODELO", "AÑO"), TRACE_FRAMES, strict=True):
        label = obj(word)
        label.animation_data_clear()
        show(label, stop - 2)
        size_at(label, [(1, 0.0001), (stop - 3, 0.001), (stop + 2, 1.025), (stop + 5, 1)])
    clean_curves()
    return scene


def pickup(scene):
    """The pickup date on the car listing explains why insurance is needed."""
    day = obj("VIERNES")
    scene.frame_set(112)
    day.data.body = "RETIRO · VIERNES"
    bpy.context.view_layer.update()
    day.data.size *= 1.312 / day.dimensions.x
    day.location.x -= 0.053
    stripe = obj("Marca de la fecha")
    stripe.location.x -= 0.053
    for point in stripe.data.vertices:
        point.co.x *= 1.19
    return scene


def overhead(scene):
    """Track the arc from above so the roof is recognizable before the clock enters."""
    view(
        scene,
        [
            (1, (-0.588, -0.664, 0.72), 5.873, 8, -7),
            (17, (-0.315, -0.65, 1.183), 5.728, 7, -4),
            (34, (0.024, -0.454, 2.302), 6.819, 0.5, 4),
            (46, (0.039, -0.31, 2.688), 6.411, 4, 9),
            (63, (0, -0.351, 2.769), 6.308, 5, 8),
            (68, (0.013, -0.482, 2.718), 6.106, 3, 7),
            (81, (0.028, -0.414, 2.996), 6.58, 0, 6),
        ],
    )
    clean_curves()
    return scene


def retime(scene, scale, first, frames):
    """Preserve Bézier slopes and synchronize all actions, including shared animation data."""
    for action in bpy.data.actions:
        for curve in action.fcurves:
            for point in curve.keyframe_points:
                left, center, right = point.handle_left.x, point.co.x, point.handle_right.x
                point.co.x = 1 + (center - first) * scale
                point.handle_left.x = 1 + (left - first) * scale
                point.handle_right.x = 1 + (right - first) * scale
            curve.update()
    scene.frame_end = frames
    return scene


def script_handoff(scene):
    return retime(scene, 54 / 37, 1, 55)


def editor_cut(scene):
    return retime(scene, 1, 18, 41)


VARIANTS = {
    "retiro-viernes": ("consulta-presencial", pickup),
    "datos-escritos": ("hoja-del-asesor", field_names),
    "guion-entregado": ("lista-guion", script_handoff),
    "vista-doble": ("dos-salidas", overhead),
    "corte-rapido": ("corte-directo", editor_cut),
}
