"""El mensaje entra junto al hombro. Un reloj acciona las dos salidas a la vez."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from escena import bpy, camera_at, key, prepare, radians, save, selected, stage


def mensaje():
    scene, logo = prepare("W1", 28, True)
    camera_at(scene, [(1, (0, 0, 2.1), 6.2, 0, 0.63), (28, (0, 0, 2.1), 6.2, 0, 0.27)])
    stage(
        logo,
        [
            (1, (0.967, -0.231, 3.308), (-18, -17, 72), 0.156),
            (5, (0.831, -0.047, 2.985), (-9, -8, -20), 0.366),
            (10, (0.87, 0.05, 2.764), (-5, 3, 9), 0.322),
            (18, (0.834, -0.052, 2.713), (-8, 5, 15), 0.352),
            (23, (0.874, -0.063, 2.879), (-9, -5, 9), 0.362),
            (28, (0.987, -0.192, 3.455), (11, -38, -73), 0.095),
        ],
    )
    save(scene, "contacto")


def cuentas():
    scene, clock = prepare("H2", 81)
    first = selected("I1")
    second = selected("F1")
    camera_at(
        scene,
        [
            (1, (0, 0, 2.01), 5.34, 20, 0.87),
            (14, (0, 0, 2.33), 6.2, 7, 0.91),
            (34, (0, 0, 2.83), 7.36, -10, 1.02),
            (55, (0, 0, 2.75), 6.98, -2, 0.82),
            (66, (0, 0, 2.48), 6.81, 4, 0.62),
            (76, (0, 0, 2.22), 6.37, 8, 0.57),
            (81, (0, 0, 2.24), 6.06, 9, 0.54),
        ],
    )
    # El primer plano empieza en el instante de publicación y el retroceso descubre los canales.
    stage(
        clock,
        [
            (1, (-0.065, -0.27, 2.05), (7, -9, -19), 0.842),
            (8, (0.03, -0.05, 2.32), (-8, 4, 14), 0.78),
            (15, (0, 0.04, 2.45), (-6, 2, 2), 0.858),
            (30, (0, 0.14, 1.51), (-6, 3, -11), 0.72),
            (45, (0, -0.05, 1.21), (-9, -3, 4), 0.698),
            (62, (0, -0.06, 1.2), (-4, -1, 7), 0.735),
            (70, (-0.04, -0.33, 1.24), (-6, 1, -3), 0.817),
            (78, (0, -0.17, 1.286), (-4, 2, -7), 0.804),
            (81, (0, -0.18, 1.31), (-3, 3, -9), 0.795),
        ],
    )
    for sign, logo, offset in ((-1, first, 0), (1, second, 4)):
        stage(
            logo,
            [
                (1, (0, 0.812, 2.22), (0, 0, 0), 0.001),
                (12 + offset, (sign * 0.18, 0.847, 2.42), (0, 0, 0), 0.11),
                (21 + offset, (sign * 0.43, 0.86, 3.44), (-6, 32 * sign, 65 * sign), 0.416),
                (33 + offset, (sign * 1.012, 0.21, 4.79), (-10, 15 * sign, 11 * sign), 0.528),
                (43 + offset, (sign * 0.947, -0.32, 4.07), (-4, -8 * sign, -30 * sign), 0.578),
                (55, (sign * 0.987, -0.13, 4.011), (-3, -4 * sign, 3 * sign), 0.552),
                (64, (sign * 0.857, 0.24, 3.87), (-2, 4 * sign, 18 * sign), 0.466),
                (70, (sign * 0.889, -0.29, 3.486), (-6, -6 * sign, -14 * sign), 0.605),
                (76, (sign * 0.856, -0.04, 3.38), (-6, -3 * sign, -8 * sign), 0.511),
                (81, (sign * 0.861, 0.03, 3.35), (-3, -1 * sign, 5 * sign), 0.492),
            ],
        )
    for part in clock.children_recursive:
        if part.name.startswith("Hojas de cifras") and part.data.body == "00":
            for frame, number in [(1, "58"), (7, "59"), (67, "00")]:
                replica = part.copy()
                replica.data = part.data.copy()
                replica.data.body = number
                part.users_collection[0].objects.link(replica)
                replica.name = "Minutos · " + number
                for moment, visible, angle in [
                    (1, frame == 1, 0),
                    (max(1, frame - 1), False, 86),
                    (frame, True, 0 if frame == 1 else -75),
                    (frame + 3, True, 0),
                ]:
                    key(replica, "hide_render", moment, not visible)
                    key(replica, "rotation_euler", moment, (radians(90 + angle), 0, 0))
                if frame != 67:
                    stop = 7 if frame == 1 else 67
                    key(replica, "rotation_euler", stop - 3, (radians(90), 0, 0))
                    key(replica, "rotation_euler", stop - 1, (radians(155), 0, 0))
                    key(replica, "hide_render", stop, True)
            part.hide_render = True
        if part.name.startswith("Hojas de cifras") and part.data.body == "10":
            earlier = part.copy()
            earlier.data = part.data.copy()
            earlier.data.body = "09"
            part.users_collection[0].objects.link(earlier)
            key(earlier, "hide_render", 1, False)
            key(earlier, "rotation_euler", 64, (radians(90), 0, 0))
            key(earlier, "rotation_euler", 66, (radians(155), 0, 0))
            key(earlier, "hide_render", 67, True)
            key(part, "hide_render", 1, True)
            key(part, "hide_render", 67, False)
            key(part, "rotation_euler", 67, (radians(18), 0, 0))
            key(part, "rotation_euler", 70, (radians(90), 0, 0))
    for name, color, energy in [
        ("Luz de fondo", (0.045, 0.185, 0.54), 620),
        ("Luz de recorte", (0.041, 0.432, 1.0), 731),
        ("Borde posterior", (1.0, 0.596, 0.164), 964),
    ]:
        data = bpy.data.objects[name].data
        data.color = color
        data.energy = energy
    back = bpy.data.objects["Luz de fondo"].data
    for frame, value in [(1, 433), (46, 730), (63, 526), (69, 1680), (77, 682)]:
        key(back, "energy", frame, value)
    save(scene, "publicacion")


if sys.argv[-1] != "reloj":
    mensaje()
if sys.argv[-1] != "mensaje":
    cuentas()
