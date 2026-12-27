"""Turn the producer's physical page into three fields, then let the same pencil check them."""

from math import radians
from mathutils import Vector
from direccion import view, obj, show, clean_curves
from escena import key, stage
from puesta import finish
from actors import hand, oval
from seleccion import choose
from consulta import TRACE_FRAMES, field_stroke, hide_separators, stroke_path


def form():
    """Continue the blue sleeve and the pencil from the customer shot across the cut."""
    scene = choose()
    sheet = obj("Respuesta del productor")
    pen = obj("Lápiz del productor")
    envelope = obj("Envío · E2")
    sheet.animation_data_clear()
    envelope.animation_data_clear()
    hide_separators(scene)
    # Only the entrance changes. Keep the approved pen motion for the actual checks.
    for curve in pen.animation_data.action.fcurves:
        for marker in list(curve.keyframe_points)[::-1]:
            if marker.co.x < 59:
                curve.keyframe_points.remove(marker, fast=True)
        curve.update()
    stage(
        envelope,
        [
            (1, (0.216, 0.027, -1.974), (-17, 0, -4), 1.184),
            (14, (0.139, 0.113, -1.426), (-12, -2, -1), 1.168),
            (33, (0.033, 0.134, -0.868), (-7, -3, 6), 1.169),
            (50, (-0.126, 0.127, 0.223), (-4, -1, 7), 1.213),
            (59, (-0.196, 0.094, 0.374), (-5, 1, 4), 1.237),
            (89, (-0.235, 0, 0.359), (-4, -3, 10), 1.255),
            (106, (-0.3, -0.113, 0.426), (-2, -5, 14), 1.274),
            (113, (-0.349, -0.351, 0.548), (0, -6, 16), 1.359),
        ],
    )
    for frame, height in [(1, 2.447), (14, 1.963), (33, 1.405), (50, 0.536), (59, 0.345)]:
        key(sheet, "location", frame, (0, -0.019, height))
        key(sheet, "scale", frame, (1, 1, 1))
    # Ink is left at the real moving point of contact instead of appearing all at once.
    for index, (start, stop) in enumerate(TRACE_FRAMES):
        beginning, tip, height = stroke_path(index)
        guide = field_stroke(sheet, index, guide=True)
        show(guide, 1, stop - 1)
        mark = field_stroke(sheet, index)
        show(mark, start)
        if start > 1:
            key(pen, "location", start - 3, (beginning + 0.082, -0.467, height + 0.172))
        for number in range(start, stop + 1):
            fraction = (number - start) / (stop - start)
            amount = fraction * fraction * (3 - 2 * fraction)
            key(mark.data, "bevel_factor_end", number, amount)
            key(pen, "location", number, (beginning + (tip - beginning) * amount, -0.163, height))
        key(pen, "location", stop + 2, (tip + 0.036, -0.331, height + 0.075))
    for frame, amount, pitch in [
        (1, 0.662, 54),
        (12, 0.62, 49),
        (20, 0.609, 48),
        (30, 0.616, 46),
        (39, 0.618, 48),
        (46, 0.627, 45),
        (53, 0.683, 39),
        (59, 0.689, 41),
    ]:
        key(pen, "scale", frame, (amount,) * 3)
        key(pen, "rotation_euler", frame, (radians(20), radians(pitch), radians(-13)))
    key(pen, "location", 53, (0.352, -0.581, 0.849))
    view(
        scene,
        [
            (1, (-0.126, 0.793, 1.837), 3.909, 1, 2),
            (10, (-0.126, 0.511, 1.804), 4.589, 3, 5),
            (23, (-0.011, 0.231, 1.763), 4.902, 6, 4),
            (41, (-0.079, 0.078, 1.706), 5.079, 7, 5),
            (55, (0.052, -0.109, 1.493), 6.223, 1, 6),
            (72, (0.063, -0.145, 1.451), 6.013, -2, 5),
            (88, (0.063, -0.198, 1.364), 5.793, 2, 4),
            (103, (0.023, -0.148, 1.403), 5.985, 7, 6),
            (113, (-0.11, -0.117, 1.615), 6.35, 8, 5),
        ],
    )
    hold_pencil(scene, sheet, pen)
    return scene


def hold_pencil(scene, sheet, pen):
    """Keep the producer's distinctive cuff attached on both sides of the edit."""
    grip = hand("El productor marca los datos", finish("cb8058", 0.065), mirror=-1)
    grip.parent = sheet
    oval("Puño blanco", (-0.217, 0.014, 0), (0.113, 0.159, 0.145), finish("fff1d8"), grip)
    oval("Manga del asesor", (-1.521, 0.004, 0.006), (1.308, 0.277, 0.273), finish("203865"), grip)
    oval("Remate de la manga", (-0.45, 0.004, 0.006), (0.277, 0.18, 0.167), finish("203865"), grip)
    clean_curves()
    for number in range(1, scene.frame_end + 1):
        scene.frame_set(number)
        center = pen.matrix_local @ Vector((0, 0, 0.838))
        key(grip, "location", number, center + Vector((0.121, -0.036, -0.012)))
        key(grip, "scale", number, (1.344,) * 3)
        key(grip, "rotation_euler", number, (radians(-41), radians(-9), radians(183)))


def signed_quote():
    """Carry the decision back to the same person when the client asks for a price."""
    from relevo import quotation

    scene = quotation()
    sheet = obj("Presupuesto en preparación")
    pen = obj("Lápiz del productor")
    pen.scale = (0.627,) * 3
    for curve in pen.animation_data.action.fcurves:
        if curve.data_path == "rotation_euler" and curve.array_index == 1:
            for point in curve.keyframe_points:
                point.co.y += radians(7)
    for frame, rot in [(1, 56), (7, 64), (11, 65)]:
        key(pen, "rotation_euler", frame, (radians(20), radians(rot), radians(-17)))
    for frame, point in [
        (4, (1.061, -0.545, 0.077)),
        (7, (0.634, -0.214, 0.084)),
        (9, (0.322, -0.205, -0.019)),
        (11, (-0.776, -0.379, -0.39)),
    ]:
        key(pen, "location", frame, point)
    hold_pencil(scene, sheet, pen)
    return scene
