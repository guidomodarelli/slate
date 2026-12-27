"""Continue the action after entry using native camera paths and physical prop animation."""

import sys
from pathlib import Path
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from focus import ACTOR, CLOCK, FACEBOOK, FOCUS, INSTAGRAM, PHONE, SCENES, WHATSAPP, key, place


def move_camera(scene, points):
    """Move through genuine depth around a point of interest with no 2D scaling."""
    camera = scene.camera
    target = scene.objects[FOCUS]
    scene.frame_set(1)
    origin, aim = camera.location.copy(), target.location.copy()
    camera.animation_data_clear()
    target.animation_data_clear()
    for frame, offset, target_offset in points:
        key(camera, "location", frame, origin + Vector(offset))
        key(target, "location", frame, aim + Vector(target_offset))


def publication(scene):
    # A staggered reveal gives the second account a beat of its own before the flap.
    place(scene, CLOCK, (1, (0, 0.25, 1.51), (-8, 0, -6), 0.70), (17, (0, -0.04, 1.47), (-5, 0, 0), 0.742))
    for name, sign, lag in ((INSTAGRAM, -1, 0), (FACEBOOK, 1, 5)):
        place(
            scene,
            name,
            (1, (0, 0.91, 1.49), (0, 0, 0), 0.001),
            (10 + lag, (0, 0.91, 1.49), (0, 0, 0), 0.001),
            (18 + lag, (sign * 0.28, 0.83, 1.93), (0, 11 * sign, 40 * sign), 0.34),
            (30 + lag, (sign * 0.78, 0.52, 3.61), (-6, 6 * sign, 24 * sign), 0.49),
            (43 + lag, (sign * 0.96, 0.09, 3.917), (-5, 2 * sign, 11 * sign), 0.524),
            (62 + lag, (sign * 1.001, -0.07, 3.951), (-4, 0, 2 * sign), 0.549),
            (81, (sign * 1.007, -0.09, 3.954), (-3, 0, -2 * sign), 0.553),
        )
    move_camera(
        scene,
        [
            (1, (-0.30, -0.36, 0.08), (0, 0, -0.05)),
            (38, (0, 0, 0), (0, 0, 0)),
            (62, (0.15, 0.08, 0.02), (0, 0, 0.02)),
            (81, (0.28, 0.30, -0.13), (0, 0, -0.025)),
        ],
    )


def vehicle(scene):
    """Follow the coupe's contour, keeping all four wheels seated."""
    camera, target = scene.camera, scene.objects[FOCUS]
    camera.animation_data_clear()
    target.animation_data_clear()
    for frame, position, aim in [
        (1, (0.84, -5.67, 3.47), (0.06, 0, 1.035)),
        (24, (0.14, -7.61, 3.16), (0.1, 0, 1.31)),
        (43, (-0.76, -8.16, 3.06), (0.09, 0, 1.36)),
        (61, (-1.85, -8.05, 2.83), (0.035, 0, 1.39)),
    ]:
        key(camera, "location", frame, position)
        key(target, "location", frame, aim)


def automatic(scene):
    # Rack attention from the hands of the clock to B3's face.
    move_camera(
        scene,
        [
            (1, (-0.76, 0.68, -0.11), (-0.18, 0, -0.10)),
            (26, (0, 0, 0), (0, 0, 0)),
            (58, (1.37, 0.22, 0.25), (0.16, 0, 0.12)),
        ],
    )
    place(
        scene,
        ACTOR,
        (1, (0.908, 0.126, 0.025), (0, 0, -19), 0.956),
        (27, (0.908, 0.126, 0.025), (0, 0, -23), 0.956),
        (55, (0.908, 0.126, 0.025), (0, 0, 3), 0.956),
    )


def networks(scene):
    place(
        scene,
        INSTAGRAM,
        (1, (0.06, 0.03, 2.23), (-5, -12, -34), 0.73),
        (9, (0, 0, 2.19), (-4, 0, 1), 0.93),
        (15, (-0.10, -0.06, 2.19), (-5, 1, 4), 0.89),
        (31, (-1.063, 0, 2.18), (-5, 0, 11), 0.634),
        (49, (-1.112, -0.13, 2.22), (-4, -1, -3), 0.672),
    )
    place(
        scene,
        FACEBOOK,
        (1, (0.05, 0.89, 2.19), (0, 0, -55), 0.001),
        (14, (0.05, 0.89, 2.19), (0, 0, -55), 0.001),
        (26, (0.684, 0.47, 2.18), (-2, 4, -25), 0.48),
        (37, (1.033, 0, 2.18), (-5, 0, -8), 0.648),
        (49, (1.087, -0.14, 2.22), (-4, 0, 2), 0.674),
    )


def handover(scene):
    place(
        scene,
        "Llave del auto · L2",
        (1, (0.731, 0.97, 1.18), (4, 28, 51), 0.001),
        (10, (0.712, -0.116, 2.112), (3, 18, 12), 0.4),
        (22, (0.832, -0.42, 2.874), (-6, 12, 1), 0.59),
        (38, (0.891, -0.61, 2.97), (-4, 7, -6), 0.60),
        (47, (0.904, -0.63, 2.986), (-5, 4, -12), 0.59),
    )
    move_camera(
        scene,
        [
            (1, (-1.35, -0.42, 0.33), (-0.08, 0, -0.09)),
            (24, (-0.57, -0.12, 0.05), (0, 0, 0)),
            (47, (0.49, 0.32, -0.05), (0.02, 0, 0.05)),
        ],
    )


def incoming(scene):
    move_camera(
        scene,
        [
            (1, (-0.31, -0.32, 0.12), (-0.05, 0, 0)),
            (21, (0, 0, 0), (0, 0, 0)),
            (43, (0.48, 0.48, -0.08), (0.01, 0, 0.02)),
        ],
    )
    place(
        scene,
        WHATSAPP,
        (1, (0, 1, 2.24), (0, 0, 38), 0.001),
        (9, (0, 1, 2.24), (0, 0, 38), 0.001),
        (19, (0.671, -0.11, 2.03), (-4, -8, 20), 0.651),
        (32, (-0.045, -0.125, 2.19), (-5, 0, 5), 0.82),
        (43, (-0.092, -0.165, 2.23), (-5, 1, -3), 0.865),
    )


def message(scene):
    place(
        scene,
        WHATSAPP,
        (1, (0.84, 0.49, 2.71), (-8, -10, 41), 0.19),
        (8, (0.10, -0.11, 2.275), (-7, -2, 13), 0.73),
        (17, (-0.06, -0.05, 2.194), (-5, 0, 0), 0.85),
        (25, (-0.11, -0.22, 2.183), (-3, 2, -7), 0.902),
    )


def feedback(scene):
    place(
        scene,
        PHONE,
        (1, (0, 0, 2.33), (-8, 0, 5), 0.95),
        (12, (0, 0, 2.33), (-8, 0, 5), 0.95),
        (31, (-0.846, 0.07, 2.365), (-5, -3, -5), 0.877),
        (45, (-0.92, 0.25, 2.405), (-3, -5, -13), 0.82),
    )
    place(
        scene,
        WHATSAPP,
        (1, (0, -0.58, 2.328), (0, 0, 0), 0.001),
        (12, (0, -0.58, 2.328), (-5, 0, 0), 0.37),
        (17, (0, -0.58, 2.328), (-5, 0, 0), 0.37),
        (32, (0.871, -0.627, 2.354), (-5, 0, 12), 0.669),
        (45, (0.995, -0.78, 2.41), (-6, 0, -4), 0.756),
    )


def connect(scene):
    cable = scene.objects["Conexión entre las cuentas"].data
    cable.animation_data_clear()
    key(cable, "bevel_factor_end", 1, 0.0)
    key(cable, "bevel_factor_end", 28, 1.0)
    for name, sign in ((INSTAGRAM, -1), (FACEBOOK, 1)):
        place(
            scene,
            name,
            (1, (sign * 0.995, 0.12, 2.19), (-6, 2 * sign, -sign * 19), 0.504),
            (21, (sign * 1.018, 0.05, 2.19), (-6, 0, -sign * 6), 0.542),
            (35, (sign * 1.031, -0.09, 2.205), (-5, 0, sign * 2), 0.57),
        )


def data(scene):
    move_camera(
        scene,
        [
            (1, (0.58, -0.36, 0.16), (0.035, 0, 0.18)),
            (19, (0, 0, 0), (0, 0, 0)),
            (38, (-0.25, 0.22, -0.13), (0, 0, -0.08)),
            (52, (-0.48, 0.53, -0.17), (0, 0, -0.10)),
        ],
    )


def example(scene):
    move_camera(
        scene,
        [
            (1, (-1.37, -0.74, 0.29), (-0.055, 0, 0.07)),
            (19, (-0.72, -0.23, 0.14), (0, 0, 0.01)),
            (33, (0, 0.2, 0), (0, 0, 0)),
            (47, (0.45, 0.65, -0.055), (0.035, 0, -0.035)),
        ],
    )


ACTIONS = {
    "publicacion": publication,
    "canales": networks,
    "conexion": connect,
    "consulta-inicial": incoming,
    "mensaje": message,
    "consulta": feedback,
    "automatico": automatic,
    "datos": data,
    "viernes": example,
    "despiece": vehicle,
    "asesoria": handover,
}


def create(slug):
    folder = SCENES / slug
    source = folder / "lectura.blend"
    destination = folder / "accion.blend"
    if destination.exists():
        raise FileExistsError(destination)
    bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    ACTIONS[slug](scene)
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(destination), compress=True, relative_remap=False)


if __name__ == "__main__":
    for slug in ACTIONS:
        if not (SCENES / slug / "accion.blend").exists():
            create(slug)
