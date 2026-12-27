"""The same frame becomes a drivable ribbon. Both branches display the copy at the clock strike."""

from math import radians, sin, pi, atan2
from mathutils import Matrix, Vector
from direccion import key, obj, relative, size_at, show, view, wheels
from proyeccion import playback, publishing, to_clock, to_network
from respuesta import enquiry


def route():
    scene = playback()
    scene.frame_end = 86
    phone = obj("Reproducción · P1")
    car = obj("Coupé · granate")
    strip = obj("Proyección en el espacio")
    relative(
        phone,
        [
            (1, (0.726, -0.336, -0.21), (9, 12, 12), 1.025),
            (17, (0.569, -0.213, -0.135), (2, 10, 3), 1.055),
            (32, (0.055, 0, 0), (1, 1, 0), 1.018),
            (61, (-0.013, 0.001, 0.066), (0, -1, -1), 1),
            (86, (-0.036, 0.072, 0.117), (-2, 2, -4), 1.023),
        ],
    )
    for index, word in enumerate(("¿Retirás", "un usado", "el viernes?")):
        start = 15 + index * 5
        size_at(obj(word), [(1, 0.001), (start, 0.001), (start + 6, 1.026), (start + 9, 1)])
        show(obj(word), start + 1)
    play = next(
        part for part in phone.children_recursive if part.name.startswith("Reproducción") and part.type == "MESH"
    )
    play.name = "Botón del ejemplo"
    size_at(play, [(1, 2.77), (12, 3.087), (17, 0.761), (22, 1.007), (86, 1)])
    # Extend the strip from the bottom edge of the screen before the first wheel touches it.
    rest = Vector((-0.56, -0.135, 1.523))
    for frame, factor in [(1, 0.0001), (12, 0.0001), (19, 0.19), (32, 0.65), (46, 1)]:
        key(strip, "location", frame, rest * (1 - factor))
        key(strip, "scale", frame, (factor,) * 3)
    for frame, t, size in [
        (1, 0.031, 0.0001),
        (23, 0.031, 0.0001),
        (27, 0.042, 0.238),
        (34, 0.098, 0.359),
        (44, 0.213, 0.444),
        (58, 0.345, 0.511),
        (72, 0.464, 0.552),
        (80, 0.539, 0.587),
        (86, 0.609, 0.621),
    ]:
        point = (-0.56 + 0.33 * t + 2.866 * t * t, -0.135 - 5.46 * t, 1.523 - 0.797 * (1 - (1 - t) ** 3))
        slope = atan2(2.391 * (1 - t) ** 2, 5.46)
        angle = atan2(-5.46, 0.33 + 5.732 * t)
        key(car, "location", frame, point)
        key(car, "rotation_euler", frame, (0, slope, angle))
        key(car, "scale", frame, (size,) * 3)
    wheels(car, [(24, 0), (32, 0.64), (46, 2.13), (71, 5.08), (86, 7.58)])
    view(
        scene,
        [
            (1, (0.011, -0.11, 2.376), 4.055, 11, 8),
            (14, (-0.018, -0.47, 2.387), 4.625, 6, 11),
            (29, (-0.156, -1.065, 2.326), 5.305, -4, 15),
            (47, (-0.114, -1.354, 2.296), 5.51, -5, 18),
            (69, (0.025, -1.674, 2.187), 5.846, -7, 17),
            (86, (0.437, -1.952, 2.204), 6.857, -7, 16),
        ],
    )
    return scene


def flip_clock(clock, beat):
    for part in list(clock.children_recursive):
        if not part.name.startswith("Hojas de cifras"):
            continue
        earlier = part.copy()
        earlier.data = part.data.copy()
        earlier.data.body = {"10": "09", "00": "59"}[part.data.body]
        earlier.name = "Minutos · " + earlier.data.body
        part.users_collection[0].objects.link(earlier)
        show(earlier, 1, beat - 1)
        show(part, beat)
        for item, frame, tilt in [
            (earlier, beat - 4, 90),
            (earlier, beat - 1, 157),
            (part, beat, 19),
            (part, beat + 2, 96),
            (part, beat + 4, 90),
        ]:
            key(item, "rotation_euler", frame, (radians(tilt), 0, 0))


def travel(car, path, start, end, sizes, initial=0, finish=1):
    """Roll the local X axis along the same space curve as the film, keeping the wheels on its front face."""
    car["avance_desde"] = start
    car["avance_hasta"] = end
    car.rotation_mode = "QUATERNION"
    previous = None
    previous_turn = None
    distance = 0
    rolls = []
    for frame in range(start, end + 1):
        fraction = (frame - start) / (end - start)
        progress = initial + (finish - initial) * fraction
        location = Vector(path(progress))
        forward = (Vector(path(min(progress + 0.001, 1))) - Vector(path(max(progress - 0.001, 0)))).normalized()
        axle = Vector((0, -1, 0)).cross(forward).normalized()
        up = forward.cross(axle).normalized()
        turn = Matrix((forward, axle, up)).transposed().to_quaternion()
        if previous_turn is not None:
            turn.make_compatible(previous_turn)
        previous_turn = turn
        size = sizes(fraction)
        if previous is not None:
            distance += (location - previous).length / size
        previous = location
        rolls.append((frame, distance))
        key(car, "location", frame, location + Vector((0, -0.072, 0)))
        key(car, "rotation_quaternion", frame, turn)
        key(car, "scale", frame, (size,) * 3)
    wheels(car, rolls)


def twin_release():
    scene = publishing()
    scene.frame_end = 81
    clock = obj("Hora de publicación · H2")
    flip_clock(clock, 68)
    original = next(
        item for item in scene.objects if item.name.startswith("Coupé · granate") and not item.parent
    )
    travel(original, to_clock, 1, 52, lambda portion: 0.425 - 0.163 * portion, initial=0.12)
    key(original, "scale", 55, (0.0001,) * 3)
    for sign, code in ((-1, "I1"), (1, "F1")):
        branch = obj("Destino " + code)
        mark = next(
            item
            for item in branch.children
            if item.type == "EMPTY" and item.name.startswith(("Instagram", "Facebook"))
        )
        clip = next(item for item in branch.children if item.name.startswith("Coupé · granate"))
        for frame, factor in [(1, 0.001), (19, 0.001), (29, 0.499), (40, 1.015), (45, 1)]:
            key(branch, "location", frame, (0, 0, 1.78 * (1 - factor)))
            key(branch, "scale", frame, (factor,) * 3)
        mark.location.y = -0.824
        relative(
            mark,
            [
                (1, (0, 0, -0.16), (0, 0, sign * 58), 0.42),
                (27, (0, 0, -0.16), (0, 0, sign * 58), 0.42),
                (42, (0, 0.015, 0), (0, sign * 3, -sign * 11), 1.01),
                (58, (0, 0, 0), (0, 0, 0), 1),
                (70, (0, 0, 0.008), (0, -sign * 3, sign * 7), 0.971),
                (76, (0, -0.043, 0.055), (0, -sign * 4, sign * 6), 1.037),
                (81, (0, 0, 0.059), (0, -sign * 5, sign * 5), 1),
            ],
        )
        # Once both lanes have opened, the copies emerge from behind the clock.
        # The emblems receive them just as the last flap locks into place.
        key(clip, "scale", 47, (0.0001,) * 3)
        travel(
            clip,
            lambda progress: to_network(progress, sign),
            48,
            72,
            lambda portion: 0.206 + 0.083 * sin(portion * pi * 0.8),
            initial=0.055,
        )
        key(clip, "scale", 76, (0.0001,) * 3)
    view(
        scene,
        [
            (1, (-0.475, -0.55, 0.889), 5.8, -10, 13),
            (17, (-0.276, -0.67, 1.187), 5.438, -8, 11),
            (34, (0.024, -0.454, 2.302), 6.819, -2, 8),
            (46, (0.039, -0.31, 2.688), 6.411, 4, 9),
            (63, (0, -0.351, 2.769), 6.308, 5, 8),
            (68, (0.013, -0.482, 2.718), 6.106, 3, 7),
            (81, (0.028, -0.414, 2.996), 6.58, 0, 6),
        ],
    )
    return scene


def incoming():
    scene = enquiry()
    scene.frame_end = 45
    plane = obj("Bisagras · avión de papel")
    phone = obj("Reproducción · P1")
    mark = obj("WhatsApp · Esmalte")
    # Preserve the original approved fold. Its folded segment is the material of this response.
    for curve in plane.animation_data.action.fcurves:
        for point in curve.keyframe_points:
            point.co.x -= 56
            point.handle_left.x -= 56
            point.handle_right.x -= 56
    for part in plane.children:
        part.animation_data_clear()
        part.hide_render = False
    relative(
        plane,
        [
            (1, (-3.719, 0.111, -1.459), (-18, 8, 6), 0.472),
            (9, (-1.361, -0.099, -0.915), (-8, -7, -8), 0.817),
            (19, (-0.175, -0.112, -0.111), (-2, -1, -3), 1.035),
            (25, (0, 0, 0), (0, 0, 0), 1),
            (31, (0.042, 0.299, 0.357), (24, 15, 27), 0.397),
            (35, (0.094, 0.561, 0.488), (36, 49, 45), 0.001),
        ],
    )
    relative(
        phone,
        [
            (1, (-0.207, 0.097, -0.008), (3, -6, 23), 0.947),
            (13, (-0.04, 0.013, 0.042), (2, -2, 5), 1),
            (25, (0, 0, 0), (0, 0, 0), 1),
            (34, (-0.032, 0.101, 0.035), (-7, -3, -6), 0.997),
            (45, (-0.225, -0.112, 0.099), (-3, -8, -3), 1.026),
        ],
    )
    relative(
        mark,
        [
            (1, (-0.722, 0.258, 0.519), (1, -17, -63), 0.59),
            (9, (-0.11, 0, 0.126), (0, -5, 6), 1),
            (25, (0, 0, 0), (0, 0, 0), 1),
            (45, (0.092, 0.052, -0.069), (0, 7, 2), 0.912),
        ],
    )
    for index, part in enumerate(
        sorted(
            [item for item in scene.objects if item.name.startswith("Trayectoria del papel")],
            key=lambda item: item.name,
        )
    ):
        show(part, max(1, round(index * 0.522) + 1), min(43, round(index * 0.522) + 19))
    for index, part in enumerate([item for item in scene.objects if item.name.startswith("Mensaje recibido")]):
        size_at(part, [(1, 0), (26 + index * 2, 0), (30 + index * 2, 1.12), (33 + index * 2, 1.0)])
    view(
        scene,
        [
            (1, (-0.116, -0.199, 2.074), 6.66, 12, 6),
            (12, (0, -0.232, 2.116), 6.304, 8, 4),
            (25, (0.092, -0.225, 2.231), 6.203, 4, 3),
            (35, (0.087, -0.315, 2.279), 6.017, 1, 1),
            (45, (0.009, -0.285, 2.26), 5.946, -3, 2),
        ],
    )
    return scene
