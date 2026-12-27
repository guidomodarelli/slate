"""An incoming, clearly simulated car quote request. Use the real creases of the approved E2 plane."""

import bpy
from mathutils import Matrix
from puesta import LIBRARY, disk, finish, lens, line, place, prop, set_up, studio, type_line
from proyeccion import handset


def airplane(scene, point, size):
    """Append E2's rig and paper with its native hinges. Keep its fold animation independent of the flight."""
    source = LIBRARY / "escenas/envio/envio.blend"
    with bpy.data.libraries.load(str(source), link=False) as (available, selection):
        selection.objects = ["Carta · avión"]
    (paper,) = selection.objects
    rig = paper.parent
    rig.parent = None
    rig.matrix_parent_inverse.identity()
    scene.collection.objects.link(rig)
    scene.collection.objects.link(paper)
    action = rig.animation_data.action
    for curve in list(action.fcurves):
        if not curve.data_path.startswith("pose."):
            action.fcurves.remove(curve)
    rig.location = point
    rig.rotation_mode = "XYZ"
    rig.rotation_euler = (
        Matrix(((-0.404, -0.64, 1.087), (0.968, -0.889, -0.163), (0.809, 0.745, 0.739)))
        .to_quaternion()
        .to_euler()
    )
    rig.scale = (size,) * 3
    scene.frame_end = 75
    scene.frame_set(61)
    return rig


def enquiry():
    scene, phone = set_up("P1", "oficina")
    place(phone, (0.68, 0.08, 2.29), (-8, 12, -14), 1.468)
    screen = handset(phone)
    chalk = finish("fff7e9", 0.54)
    mint = finish("44ffb0", 0.5)
    type_line("EJEMPLO", (0, -0.234, 1.156), 0.636, mint, screen, "anton", 0.008, 0.001)
    type_line("¿Me", (0, -0.237, 0.254), 0.745, chalk, screen, "bricolagegrotesque", 0.006, 0.001)
    type_line("cotizás?", (0, -0.237, -0.066), 1.216, chalk, screen, "bricolagegrotesque", 0.006, 0.001)
    prop("A2", (0, -0.384, 0.535), 0.223, (0, -1, -20), screen)
    for index in range(2):
        x = 0.361 + 0.124 * index
        line(
            "Mensaje recibido",
            [(x, -0.236, -1.054), (x + 0.052, -0.236, -1.105), (x + 0.162, -0.236, -0.994)],
            0.018,
            mint,
            screen,
            smooth=False,
        )
    prop("W1", (-1.087, -0.275, 3.691), 0.66, (0, -12, 15))
    airplane(scene, (0.315, -1.072, 1.337), 0.962)
    points = [
        (-3.5, -0.28, -1.302),
        (-2.67, -0.452, -1.18),
        (-1.625, -0.544, -1.03),
        (-1.15, -0.575, -0.612),
        (-1.496, -0.59, -0.486),
        (-1.675, -0.63, -0.874),
        (-1.209, -0.677, -1.012),
        (-0.832, -0.682, -0.745),
        (-0.842, -0.719, -0.25),
        (-1.205, -0.738, 0.086),
    ]
    from mathutils import Vector
    from mathutils.geometry import interpolate_bezier

    controls = [Vector(item) for item in points]
    path = []
    for index in range(len(controls) - 1):
        first, last = controls[index : index + 2]
        start = first + (last - controls[max(index - 1, 0)]) / 6
        stop = last - (controls[min(index + 2, len(controls) - 1)] - first) / 6
        path.extend(interpolate_bezier(first, start, stop, last, 32))
    previous = path[0]
    for item in path:
        if (item - previous).length > 0.125:
            disk("Trayectoria del papel", item, 0.023, 0.025, chalk)
            previous = item
    lens(scene, (0.003, -0.091, 2.069), 5.411, 4, 3, 60)
    studio(scene)
    return scene
